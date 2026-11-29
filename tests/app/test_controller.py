"""Scénarios complets du contrôleur : horloge factice, FakeRunner, exécution immédiate."""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, timedelta
from pathlib import Path

import pytest

from fakes import FakeClock, FakeRunner
from minuteur.actions import Hibernate, Notify, RunScript, Shutdown, Sleep
from minuteur.app.controller import (
    ActionFinished,
    ActionInvalid,
    Restore,
    TimerBusy,
    TimerController,
)
from minuteur.core.durations import DurationError
from minuteur.core.timer import Fired, GraceStarted, InvalidTransition, TimerState
from minuteur.system.runner import CommandResult
from minuteur.system.windows import WindowsBackend

MIN = timedelta(minutes=1)
SEC = timedelta(seconds=1)


def inline(job: Callable[[], None]) -> None:
    job()


@pytest.fixture
def runner() -> FakeRunner:
    return FakeRunner()


@pytest.fixture
def backend() -> WindowsBackend:
    return WindowsBackend(env={}, hibernate_enabled=lambda: False)


@pytest.fixture
def make(
    tmp_path: Path, clock: FakeClock, runner: FakeRunner, backend: WindowsBackend
) -> Callable[..., TimerController]:
    """Chaque appel simule un nouveau lancement de l'application sur les mêmes fichiers."""

    def build(**kwargs) -> TimerController:
        kwargs.setdefault("spawn", inline)
        return TimerController(tmp_path, backend, runner, clock, tz=UTC, **kwargs)

    return build


def run_for(controller: TimerController, clock: FakeClock, seconds: int) -> list:
    events = []
    for _ in range(seconds):
        clock.advance(1)
        events += controller.tick()
    return events


def power_calls(runner: FakeRunner, backend: WindowsBackend) -> list[list[str]]:
    sound = backend.sound_command()
    return [
        call.args
        for call in runner.calls
        if call.args != sound and "-EncodedCommand" not in call.args
    ]


def outcomes(controller: TimerController) -> list[str]:
    return [entry.outcome for entry in controller.history.read()]


def test_full_scenario_start_modify_expire_execute(make, clock, runner, backend) -> None:
    controller = make()
    controller.start("10m", Shutdown())
    assert controller.snapshot().state is TimerState.RUNNING
    assert controller.snapshot().deadline == clock.now() + 10 * MIN

    controller.add(5 * MIN)
    controller.pause()
    paused = controller.snapshot()
    assert paused.remaining == 15 * MIN and paused.deadline == clock.now() + 15 * MIN
    controller.change_action(Sleep())
    controller.resume()
    controller.set_remaining(10 * SEC)

    events = run_for(controller, clock, 10)
    assert isinstance(events[0], GraceStarted)
    assert controller.snapshot().grace_remaining == 30 * SEC
    assert power_calls(runner, backend) == []

    events = run_for(controller, clock, 30)
    assert events[0] == Fired()
    finished = events[1]
    assert isinstance(finished, ActionFinished) and finished.result.success
    assert power_calls(runner, backend) == [backend.power_command("sleep")]
    assert outcomes(controller) == ["executed"]
    assert controller.history.read()[0].returncode == 0
    assert not (controller.directory / "state.json").exists()
    assert not controller.snapshot().executing


@pytest.mark.parametrize("after", [5, 15])  # pendant le décompte, puis pendant la grâce
def test_cancel_prevents_any_execution(make, clock, runner, backend, after: int) -> None:
    controller = make()
    controller.start("00:00:10", Shutdown())
    run_for(controller, clock, after)
    controller.cancel()
    run_for(controller, clock, 120)
    assert power_calls(runner, backend) == []
    assert outcomes(controller) == ["cancelled"]
    assert not (controller.directory / "state.json").exists()


