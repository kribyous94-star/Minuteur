"""Point d'entrée unique des interfaces : orchestre minuteur, actions, persistance et journal.

Toutes les méthodes publiques s'appellent depuis le fil de l'interface. Seules l'exécution d'une
action et les notifications partent dans un fil dédié ; le résultat revient par
:meth:`TimerController.tick`.
"""

from __future__ import annotations

import logging
import queue
import threading
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime, time, timedelta, tzinfo
from enum import Enum
from pathlib import Path
from typing import TypeVar

from minuteur.actions import (
    Action,
    ActionError,
    ActionResult,
    Notify,
    Problem,
    action_from_dict,
)
from minuteur.app import i18n
from minuteur.core.clock import Clock, SystemClock
from minuteur.core.durations import next_occurrence, parse_spec
from minuteur.core.timer import (
    ACTIVE_STATES,
    DEFAULT_GRACE,
    Fired,
    GraceStarted,
    InvalidTransition,
    Timer,
    TimerEvent,
    TimerState,
    WarningReached,
)
from minuteur.storage.history import History, HistoryEntry
from minuteur.storage.paths import data_dir
from minuteur.storage.settings import Preset, Settings, SettingsStore, TimerRequest
from minuteur.storage.state import SavedTimer, StateStore
from minuteur.system.base import SystemBackend, get_backend
from minuteur.system.runner import CommandRunner, DryRunRunner, SubprocessRunner

_logger = logging.getLogger("minuteur")
T = TypeVar("T")


@dataclass(frozen=True)
class ActionFinished:
    """L'action lancée à l'échéance est terminée."""

    action: Action
    result: ActionResult


ControllerEvent = TimerEvent | ActionFinished


class Restore(Enum):
    NOTHING = "nothing"  # aucun minuteur enregistré
    RESUMED = "resumed"  # le minuteur reprend son cours
    PENDING = "pending"  # échéance dépassée : à l'utilisateur de décider


@dataclass(frozen=True)
class PendingTimer:
    """Minuteur dont l'échéance est passée pendant que l'application était fermée."""

    action: Action
    deadline: datetime
    dry_run: bool
    started_at: datetime


@dataclass(frozen=True)
class Snapshot:
    """Photographie de l'état, tout ce dont une interface a besoin pour s'afficher."""

    state: TimerState
    remaining: timedelta
    grace_remaining: timedelta
    deadline: datetime | None  # échéance prévue (estimée si en pause)
    action: Action | None
    dry_run: bool
    executing: bool

    @property
    def active(self) -> bool:
        return self.state in ACTIVE_STATES


class ActionInvalid(ValueError):
    def __init__(self, problems: list[Problem]) -> None:
        super().__init__(", ".join(problem.code for problem in problems))
        self.problems = problems


class TimerBusy(RuntimeError):
    """Un minuteur est déjà actif ou attend une décision."""


class NothingToRelaunch(RuntimeError):
    """Aucun minuteur n'a encore été lancé."""


class StateNotSaved(RuntimeError):
    """Le minuteur est annulé, mais son fichier d'état n'a pas pu être effacé."""


def _start_thread(job: Callable[[], None]) -> None:
    # Fil non « daemon » : fermer la fenêtre n'interrompt pas un script en cours.
    threading.Thread(target=job, daemon=False).start()


