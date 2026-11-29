"""Machine à états du minuteur : pure, sans fil d'exécution ni entrée/sortie.

L'échéance est une heure absolue en UTC ; le temps restant est recalculé avec l'horloge injectée.
L'appelant appelle :meth:`Timer.tick` régulièrement et traite les événements renvoyés.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import Enum

from minuteur.core.clock import Clock

DEFAULT_GRACE = timedelta(seconds=30)
DEFAULT_WARNINGS = (timedelta(minutes=5), timedelta(minutes=1))

# Au-delà de ce retard (ou de cet intervalle entre deux ticks), on considère que la machine a dormi.
SLEEP_THRESHOLD = timedelta(seconds=5)

_ZERO = timedelta(0)


class TimerState(Enum):
    IDLE = "idle"
    RUNNING = "running"
    PAUSED = "paused"
    GRACE = "grace"
    FIRED = "fired"
    CANCELLED = "cancelled"


ACTIVE_STATES = frozenset({TimerState.RUNNING, TimerState.PAUSED, TimerState.GRACE})


@dataclass(frozen=True)
class WarningReached:
    """Le temps restant est passé sous un seuil d'avertissement."""

    threshold: timedelta


@dataclass(frozen=True)
class GraceStarted:
    """Le délai de grâce commence, ou recommence après une mise en veille (``restarted``)."""

    ends_at: datetime
    restarted: bool = False


@dataclass(frozen=True)
class Fired:
    """L'action doit être exécutée maintenant."""


TimerEvent = WarningReached | GraceStarted | Fired


class InvalidTransition(RuntimeError):
    """Commande incompatible avec l'état courant."""

    def __init__(self, command: str, state: TimerState) -> None:
        super().__init__(f"{command} impossible dans l'état {state.value}")
        self.command = command
        self.state = state