@pytest.mark.parametrize("forced", [False, True])
def test_dry_run_never_reaches_the_real_runner(
    make, clock, runner, backend, forced: bool, caplog: pytest.LogCaptureFixture
) -> None:
    controller = make(force_dry_run=forced)
    controller.start("00:00:10", Shutdown(), dry_run=not forced)
    assert controller.snapshot().dry_run
    with caplog.at_level(logging.INFO, logger="minuteur"):
        run_for(controller, clock, 40)
    assert power_calls(runner, backend) == []
    assert outcomes(controller) == ["simulated"]
    assert "simulation" in caplog.text


def test_forced_dry_run_cannot_be_lifted(make) -> None:
    controller = make(force_dry_run=True)
    controller.start("1m", Shutdown())
    controller.change_action(Sleep(), dry_run=False)
    assert controller.snapshot().dry_run


def test_change_action_can_toggle_dry_run(make) -> None:
    controller = make()
    controller.start("1m", Shutdown(), dry_run=True)
    controller.change_action(Sleep())
    assert controller.snapshot().dry_run
    controller.change_action(Sleep(), dry_run=False)
    assert not controller.snapshot().dry_run


def test_fire_now_and_postpone(make, clock, runner, backend) -> None:
    controller = make()
    controller.start("00:00:05", Shutdown())
    run_for(controller, clock, 5)
    controller.postpone(5 * MIN)
    assert controller.snapshot().remaining == 5 * MIN
    run_for(controller, clock, 300)
    events = controller.fire_now()
    assert events == [Fired()]
    assert isinstance(controller.tick()[0], ActionFinished)
    assert power_calls(runner, backend) == [backend.power_command("shutdown")]


def test_target_time(make, clock) -> None:
    controller = make()
    controller.start("23:30", Shutdown())
    assert controller.snapshot().deadline == clock.now().replace(hour=23, minute=30)


def test_grace_disabled_by_settings(make, clock, runner, backend) -> None:
    controller = make()
    controller.update_settings(replace(controller.settings, grace_seconds=0))
    controller.start("00:00:05", Shutdown())
    assert Fired() in run_for(controller, clock, 5)
    assert power_calls(runner, backend) == [backend.power_command("shutdown")]


def test_sleep_past_deadline_shows_grace_even_when_disabled(make, clock, runner, backend) -> None:
    controller = make()
    controller.update_settings(replace(controller.settings, grace_seconds=0))
    controller.start("10m", Shutdown())
    clock.advance(timedelta(hours=3))
    assert isinstance(controller.tick()[0], GraceStarted)
    assert controller.snapshot().grace_remaining == 30 * SEC
    assert power_calls(runner, backend) == []


def test_notification_has_no_grace(make, clock) -> None:
    controller = make()
    controller.start("00:00:05", Notify("fini"))
    events = run_for(controller, clock, 5)
    assert events[0] == Fired()


def test_changing_action_updates_grace(make, clock) -> None:
    controller = make()
    controller.start("00:00:05", Notify())
    controller.change_action(Shutdown())
    assert isinstance(run_for(controller, clock, 5)[0], GraceStarted)


def test_settings_change_applies_to_current_timer(make, clock) -> None:
    controller = make()
    controller.start("00:00:05", Shutdown())
    controller.update_settings(replace(controller.settings, grace_seconds=60))
    run_for(controller, clock, 5)
    assert controller.snapshot().grace_remaining == 60 * SEC


def test_warnings_send_notifications(make, clock, runner, backend) -> None:
    controller = make()
    controller.start("6m", Shutdown())
    run_for(controller, clock, 300)
    notifications = [call for call in runner.calls if "-EncodedCommand" in call.args]
    assert len(notifications) == 2


def test_no_sound_when_disabled(make, clock, runner, backend) -> None:
    controller = make()
    controller.update_settings(replace(controller.settings, sound=False))
    controller.start("2m", Shutdown())
    run_for(controller, clock, 121)
    assert backend.sound_command() not in [call.args for call in runner.calls]


