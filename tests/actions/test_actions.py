"""Actions, vérifiées avec un FakeRunner : rien n'est exécuté."""

from __future__ import annotations

from pathlib import Path

import pytest

from fakes import FakeRunner
from minuteur.actions import (
    ActionError,
    Notify,
    RunScript,
    Shutdown,
    action_class,
    action_from_dict,
    action_ids,
)
from minuteur.system.base import POWER_ACTIONS
from minuteur.system.linux import LinuxBackend
from minuteur.system.runner import CommandResult
from minuteur.system.windows import WindowsBackend


def linux(*present: str) -> LinuxBackend:
    return LinuxBackend(
        env={"XDG_SESSION_ID": "1"},
        which=lambda name: name if name in present else None,
        read_text=lambda path: "mem disk",
        is_executable=lambda path: False,
    )


WINDOWS = WindowsBackend(env={}, hibernate_enabled=lambda: False)


def test_registry_lists_every_action() -> None:
    assert set(action_ids()) == {*POWER_ACTIONS, "run_script", "notify"}


@pytest.mark.parametrize("action_id", POWER_ACTIONS)
def test_power_action_hands_the_backend_command_to_the_runner(action_id: str) -> None:
    backend = linux("systemctl", "loginctl")
    runner = FakeRunner()
    action = action_class(action_id).from_dict({"id": action_id})
    assert action.destructive
    result = action.execute(backend, runner)
    assert result.success
    assert [call.args for call in runner.calls] == [backend.power_command(action_id)]


def test_unavailable_power_action_runs_nothing() -> None:
    runner = FakeRunner()
    result = action_from_dict({"id": "hibernate"}).execute(WINDOWS, runner)
    assert not result.success
    assert result.problems[0].code == "unavailable"
    assert runner.calls == []


def test_command_failure_is_reported() -> None:
    runner = FakeRunner(CommandResult(returncode=1, stderr="refus\n"))
    result = Shutdown().execute(WINDOWS, runner)
    assert not result.success
    assert result.returncode == 1
    assert result.output == "refus"


@pytest.fixture
def script(tmp_path: Path) -> Path:
    path = tmp_path / "essai.sh"
    path.write_text("exit 0\n", encoding="utf-8")
    return path


def test_script_runs_in_its_folder_by_default(script: Path) -> None:
    runner = FakeRunner()
    result = RunScript(str(script), ("a", "b c")).execute(linux(), runner)
    assert result.success
    call = runner.calls[0]
    assert call.args == ["sh", str(script), "a", "b c"]
    assert call.cwd == str(script.parent)
    assert call.timeout == 3600


def test_script_with_explicit_folder_and_timeout(script: Path, tmp_path: Path) -> None:
    folder = tmp_path / "travail"
    folder.mkdir()
    runner = FakeRunner()
    RunScript(str(script), cwd=str(folder), timeout=None).execute(linux(), runner)
    assert runner.calls[0].cwd == str(folder)
    assert runner.calls[0].timeout is None


def test_relative_script_path_is_made_absolute(
    script: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(script.parent)
    runner = FakeRunner()
    RunScript("essai.sh").execute(linux(), runner)
    assert runner.calls[0].args == ["sh", str(script)]


@pytest.mark.parametrize(
    ("changes", "code"),
    [
        ({"path": "  "}, "script_missing"),
        ({"path": "absent.sh"}, "script_not_found"),
        ({"cwd": "dossier-absent"}, "cwd_not_found"),
        ({"args": ("a\0",)}, "script_unsafe"),
        ({"timeout": 0}, "timeout_invalid"),
    ],
)
def test_script_validation(script: Path, changes: dict, code: str) -> None:
    action = RunScript(**{"path": str(script), **changes})
    assert code in [problem.code for problem in action.validate(linux())]


@pytest.mark.parametrize(("backend", "name"), [(linux(), "a.bat"), (WINDOWS, "a.sh")])
def test_script_extension_depends_on_the_system(tmp_path: Path, backend, name: str) -> None:
    path = tmp_path / name
    path.write_text("", encoding="utf-8")
    codes = [problem.code for problem in RunScript(str(path)).validate(backend)]
    assert "script_extension" in codes


def test_script_extension_is_case_insensitive(tmp_path: Path) -> None:
    path = tmp_path / "A.SH"
    path.write_text("", encoding="utf-8")
    assert RunScript(str(path)).validate(linux()) == []


def test_script_is_validated_again_when_executed(script: Path) -> None:
    action = RunScript(str(script))
    assert action.validate(linux()) == []
    script.unlink()
    runner = FakeRunner()
    result = action.execute(linux(), runner)
    assert result.problems[0].code == "script_not_found"
    assert runner.calls == []


def test_notify_plays_sound_then_shows_message() -> None:
    backend = linux("notify-send", "paplay")
    runner = FakeRunner()
    action = Notify("Fini")
    assert not action.destructive
    assert action.validate(backend) == []
    assert action.execute(backend, runner).success
    assert [call.args[0] for call in runner.calls] == ["paplay", "notify-send"]


def test_notify_without_sound() -> None:
    runner = FakeRunner()
    Notify(sound=False).execute(linux("notify-send", "paplay"), runner)
    assert [call.args[0] for call in runner.calls] == ["notify-send"]


def test_notify_without_notification_tool_still_succeeds() -> None:
    result = Notify().execute(linux(), FakeRunner())
    assert result.success
    assert result.problems[0].code == "notification_unavailable"


@pytest.mark.parametrize(
    "action",
    [Shutdown(), Notify("m", "t", False), RunScript("/a.sh", ("x",), "/tmp", 12.0)],
)
def test_actions_survive_serialisation(action) -> None:
    assert action_from_dict(action.to_dict()) == action


@pytest.mark.parametrize(
    "data",
    [
        None,
        {},
        {"id": 3},
        {"id": "inconnue"},
        {"id": "run_script"},
        {"id": "run_script", "path": "a", "args": "x"},
        {"id": "run_script", "path": "a", "args": [1]},
        {"id": "run_script", "path": "a", "timeout": "1"},
        {"id": "run_script", "path": "a", "cwd": 1},
        {"id": "notify", "sound": "oui"},
    ],
)
def test_invalid_descriptions_are_rejected(data: object) -> None:
    with pytest.raises(ActionError):
        action_from_dict(data)
