"""Persistance des options, annulation sur disque récalcitrant, échéance dans l'historique."""

from __future__ import annotations

import io
import json
from collections.abc import Callable
from datetime import UTC, timedelta
from pathlib import Path

import pytest

from fakes import FakeClock, FakeRunner
from minuteur.__main__ import build_parser
from minuteur.actions import RunScript, Shutdown
from minuteur.app.controller import Restore, StateNotSaved, TimerController
from minuteur.core.timer import GraceStarted
from minuteur.storage.state import StateStore
from minuteur.system.windows import WindowsBackend
from minuteur.ui.cli import run_cli


@pytest.fixture
def runner() -> FakeRunner:
    return FakeRunner()


@pytest.fixture
def make(tmp_path: Path, clock: FakeClock, runner: FakeRunner) -> Callable:
    def build() -> TimerController:
        backend = WindowsBackend(env={}, hibernate_enabled=lambda: False)
        return TimerController(tmp_path, backend, runner, clock, spawn=lambda job: job(), tz=UTC)

    return build


def run_for(controller: TimerController, clock: FakeClock, seconds: int) -> list:
    events = []
    for _ in range(seconds):
        clock.advance(1)
        events += controller.tick()
    return events


def test_timer_options_survive_a_restart(make, clock, runner) -> None:
    first = make()
    first.start("00:00:10", Shutdown(), True, grace_seconds=600, sound=False)
    controller = make()
    assert controller.restore() is Restore.RESUMED
    events = run_for(controller, clock, 10)
    assert isinstance(events[0], GraceStarted)
    assert controller.snapshot().grace_remaining == timedelta(seconds=600)
    assert runner.calls == []  # « sans son » conservé


def test_options_do_not_leak_to_the_next_timer(make, clock) -> None:
    controller = make()
    controller.start("1h", Shutdown(), True, grace_seconds=600)
    controller.cancel()
    controller.start("00:00:02", Shutdown(), True)
    run_for(controller, clock, 2)
    assert controller.snapshot().grace_remaining == timedelta(seconds=30)


@pytest.mark.parametrize("value", [-1, 601, "600", True])
def test_invalid_saved_option_is_ignored(make, tmp_path, value) -> None:
    make().start("1h", Shutdown(), True)
    path = tmp_path / "state.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["grace_seconds"], data["sound"] = value, "non"
    path.write_text(json.dumps(data), encoding="utf-8")
    saved = StateStore(tmp_path).load()
    assert saved is not None and (saved.grace_seconds, saved.sound) == (None, None)


def refuse_unlink(monkeypatch: pytest.MonkeyPatch) -> None:
    original = Path.unlink

    def unlink(self, missing_ok=False):
        if self.name == "state.json":
            raise PermissionError("verrouillé")
        original(self, missing_ok=missing_ok)

    monkeypatch.setattr(Path, "unlink", unlink)


def test_cancelled_timer_never_comes_back_when_the_file_cannot_be_deleted(
    make, monkeypatch
) -> None:
    controller = make()
    controller.start("1h", Shutdown(), True)
    refuse_unlink(monkeypatch)
    controller.cancel()  # le fichier est neutralisé à défaut d'être supprimé
    again = make()
    assert again.restore() is Restore.NOTHING
    assert again.corrupted_files == []


def test_cancellation_is_recorded_even_if_the_disk_refuses_everything(make, monkeypatch) -> None:
    def locked() -> None:
        raise OSError("verrouillé")

    controller = make()
    controller.start("1h", Shutdown(), True)
    monkeypatch.setattr(controller._state_store, "clear", locked)
    with pytest.raises(StateNotSaved):
        controller.cancel()
    assert not controller.snapshot().active
    assert controller.history.read()[0].outcome == "cancelled"


def test_history_keeps_the_deadline(make, clock) -> None:
    controller = make()
    start = clock.now()
    controller.start("1h", Shutdown(), True)
    controller.add(timedelta(minutes=5))
    controller.pause()
    controller.cancel()
    entry = controller.history.read()[0]
    assert entry.deadline == start + timedelta(minutes=65)


def cli(make, clock, *argv: str, interrupt: bool = False, prepare=None) -> tuple[int, str]:
    out = io.StringIO()
    controller = make()
    if prepare:
        prepare(controller)

    def sleep(seconds: float) -> None:
        if interrupt:
            raise KeyboardInterrupt
        clock.advance(1)

    code = run_cli(build_parser().parse_args(list(argv)), controller, out, sleep)
    return code, out.getvalue()


@pytest.mark.parametrize(
    ("options", "expected"),
    [([], 3600), (["--timeout", "90"], 5400), (["--timeout", "0"], None)],
)
def test_cli_script_timeout(make, clock, tmp_path, options, expected) -> None:
    script = tmp_path / "a.bat"
    script.write_text("", encoding="utf-8")
    code, out = cli(make, clock, "start", "00:00:02", "--script", str(script), *options)
    assert code == 0, out
    assert make().history.read()[0].action == RunScript(str(script), timeout=expected).to_dict()


@pytest.mark.parametrize("value", ["-1", "inf", "nan", "1e9"])
def test_cli_refuses_impossible_timeouts(value: str) -> None:
    with pytest.raises(SystemExit):
        build_parser().parse_args(["start", "1h", "--script", "a.bat", f"--timeout={value}"])


def test_cli_timeout_needs_a_script(make, clock) -> None:
    code, out = cli(make, clock, "start", "1h", "--action", "sleep", "--timeout", "5")
    assert code == 2 and "--timeout" in out


def test_cli_ctrl_c_reports_a_state_that_cannot_be_erased(make, clock) -> None:
    def break_disk(controller) -> None:
        def locked() -> None:
            raise OSError("verrouillé")

        controller._state_store.clear = locked

    code, out = cli(
        make, clock, "start", "1h", "--action", "shutdown", interrupt=True, prepare=break_disk
    )
    assert code == 130
    assert "pas pu être effacé" in out