def test_start_rejects_bad_input(make, tmp_path) -> None:
    controller = make()
    with pytest.raises(DurationError):
        controller.start("bientôt", Shutdown())
    with pytest.raises(ActionInvalid) as exc:
        controller.start("1m", Hibernate())
    assert exc.value.problems[0].code == "unavailable"
    with pytest.raises(ActionInvalid):
        controller.start("1m", RunScript(str(tmp_path / "absent.bat")))
    assert controller.snapshot().state is TimerState.IDLE
    assert not (tmp_path / "state.json").exists()


def test_only_one_timer(make) -> None:
    controller = make()
    controller.start("1m", Shutdown())
    with pytest.raises(TimerBusy):
        controller.start("1m", Shutdown())
    controller.cancel()
    controller.start("2m", Shutdown())


def test_commands_need_a_timer(make) -> None:
    controller = make()
    assert controller.tick() == []
    for command in (controller.pause, controller.cancel, controller.fire_now):
        with pytest.raises(InvalidTransition):
            command()


def test_change_action_refused_during_grace_or_when_invalid(make, clock) -> None:
    controller = make()
    controller.start("00:00:05", Shutdown())
    with pytest.raises(ActionInvalid):
        controller.change_action(Hibernate())
    run_for(controller, clock, 5)
    with pytest.raises(InvalidTransition):
        controller.change_action(Sleep())


def test_last_request_is_remembered(make) -> None:
    make().start("45m", Sleep(), dry_run=True)
    last = make().settings.last
    assert last is not None
    assert (last.spec, last.action, last.dry_run) == ("45m", {"id": "sleep"}, True)


def test_script_failure_is_recorded(make, clock, runner, tmp_path) -> None:
    script = tmp_path / "a.bat"
    script.write_text("", encoding="utf-8")
    runner.result = CommandResult(returncode=2, stdout="patatras")
    controller = make()
    controller.start("00:00:05", RunScript(str(script)))
    run_for(controller, clock, 35)
    entry = controller.history.read()[0]
    assert (entry.outcome, entry.returncode, entry.output) == ("failed", 2, "patatras")


def test_script_deleted_before_deadline(make, clock, runner, backend, tmp_path) -> None:
    script = tmp_path / "a.bat"
    script.write_text("", encoding="utf-8")
    controller = make()
    controller.start("00:00:05", RunScript(str(script)))
    script.unlink()
    run_for(controller, clock, 35)
    assert power_calls(runner, backend) == []
    entry = controller.history.read()[0]
    assert entry.outcome == "failed" and "introuvable" in entry.output


