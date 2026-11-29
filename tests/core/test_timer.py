"""Machine à états du minuteur, pilotée par une horloge factice."""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from fakes import FakeClock
from minuteur.core.clock import SystemClock
from minuteur.core.timer import (
    Fired,
    GraceStarted,
    InvalidTransition,
    Timer,
    TimerEvent,
    TimerState,
    WarningReached,
)

SEC = timedelta(seconds=1)
MIN = timedelta(minutes=1)
ZERO = timedelta(0)


def run_for(timer: Timer, clock: FakeClock, seconds: int) -> list[TimerEvent]:
    """Avance seconde par seconde, comme une vraie boucle d'interface."""
    events: list[TimerEvent] = []
    for _ in range(seconds):
        clock.advance(1)
        events += timer.tick()
    return events


def make(clock: FakeClock, grace: int = 30, **kwargs) -> Timer:
    return Timer(clock, grace_period=grace * SEC, **kwargs)


def in_state(clock: FakeClock, state: TimerState) -> Timer:
    timer = make(clock)
    if state is TimerState.IDLE:
        return timer
    timer.start(10 * SEC)
    if state is TimerState.PAUSED:
        timer.pause()
    elif state is TimerState.CANCELLED:
        timer.cancel()
    elif state in (TimerState.GRACE, TimerState.FIRED):
        run_for(timer, clock, 10)
        if state is TimerState.FIRED:
            timer.fire_now()
    assert timer.state is state
    return timer


def test_system_clock_is_aware() -> None:
    assert SystemClock().now().utcoffset() == ZERO


def test_full_lifecycle(clock: FakeClock) -> None:
    timer = make(clock, warnings=())
    assert timer.state is TimerState.IDLE
    assert timer.tick() == []

    timer.start(10 * SEC)
    assert timer.state is TimerState.RUNNING
    assert timer.deadline == clock.now() + 10 * SEC
    assert run_for(timer, clock, 9) == []
    assert timer.remaining == SEC

    events = run_for(timer, clock, 1)
    assert events == [GraceStarted(clock.now() + 30 * SEC)]
    assert timer.state is TimerState.GRACE
    assert timer.remaining == ZERO
    assert timer.grace_remaining == 30 * SEC
    assert timer.grace_ends_at == clock.now() + 30 * SEC

    assert run_for(timer, clock, 29) == []
    assert run_for(timer, clock, 1) == [Fired()]
    assert timer.state is TimerState.FIRED
    assert timer.deadline is None
    assert timer.grace_ends_at is None
    assert run_for(timer, clock, 5) == []


def test_remaining_follows_the_clock_without_ticks(clock: FakeClock) -> None:
    timer = make(clock)
    timer.start(10 * MIN)
    clock.advance(3 * MIN + 0.25 * SEC)
    assert timer.remaining == 7 * MIN - 0.25 * SEC


def test_irregular_ticks_do_not_drift(clock: FakeClock) -> None:
    timer = make(clock, grace=0, warnings=())
    timer.start(10 * SEC)
    deadline = timer.deadline
    for step in (0.21, 0.37, 1.9, 0.05, 3.3, 4.0):
        clock.advance(step)
        assert timer.tick() == []
    clock.advance(0.17)
    assert timer.tick() == [Fired()]
    assert deadline is not None and clock.now() >= deadline


def test_zero_grace_fires_directly(clock: FakeClock) -> None:
    timer = make(clock, grace=0)
    timer.start(3 * SEC)
    assert run_for(timer, clock, 3) == [Fired()]
    assert timer.state is TimerState.FIRED


def test_zero_duration_expires_at_next_tick(clock: FakeClock) -> None:
    timer = make(clock)
    timer.start(ZERO)
    assert isinstance(timer.tick()[0], GraceStarted)


def test_start_at_target_time(clock: FakeClock) -> None:
    timer = make(clock)
    target = clock.now() + 2 * MIN
    timer.start_at(target)
    assert timer.deadline == target
    assert timer.remaining == 2 * MIN