class TimerController:
    def __init__(
        self,
        directory: Path | None = None,
        backend: SystemBackend | None = None,
        runner: CommandRunner | None = None,
        clock: Clock | None = None,
        *,
        force_dry_run: bool = False,
        spawn: Callable[[Callable[[], None]], None] = _start_thread,
        tz: tzinfo | None = None,
    ) -> None:
        self.backend = backend or get_backend()
        self.directory = directory or data_dir(self.backend)
        self.force_dry_run = force_dry_run
        self._runner = runner or SubprocessRunner()
        self._clock = clock or SystemClock()
        self._spawn = spawn
        self._tz = tz
        self._settings_store = SettingsStore(self.directory)
        self._state_store = StateStore(self.directory)
        self.history = History(self.directory)
        # Fichiers illisibles mis de côté, à signaler à l'utilisateur.
        self.corrupted_files: list[str] = []
        self.settings = self._load(self._settings_store.path, self._settings_store.load)
        self._timer: Timer | None = None
        self._action: Action | None = None
        self._dry_run = force_dry_run
        self._started_at: datetime | None = None
        self._pending: PendingTimer | None = None
        self._results: queue.SimpleQueue[ActionFinished] = queue.SimpleQueue()
        self._executing = 0
        self._running: list[threading.Event] = []
        self._deadline: datetime | None = None  # dernière échéance connue, pour l'historique
        # Options propres au minuteur courant (ligne de commande).
        self._grace_override: int | None = None
        self._sound_override: bool | None = None

    # -- Lecture -----------------------------------------------------------------------------------

    @property
    def pending(self) -> PendingTimer | None:
        return self._pending

    def snapshot(self) -> Snapshot:
        timer = self._timer
        if timer is None:
            return Snapshot(
                TimerState.IDLE,
                timedelta(0),
                timedelta(0),
                None,
                None,
                self.force_dry_run,
                self._executing > 0,
            )
        deadline = timer.deadline
        if timer.state is TimerState.PAUSED:
            deadline = self._clock.now() + timer.remaining
        return Snapshot(
            timer.state,
            timer.remaining,
            timer.grace_remaining,
            deadline,
            self._action,
            self._dry_run,
            self._executing > 0,
        )

    def validate(self, action: Action) -> list[Problem]:
        return action.validate(self.backend)

    def check(self, spec: str, action: Action) -> None:
        """Refuse une saisie ou une action invalide sans rien modifier."""
        parse_spec(spec)
        self._check_action(action)

    def has_saved_timer(self) -> bool:
        return self._state_store.load() is not None

    def discard_saved_timer(self) -> None:
        """Abandonne le minuteur enregistré par une exécution précédente."""
        saved = self._state_store.load()
        if saved is None:
            return
        self._state_store.clear()
        self._deadline = saved.deadline
        _logger.info("minuteur enregistré abandonné : %s", saved.action)
        try:
            action = action_from_dict(saved.action)
        except ActionError:
            return
        self._record("abandoned", action, saved.dry_run, saved.started_at)

    # -- Réglages ----------------------------------------------------------------------------------

    def update_settings(self, settings: Settings) -> None:
        self.settings = settings
        self._settings_store.save(settings)
        if self._timer is not None and self._action is not None:
            self._timer.set_grace_period(*self._grace_for(self._action))

    # -- Commandes ---------------------------------------------------------------------------------

    def start(
        self,
        spec: str,
        action: Action,
        dry_run: bool = False,
        *,
        grace_seconds: int | None = None,
        sound: bool | None = None,
    ) -> None:
        """Démarre depuis une saisie (« 1h30 », « 23:30 »).

        Lève :class:`~minuteur.core.durations.DurationError`, :class:`ActionInvalid` ou
        :class:`TimerBusy`.
        """
        if self._pending is not None or self.snapshot().active:
            raise TimerBusy("un minuteur existe déjà")
        parsed = parse_spec(spec)
        self._check_action(action)
        self._grace_override, self._sound_override = grace_seconds, sound
        self._deadline = None
        timer = self._new_timer(action)
        if isinstance(parsed, time):
            timer.start_at(next_occurrence(parsed, self._clock.now(), self._tz))
        else:
            timer.start(parsed)
        self._timer = timer
        self._action = action
        self._dry_run = dry_run or self.force_dry_run
        self._started_at = self._clock.now()
        _logger.info(
            "démarrage : %s, saisie %r, échéance %s%s",
            action.to_dict(),
            spec,
            timer.deadline,
            " (simulation)" if self._dry_run else "",
        )
        self._remember(TimerRequest(spec, action.to_dict(), dry_run))
        self._save_state()

    def start_request(self, request: TimerRequest) -> None:
        """Démarre un minuteur enregistré (dernier utilisé ou préréglage)."""
        try:
            action = action_from_dict(request.action)
        except ActionError as error:
            raise ActionInvalid([Problem("unexpected", str(error))]) from error
        self.start(request.spec, action, request.dry_run)

    def relaunch_last(self, dry_run: bool = False) -> None:
        """Relance le dernier minuteur ; ``dry_run`` peut ajouter la simulation, jamais l'ôter."""
        last = self.settings.last
        if last is None:
            raise NothingToRelaunch("aucun minuteur précédent")
        self.start_request(replace(last, dry_run=last.dry_run or dry_run))

    # -- Préréglages (F-08) ------------------------------------------------------------------------

    def find_preset(self, name: str) -> Preset | None:
        return next((preset for preset in self.settings.presets if preset.name == name), None)

    def save_preset(self, name: str, spec: str, action: Action, dry_run: bool) -> None:
        """Ajoute un préréglage, ou remplace celui qui porte le même nom."""
        self.check(spec, action)
        preset = Preset(name, TimerRequest(spec, action.to_dict(), dry_run))
        others = [item for item in self.settings.presets if item.name != name]
        presets = tuple(sorted([*others, preset], key=lambda item: item.name.casefold()))
        self.update_settings(replace(self.settings, presets=presets))

    def delete_preset(self, name: str) -> None:
        presets = tuple(item for item in self.settings.presets if item.name != name)
        self.update_settings(replace(self.settings, presets=presets))

    def pause(self) -> None:
        self._require_timer("pause").pause()
        self._changed("pause")

    def resume(self) -> None:
        self._require_timer("resume").resume()
        self._changed("reprise")

    def add(self, delta: timedelta) -> None:
        self._require_timer("add").add(delta)
        self._changed(f"ajout de {delta.total_seconds():+.0f} s")

    def set_remaining(self, remaining: timedelta) -> None:
        self._require_timer("set_remaining").set_remaining(remaining)
        self._changed(f"temps restant fixé à {remaining}")

    def change_action(self, action: Action, dry_run: bool | None = None) -> None:
        timer = self._require_timer("change_action")
        if timer.state not in (TimerState.RUNNING, TimerState.PAUSED):
            raise InvalidTransition("change_action", timer.state)
        self._check_action(action)
        self._action = action
        if dry_run is not None:
            self._dry_run = dry_run or self.force_dry_run
        timer.set_grace_period(*self._grace_for(action))
        last = self.settings.last
        if last is not None:  # « relancer » doit reprendre ce qui a été réellement programmé
            simulated = last.dry_run if dry_run is None else dry_run
            self._remember(replace(last, action=action.to_dict(), dry_run=simulated))
        self._changed(f"action changée : {action.to_dict()}")

    def postpone(self, delta: timedelta) -> None:
        self._require_timer("postpone").postpone(delta)
        self._changed(f"report de {delta.total_seconds():.0f} s")

    def cancel(self) -> None:
        timer = self._require_timer("cancel")
        timer.cancel()
        _logger.info("annulation")
        cleared = self._clear_state()
        self._record("cancelled", self._action, self._dry_run, self._started_at)
        if not cleared:
            raise StateNotSaved("état non effacé")

    def fire_now(self) -> list[ControllerEvent]:
        events = self._require_timer("fire_now").fire_now()
        return self._handle(events)

    def tick(self) -> list[ControllerEvent]:
        """À appeler régulièrement ; renvoie les événements survenus depuis le dernier appel."""
        events = self._handle(self._timer.tick()) if self._timer is not None else []
        while not self._results.empty():
            events.append(self._results.get())
            self._executing -= 1
        return events

    # -- Reprise (F-26) ----------------------------------------------------------------------------

    def restore(self) -> Restore:
        """Relit l'état enregistré. N'exécute jamais rien."""
        saved = self._load(self._state_store.path, self._state_store.load)
        if saved is None:
            return Restore.NOTHING
        try:
            action = action_from_dict(saved.action)
        except ActionError as error:
            _logger.warning("minuteur enregistré illisible, abandonné : %s", error)
            self._clear_state()
            return Restore.NOTHING
        dry_run = saved.dry_run or self.force_dry_run
        self._grace_override, self._sound_override = saved.grace_seconds, saved.sound
        self._deadline = saved.deadline
        now = self._clock.now()
        running = saved.state == "running" and saved.deadline is not None and saved.deadline > now
        if saved.state != "paused" and not running:
            assert saved.deadline is not None
            self._pending = PendingTimer(action, saved.deadline, dry_run, saved.started_at)
            _logger.info("échéance %s dépassée : décision demandée", saved.deadline)
            return Restore.PENDING

        timer = self._new_timer(action)
        if running:
            assert saved.deadline is not None
            timer.start_at(saved.deadline)
        else:
            timer.start(timedelta(seconds=saved.remaining_seconds))
            timer.pause()
        self._timer, self._action = timer, action
        self._dry_run, self._started_at = dry_run, saved.started_at
        _logger.info("reprise du minuteur (%s)", saved.state)
        return Restore.RESUMED

    def resolve_pending(self, execute: bool) -> list[ControllerEvent]:
        """Réponse de l'utilisateur. Exécuter repasse toujours par le délai de grâce."""
        pending = self._pending
        if pending is None:
            raise TimerBusy("aucun minuteur en attente de décision")
        self._pending = None
        if not execute:
            _logger.info("minuteur échu abandonné")
            self._clear_state()
            self._record("abandoned", pending.action, pending.dry_run, pending.started_at)
            return []
        _, late_grace = self._grace_for(pending.action)
        timer = Timer(self._clock, grace_period=late_grace, warnings=())
        timer.start(timedelta(0))
        self._timer, self._action = timer, pending.action
        self._dry_run, self._started_at = pending.dry_run, pending.started_at
        return self._handle(timer.tick())

    def wait_for_actions(self) -> None:
        """Attend la fin des actions lancées (avant de libérer le verrou d'instance)."""
        for done in self._running:
            done.wait()

    # -- Interne -----------------------------------------------------------------------------------

    def _clear_state(self) -> bool:
        try:
            self._state_store.clear()
        except OSError as error:
            _logger.warning("état non effacé : %s", error)
            return False
        return True

    def _load(self, path: Path, load: Callable[[], T]) -> T:
        existed = path.exists()
        value = load()
        if existed and not path.exists():
            self.corrupted_files.append(path.name)
        return value

    def _check_action(self, action: Action) -> None:
        problems = self.validate(action)
        if problems:
            raise ActionInvalid(problems)

    def _grace_for(self, action: Action) -> tuple[timedelta, timedelta]:
        """Délai de grâce normal, et délai appliqué au réveil après une mise en veille."""
        if not action.destructive:
            return timedelta(0), timedelta(0)
        seconds = self.settings.grace_seconds
        if self._grace_override is not None:
            seconds = self._grace_override
        grace = timedelta(seconds=seconds)
        return grace, max(grace, DEFAULT_GRACE)

    def _new_timer(self, action: Action) -> Timer:
        grace, late_grace = self._grace_for(action)
        warnings = [timedelta(seconds=value) for value in self.settings.warning_seconds]
        return Timer(self._clock, grace, warnings, late_grace)

    def _require_timer(self, command: str) -> Timer:
        if self._timer is None:
            raise InvalidTransition(command, TimerState.IDLE)
        return self._timer

    def _remember(self, request: TimerRequest) -> None:
        try:
            self.update_settings(replace(self.settings, last=request))
        except OSError as error:
            _logger.warning("réglages non enregistrés : %s", error)

    def _changed(self, description: str) -> None:
        _logger.info("modification : %s", description)
        self._save_state()

    def _save_state(self) -> None:
        timer = self._timer
        assert timer is not None and self._action is not None and self._started_at is not None
        if timer.deadline is not None:
            self._deadline = timer.deadline
        try:
            self._state_store.save(
                SavedTimer(
                    state=timer.state.value,
                    deadline=timer.deadline,
                    remaining_seconds=timer.remaining.total_seconds(),
                    action=self._action.to_dict(),
                    dry_run=self._dry_run,
                    started_at=self._started_at,
                    grace_seconds=self._grace_override,
                    sound=self._sound_override,
                )
            )
        except OSError as error:  # le minuteur continue même si le disque refuse l'écriture
            _logger.warning("état non enregistré : %s", error)

    def _record(
        self,
        outcome: str,
        action: Action | None,
        dry_run: bool,
        started_at: datetime | None,
        result: ActionResult | None = None,
    ) -> None:
        assert action is not None and started_at is not None
        output = ""
        if result is not None:
            problems = [i18n.describe_problem(problem) for problem in result.problems]
            output = "\n".join([*problems, result.output]).strip()
        try:
            self.history.append(
                HistoryEntry(
                    started_at=started_at,
                    ended_at=self._clock.now(),
                    action=action.to_dict(),
                    outcome=outcome,
                    dry_run=dry_run,
                    returncode=None if result is None else result.returncode,
                    output=output,
                    deadline=self._deadline,
                )
            )
        except OSError as error:
            _logger.warning("historique non enregistré : %s", error)

    def _handle(self, events: list[TimerEvent]) -> list[ControllerEvent]:
        for event in events:
            if isinstance(event, WarningReached):
                self._warn(event.threshold)
            elif isinstance(event, GraceStarted):
                _logger.info("délai de grâce jusqu'à %s", event.ends_at)
                self._save_state()
                self._play_sound()
            elif isinstance(event, Fired):
                self._execute()
        return list(events)

    def _sound_enabled(self) -> bool:
        return self.settings.sound if self._sound_override is None else self._sound_override

    def _warn(self, threshold: timedelta) -> None:
        assert self._action is not None
        message = i18n.tr(
            "warning.message",
            action=i18n.describe_action(self._action),
            delay=i18n.describe_delay(threshold),
        )
        notification = Notify(message, i18n.tr("app.name"), self._sound_enabled())
        self._spawn(lambda: notification.execute(self.backend, self._runner))

    def _play_sound(self) -> None:
        command = self.backend.sound_command() if self._sound_enabled() else None
        if command is not None:
            self._spawn(lambda: self._runner.run(command, timeout=30))

    def _execute(self) -> None:
        action, dry_run, started_at = self._action, self._dry_run, self._started_at
        assert action is not None
        # Effacé avant d'exécuter : après une extinction, rien ne doit être proposé au redémarrage.
        self._clear_state()
        runner = DryRunRunner(_logger) if dry_run else self._runner
        _logger.info("exécution : %s%s", action.to_dict(), " (simulation)" if dry_run else "")
        self._executing += 1
        done = threading.Event()
        self._running.append(done)

        def job() -> None:
            try:
                result = action.execute(self.backend, runner)
            except Exception as error:  # le résultat doit toujours être journalisé
                _logger.exception("erreur pendant l'action")
                result = ActionResult.invalid([Problem("unexpected", str(error))])
            outcome = "failed" if not result.success else "simulated" if dry_run else "executed"
            _logger.info(
                "résultat : %s, code de retour %s%s, problèmes %s, sortie :\n%s",
                outcome,
                result.returncode,
                ", délai maximal dépassé" if result.timed_out else "",
                [problem.code for problem in result.problems],
                result.output,
            )
            self._record(outcome, action, dry_run, started_at, result)
            self._results.put(ActionFinished(action, result))
            done.set()

        self._spawn(job)