class Timer:
    """Un minuteur à usage unique : ``FIRED`` et ``CANCELLED`` sont des états finaux.

    ``late_grace_period`` est le délai de grâce appliqué quand l'échéance est détectée en retard
    (réveil après une mise en veille) ; par défaut il est égal au délai de grâce normal.
    """

    def __init__(
        self,
        clock: Clock,
        grace_period: timedelta = DEFAULT_GRACE,
        warnings: Iterable[timedelta] = DEFAULT_WARNINGS,
        late_grace_period: timedelta | None = None,
    ) -> None:
        self._clock = clock
        self._warnings = tuple(sorted(set(warnings), reverse=True))
        if any(threshold <= _ZERO for threshold in self._warnings):
            raise ValueError("les seuils d'avertissement doivent être positifs")
        self._state = TimerState.IDLE
        self._deadline: datetime | None = None
        self._paused_remaining = _ZERO
        self._pending_warnings: set[timedelta] = set()
        self._grace_ends_at: datetime | None = None
        self._grace_duration = _ZERO
        self._last_grace_tick: datetime | None = None
        self.set_grace_period(grace_period, late_grace_period)

    # -- Lecture -----------------------------------------------------------------------------------

    @property
    def state(self) -> TimerState:
        return self._state

    @property
    def deadline(self) -> datetime | None:
        """Échéance absolue (UTC) ; ``None`` hors de ``RUNNING`` et ``GRACE``."""
        if self._state in (TimerState.RUNNING, TimerState.GRACE):
            return self._deadline
        return None

    @property
    def remaining(self) -> timedelta:
        """Temps restant avant l'échéance (zéro pendant le délai de grâce et après)."""
        if self._state is TimerState.PAUSED:
            return self._paused_remaining
        if self._state is TimerState.RUNNING:
            assert self._deadline is not None
            return max(_ZERO, self._deadline - self._clock.now())
        return _ZERO

    @property
    def grace_period(self) -> timedelta:
        return self._grace_period

    @property
    def grace_ends_at(self) -> datetime | None:
        return self._grace_ends_at if self._state is TimerState.GRACE else None

    @property
    def grace_remaining(self) -> timedelta:
        if self._state is not TimerState.GRACE:
            return _ZERO
        assert self._grace_ends_at is not None
        return max(_ZERO, self._grace_ends_at - self._clock.now())

    # -- Commandes ---------------------------------------------------------------------------------

    def set_grace_period(
        self, grace_period: timedelta, late_grace_period: timedelta | None = None
    ) -> None:
        """Change le délai de grâce ; sans effet sur un délai déjà en cours."""
        late = grace_period if late_grace_period is None else late_grace_period
        if grace_period < _ZERO or late < _ZERO:
            raise ValueError("le délai de grâce ne peut pas être négatif")
        self._grace_period = grace_period
        self._late_grace_period = max(late, grace_period)

    def start(self, duration: timedelta) -> None:
        """Démarre pour ``duration`` ; une durée nulle expire au prochain ``tick``."""
        self._require("start", TimerState.IDLE)
        if duration < _ZERO:
            raise ValueError("la durée ne peut pas être négative")
        self._run_for(duration)

    def start_at(self, target: datetime) -> None:
        """Démarre jusqu'à l'heure absolue ``target`` (« aware », future)."""
        self._require("start_at", TimerState.IDLE)
        if target.tzinfo is None:
            raise ValueError("l'heure cible doit être « aware »")
        now = self._clock.now()
        if target <= now:
            raise ValueError("l'heure cible doit être dans le futur")
        self._deadline = target.astimezone(UTC)
        self._state = TimerState.RUNNING
        self._arm_warnings(self._deadline - now)

    def pause(self) -> None:
        self._require("pause", TimerState.RUNNING)
        self._paused_remaining = self.remaining
        self._state = TimerState.PAUSED

    def resume(self) -> None:
        self._require("resume", TimerState.PAUSED)
        self._deadline = self._clock.now() + self._paused_remaining
        self._state = TimerState.RUNNING

    def cancel(self) -> None:
        self._require("cancel", *ACTIVE_STATES)
        self._state = TimerState.CANCELLED
        self._grace_ends_at = None

    def add(self, delta: timedelta) -> None:
        """Ajoute (ou retire, si ``delta`` est négatif) du temps, avec un plancher à zéro."""
        self._require("add", TimerState.RUNNING, TimerState.PAUSED)
        self._change_remaining(max(_ZERO, self.remaining + delta))

    def set_remaining(self, remaining: timedelta) -> None:
        self._require("set_remaining", TimerState.RUNNING, TimerState.PAUSED)
        if remaining < _ZERO:
            raise ValueError("le temps restant ne peut pas être négatif")
        self._change_remaining(remaining)

    def postpone(self, delta: timedelta) -> None:
        """Pendant le délai de grâce : repart pour ``delta``."""
        self._require("postpone", TimerState.GRACE)
        if delta <= _ZERO:
            raise ValueError("le report doit être positif")
        self._grace_ends_at = None
        self._run_for(delta)

    def fire_now(self) -> list[TimerEvent]:
        """Pendant le délai de grâce : exécuter sans attendre."""
        self._require("fire_now", TimerState.GRACE)
        return [self._fire()]

    def tick(self) -> list[TimerEvent]:
        if self._state is TimerState.RUNNING:
            return self._tick_running()
        if self._state is TimerState.GRACE:
            return self._tick_grace()
        return []

    # -- Interne -----------------------------------------------------------------------------------

    def _require(self, command: str, *states: TimerState) -> None:
        if self._state not in states:
            raise InvalidTransition(command, self._state)

    def _run_for(self, duration: timedelta) -> None:
        self._deadline = self._clock.now() + duration
        self._state = TimerState.RUNNING
        self._arm_warnings(duration)

    def _change_remaining(self, remaining: timedelta) -> None:
        if self._state is TimerState.PAUSED:
            self._paused_remaining = remaining
        else:
            self._deadline = self._clock.now() + remaining
        self._arm_warnings(remaining)

    def _arm_warnings(self, remaining: timedelta) -> None:
        # Seuls les seuils à franchir sont armés : pas d'alerte à 5 min sur un minuteur de 2 min.
        self._pending_warnings = {t for t in self._warnings if t < remaining}

    def _tick_running(self) -> list[TimerEvent]:
        assert self._deadline is not None
        now = self._clock.now()
        remaining = self._deadline - now
        if remaining > _ZERO:
            crossed = {t for t in self._pending_warnings if remaining <= t}
            if not crossed:
                return []
            self._pending_warnings -= crossed
            # Plusieurs seuils franchis d'un coup : seul le plus proche de l'échéance est signalé.
            return [WarningReached(min(crossed))]

        late = -remaining > SLEEP_THRESHOLD
        grace = self._late_grace_period if late else self._grace_period
        if grace == _ZERO:
            return [self._fire()]
        self._state = TimerState.GRACE
        self._grace_duration = grace
        self._grace_ends_at = now + grace
        self._last_grace_tick = now
        return [GraceStarted(self._grace_ends_at)]

    def _tick_grace(self) -> list[TimerEvent]:
        assert self._grace_ends_at is not None and self._last_grace_tick is not None
        now = self._clock.now()
        gap = now - self._last_grace_tick
        self._last_grace_tick = now
        if gap > SLEEP_THRESHOLD or gap < -SLEEP_THRESHOLD:
            # Mise en veille (ou saut d'horloge) pendant le délai : il recommence en entier.
            self._grace_ends_at = now + self._grace_duration
            return [GraceStarted(self._grace_ends_at, restarted=True)]
        if now >= self._grace_ends_at:
            return [self._fire()]
        return []

    def _fire(self) -> Fired:
        self._state = TimerState.FIRED
        self._grace_ends_at = None
        return Fired()