@pytest.mark.parametrize("offset", [ZERO, -SEC])
def test_start_at_rejects_past(clock: FakeClock, offset: timedelta) -> None:
    with pytest.raises(ValueError):
        make(clock).start_at(clock.now() + offset)


def test_start_at_rejects_naive(clock: FakeClock) -> None:
    with pytest.raises(ValueError):
        make(clock).start_at(datetime(2030, 1, 1))


def test_negative_values_are_rejected(clock: FakeClock) -> None:
    with pytest.raises(ValueError):
        make(clock).start(-SEC)
    with pytest.raises(ValueError):
        Timer(clock, grace_period=-SEC)
    with pytest.raises(ValueError):
        Timer(clock, warnings=(ZERO,))
    with pytest.raises(ValueError):
        in_state(clock, TimerState.RUNNING).set_remaining(-SEC)
    with pytest.raises(ValueError):
        in_state(clock, TimerState.GRACE).postpone(ZERO)


def test_pause_freezes_remaining_and_resume_moves_deadline(clock: FakeClock) -> None:
    timer = make(clock)
    timer.start(10 * MIN)
    clock.advance(4 * MIN)
    timer.pause()
    clock.advance(timedelta(hours=2))
    assert timer.tick() == []
    assert timer.remaining == 6 * MIN
    assert timer.deadline is None
    timer.resume()
    assert timer.deadline == clock.now() + 6 * MIN


@pytest.mark.parametrize("paused", [False, True])
def test_add_and_remove_time(clock: FakeClock, paused: bool) -> None:
    timer = make(clock)
    timer.start(10 * MIN)
    if paused:
        timer.pause()
    timer.add(5 * MIN)
    assert timer.remaining == 15 * MIN
    timer.add(-14 * MIN)
    assert timer.remaining == MIN
    timer.add(-30 * MIN)
    assert timer.remaining == ZERO
    assert timer.state is (TimerState.PAUSED if paused else TimerState.RUNNING)
    if paused:
        timer.resume()
    assert isinstance(timer.tick()[0], GraceStarted)


@pytest.mark.parametrize("paused", [False, True])
def test_set_remaining(clock: FakeClock, paused: bool) -> None:
    timer = make(clock)
    timer.start(10 * MIN)
    if paused:
        timer.pause()
    timer.set_remaining(42 * SEC)
    assert timer.remaining == 42 * SEC


def test_cancel_during_countdown_never_fires(clock: FakeClock) -> None:
    timer = make(clock)
    timer.start(10 * SEC)
    timer.cancel()
    assert run_for(timer, clock, 60) == []
    assert timer.state is TimerState.CANCELLED


def test_cancel_during_grace_never_fires(clock: FakeClock) -> None:
    timer = in_state(clock, TimerState.GRACE)
    timer.cancel()
    assert run_for(timer, clock, 60) == []
    assert timer.grace_remaining == ZERO


def test_postpone_returns_to_running_then_grace_again(clock: FakeClock) -> None:
    timer = in_state(clock, TimerState.GRACE)
    timer.postpone(5 * MIN)
    assert timer.state is TimerState.RUNNING
    assert timer.remaining == 5 * MIN
    events = run_for(timer, clock, 300)
    assert isinstance(events[-1], GraceStarted)


def test_fire_now(clock: FakeClock) -> None:
    timer = in_state(clock, TimerState.GRACE)
    assert timer.fire_now() == [Fired()]
    assert timer.state is TimerState.FIRED


COMMANDS = {
    "start": lambda t: t.start(SEC),
    "start_at": lambda t: t.start_at(datetime.max.astimezone()),
    "pause": lambda t: t.pause(),
    "resume": lambda t: t.resume(),
    "cancel": lambda t: t.cancel(),
    "add": lambda t: t.add(SEC),
    "set_remaining": lambda t: t.set_remaining(SEC),
    "postpone": lambda t: t.postpone(SEC),
    "fire_now": lambda t: t.fire_now(),
}
ALLOWED = {
    TimerState.IDLE: {"start", "start_at"},
    TimerState.RUNNING: {"pause", "cancel", "add", "set_remaining"},
    TimerState.PAUSED: {"resume", "cancel", "add", "set_remaining"},
    TimerState.GRACE: {"cancel", "postpone", "fire_now"},
    TimerState.FIRED: set(),
    TimerState.CANCELLED: set(),
}