def test_unexpected_error_is_recorded(make, clock, monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(self, backend, runner):
        raise RuntimeError("boum")

    monkeypatch.setattr(Shutdown, "execute", boom)
    controller = make()
    controller.start("00:00:05", Shutdown())
    run_for(controller, clock, 35)
    assert "boum" in controller.history.read()[0].output


def test_default_spawn_runs_the_action_in_a_thread(tmp_path, clock, runner, backend) -> None:
    import threading

    controller = TimerController(tmp_path, backend, runner, clock)
    controller.start("00:00:05", Notify(sound=False))
    events = run_for(controller, clock, 5)  # le fil peut finir avant le dernier tick
    for thread in threading.enumerate():
        if thread is not threading.current_thread() and not thread.daemon:
            thread.join(10)
    events += controller.tick()
    assert any(isinstance(event, ActionFinished) for event in events)
    assert not controller.snapshot().executing


def test_disk_errors_do_not_stop_the_timer(
    make, clock, runner, backend, monkeypatch: pytest.MonkeyPatch, caplog
) -> None:
    def refuse(*args, **kwargs):
        raise OSError("disque plein")

    controller = make()
    monkeypatch.setattr("minuteur.storage.state.write_json", refuse)
    monkeypatch.setattr("minuteur.storage.settings.write_json", refuse)
    monkeypatch.setattr(controller.history, "append", refuse)
    controller.start("00:00:05", Shutdown())
    run_for(controller, clock, 35)
    assert power_calls(runner, backend) == [backend.power_command("shutdown")]
    assert "disque plein" in caplog.text


# -- Reprise (F-26) --------------------------------------------------------------------------


def test_restore_nothing(make) -> None:
    assert make().restore() is Restore.NOTHING


def test_running_timer_resumes(make, clock, runner, backend) -> None:
    make().start("10m", Shutdown(), dry_run=True)
    clock.advance(4 * MIN)
    controller = make()
    assert controller.restore() is Restore.RESUMED
    snapshot = controller.snapshot()
    assert snapshot.state is TimerState.RUNNING
    assert snapshot.remaining == 6 * MIN
    assert snapshot.action == Shutdown() and snapshot.dry_run


def test_paused_timer_resumes_paused(make, clock) -> None:
    first = make()
    first.start("10m", Shutdown())
    clock.advance(MIN)
    first.pause()
    clock.advance(timedelta(days=2))
    controller = make()
    assert controller.restore() is Restore.RESUMED
    assert controller.snapshot().state is TimerState.PAUSED
    assert controller.snapshot().remaining == 9 * MIN


@pytest.mark.parametrize("in_grace", [False, True])
def test_expired_timer_waits_for_a_decision(make, clock, runner, backend, in_grace) -> None:
    first = make()
    first.start("00:00:05", Shutdown())
    if in_grace:
        run_for(first, clock, 5)
    clock.advance(timedelta(hours=1))
    runner.calls.clear()

    controller = make()
    assert controller.restore() is Restore.PENDING
    assert controller.pending is not None and controller.pending.action == Shutdown()
    run_for(controller, clock, 120)
    assert runner.calls == []
    with pytest.raises(TimerBusy):
        controller.start("1m", Shutdown())
    # Tant que l'utilisateur n'a pas répondu, la question sera reposée au prochain lancement.
    assert make().restore() is Restore.PENDING


def test_abandoning_an_expired_timer(make, clock, runner) -> None:
    make().start("00:00:05", Shutdown())
    clock.advance(MIN)
    controller = make()
    controller.restore()
    assert controller.resolve_pending(execute=False) == []
    assert outcomes(controller) == ["abandoned"]
    assert make().restore() is Restore.NOTHING
    with pytest.raises(TimerBusy):
        controller.resolve_pending(execute=False)


def test_executing_an_expired_timer_goes_through_grace(make, clock, runner, backend) -> None:
    first = make()
    first.update_settings(replace(first.settings, grace_seconds=0))
    first.start("00:00:05", Shutdown())
    clock.advance(MIN)
    runner.calls.clear()
    controller = make()
    controller.restore()
    events = controller.resolve_pending(execute=True)
    assert isinstance(events[0], GraceStarted)
    assert power_calls(runner, backend) == []
    run_for(controller, clock, 30)
    assert power_calls(runner, backend) == [backend.power_command("shutdown")]


def test_restore_with_unknown_action_is_dropped(make, tmp_path) -> None:
    make().start("10m", Shutdown())
    path = tmp_path / "state.json"
    path.write_text(path.read_text(encoding="utf-8").replace("shutdown", "danse"), encoding="utf-8")
    assert make().restore() is Restore.NOTHING
    assert not path.exists()


def test_log_file_records_the_life_of_a_timer(make, clock, tmp_path) -> None:
    from minuteur.app.logging_setup import close_logging, setup_logging

    setup_logging(tmp_path)
    setup_logging(tmp_path)  # idempotent
    try:
        controller = make()
        controller.start("00:00:05", Shutdown(), dry_run=True)
        controller.add(SEC)
        run_for(controller, clock, 40)
        controller = make()
        controller.start("1m", Shutdown())
        controller.cancel()
    finally:
        close_logging()
    text = (tmp_path / "minuteur.log").read_text(encoding="utf-8")
    for word in ("démarrage", "modification", "exécution", "code de retour", "annulation"):
        assert word in text
    assert text.count("démarrage") == 2
