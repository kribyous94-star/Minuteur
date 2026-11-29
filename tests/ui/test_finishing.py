"""Préréglages, relance et instance unique depuis la ligne de commande."""

from __future__ import annotations

import io
from collections.abc import Callable
from datetime import UTC
from pathlib import Path

import pytest

from fakes import FakeClock, FakeRunner
from minuteur.__main__ import build_parser
from minuteur.actions import Hibernate, Notify, Shutdown
from minuteur.app.controller import (
    ActionInvalid,
    NothingToRelaunch,
    TimerController,
)
from minuteur.app.formatting import describe_error
from minuteur.app.instance import InstanceServer, instance_lock
from minuteur.storage.settings import TimerRequest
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


@pytest.fixture
def cli(make, clock) -> Callable:
    def run(*argv: str):
        out = io.StringIO()
        args = build_parser().parse_args(list(argv))
        code = run_cli(args, make(), out, lambda seconds: clock.advance(1))
        return code, out.getvalue()

    return run


def test_presets_are_saved_sorted_replaced_and_deleted(make) -> None:
    controller = make()
    controller.save_preset("zèbre", "1h", Shutdown(), False)
    controller.save_preset("Alpha", "5m", Notify(), True)
    controller.save_preset("zèbre", "2h", Shutdown(), False)
    names = [preset.name for preset in make().settings.presets]
    assert names == ["Alpha", "zèbre"]
    assert make().find_preset("zèbre").request.spec == "2h"
    controller.delete_preset("Alpha")
    assert make().find_preset("Alpha") is None


def test_invalid_preset_is_refused(make) -> None:
    with pytest.raises(ActionInvalid):
        make().save_preset("x", "1h", Hibernate(), False)
    with pytest.raises(ValueError):
        make().save_preset("x", "bof", Shutdown(), False)
    assert make().settings.presets == ()


def test_relaunch_last(make) -> None:
    with pytest.raises(NothingToRelaunch) as exc:
        make().relaunch_last()
    assert "relancer" in describe_error(exc.value)
    controller = make()
    controller.start("45m", Shutdown(), dry_run=True)
    controller.cancel()
    controller.relaunch_last()
    snapshot = controller.snapshot()
    assert snapshot.action == Shutdown() and snapshot.dry_run


def test_unreadable_request_is_refused(make) -> None:
    with pytest.raises(ActionInvalid):
        make().start_request(TimerRequest("1h", {"id": "danse"}))


@pytest.mark.parametrize("dry", [False, True])
def test_cli_preset_and_last(cli, make, runner, dry: bool) -> None:
    make().save_preset("Nuit", "00:00:03", Shutdown(), False)
    code, out = cli("preset", "Nuit", *(["--dry-run"] if dry else []))
    assert code == 0, out
    assert ("simulé" in out) is dry
    code, out = cli("last")
    assert code == 0, out
    assert "Éteindre" in out


def test_cli_lists_presets(cli, make) -> None:
    assert "Aucun préréglage" in cli("presets")[1]
    make().save_preset("Nuit", "1h", Shutdown(), True)
    assert "Nuit  —  1h  Éteindre  (simulé)" in cli("presets")[1]


def test_cli_preset_errors(cli, make, runner) -> None:
    assert cli("preset", "absent")[0] == 2
    assert cli("last")[0] == 1
    make().save_preset("Nuit", "1h", Shutdown(), False)
    make().start("1h", Shutdown(), dry_run=True)
    code, out = cli("preset", "Nuit")
    assert code == 1 and "resume" in out
    path = make().directory / "settings.json"
    path.write_text(path.read_text(encoding="utf-8").replace("shutdown", "??"), encoding="utf-8")
    code, out = cli("preset", "Nuit", "--replace")
    assert code == 1 and "??" in out
    assert make().has_saved_timer()  # rien n'a été abandonné
    assert runner.calls == []


def test_cli_refuses_a_second_instance(cli, make, runner) -> None:
    directory = make().directory
    lock = instance_lock(directory)
    assert lock.acquire()
    server = InstanceServer(directory)
    try:
        code, out = cli("start", "1h", "--action", "shutdown")
        assert code == 1 and "déjà ouvert" in out
        assert server.show_requested()
        assert cli("history")[0] == 0  # la consultation reste possible
    finally:
        server.close()
        lock.release()
    assert runner.calls == []