@pytest.mark.parametrize(
    ("state", "command"),
    [(s, c) for s in TimerState for c in COMMANDS if c not in ALLOWED[s] and c != "start_at"]
    + [(s, "start_at") for s in TimerState if s is not TimerState.IDLE],
)
def test_invalid_transitions(clock: FakeClock, state: TimerState, command: str) -> None:
    timer = in_state(clock, state)
    with pytest.raises(InvalidTransition) as exc:
        if command == "start_at":
            timer.start_at(clock.now() + MIN)
        else:
            COMMANDS[command](timer)
    assert exc.value.state is state
    assert timer.state is state


def test_warnings_are_emitted_once(clock: FakeClock) -> None:
    timer = make(clock)
    timer.start(6 * MIN)
    events = run_for(timer, clock, 359)
    assert events == [WarningReached(5 * MIN), WarningReached(MIN)]


def test_no_warning_for_thresholds_already_passed_at_start(clock: FakeClock) -> None:
    timer = make(clock)
    timer.start(MIN)
    assert run_for(timer, clock, 59) == []


def test_warnings_rearmed_after_adding_time(clock: FakeClock) -> None:
    timer = make(clock, warnings=(MIN,))
    timer.start(2 * MIN)
    assert run_for(timer, clock, 61) == [WarningReached(MIN)]
    timer.add(5 * MIN)
    assert run_for(timer, clock, 310).count(WarningReached(MIN)) == 1


def test_only_closest_warning_when_several_are_crossed_at_once(clock: FakeClock) -> None:
    timer = make(clock)
    timer.start(timedelta(hours=1))
    clock.advance(timedelta(minutes=59, seconds=30))
    assert timer.tick() == [WarningReached(MIN)]
    assert timer.tick() == []


def test_wake_up_long_after_deadline_shows_full_grace(clock: FakeClock) -> None:
    timer = make(clock)
    timer.start(10 * MIN)
    clock.advance(timedelta(hours=8))
    assert timer.tick() == [GraceStarted(clock.now() + 30 * SEC)]
    assert timer.grace_remaining == 30 * SEC


def test_late_grace_applies_when_normal_grace_is_disabled(clock: FakeClock) -> None:
    timer = make(clock, grace=0, late_grace_period=30 * SEC)
    timer.start(10 * MIN)
    clock.advance(timedelta(hours=8))
    assert timer.tick() == [GraceStarted(clock.now() + 30 * SEC)]
    assert run_for(timer, clock, 30) == [Fired()]


def test_late_grace_is_not_used_on_time(clock: FakeClock) -> None:
    timer = make(clock, grace=0, late_grace_period=30 * SEC)
    timer.start(3 * SEC)
    assert run_for(timer, clock, 3) == [Fired()]


@pytest.mark.parametrize("jump", [timedelta(hours=1), 10 * SEC, -timedelta(minutes=1)])
def test_sleep_during_grace_restarts_it(clock: FakeClock, jump: timedelta) -> None:
    timer = in_state(clock, TimerState.GRACE)
    run_for(timer, clock, 20)
    clock.advance(jump)
    assert timer.tick() == [GraceStarted(clock.now() + 30 * SEC, restarted=True)]
    assert timer.state is TimerState.GRACE
    assert run_for(timer, clock, 30) == [Fired()]


def test_changing_grace_period_applies_to_next_expiry(clock: FakeClock) -> None:
    timer = make(clock)
    timer.start(3 * SEC)
    timer.set_grace_period(ZERO)
    assert run_for(timer, clock, 3) == [Fired()]
