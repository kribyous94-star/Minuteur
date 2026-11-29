"""Ligne de commande avec horloge factice : le temps avance à chaque attente."""

from __future__ import annotations

import io
from collections.abc import Callable
from datetime import UTC, timedelta
from pathlib import Path

import pytest

from fakes import FakeClock, FakeRunner
from minuteur.__main__ import build_parser, main
from minuteur.actions import Shutdown
from minuteur.app.controller import TimerController
from minuteur.app.logging_setup import close_logging
from minuteur.system.runner import CommandResult
from minuteur.system.windows import WindowsBackend
from minuteur.ui.cli import run_cli


@pytest.fixture
def runner() -> FakeRunner:
    return FakeRunner()


@pytest.fixture
def make(tmp_path: Path, clock: FakeClock, runner: FakeRunner) -> Callable:
    def build(**kwargs) -> TimerController:
        backend = WindowsBackend(env={}, hibernate_enabled=lambda: False)
        return TimerController(
            tmp_path, backend, runner, clock, spawn=lambda job: job(), tz=UTC, **kwargs
        )

    return build


@pytest.fixture
def cli(make, clock) -> Callable:
    """Lance une commande ; ``interrupt_at`` simule Ctrl+C après N attentes."""

    def run(*argv: str, controller=None, interrupt_at=(), answer="", tty=False):
        out = io.StringIO()
        out.isatty = lambda: tty
        waits = [0]

        def sleep(seconds: float) -> None:
            waits[0] += 1
            assert waits[0] < 20000, "boucle sans fin"
            if waits[0] in interrupt_at:
                raise KeyboardInterrupt
            clock.advance(1)

        def ask(prompt: str) -> str:
            if isinstance(answer, BaseException):
                raise answer
            return answer

        args = build_parser().parse_args(list(argv))
        code = run_cli(args, controller or make(), out, sleep, ask)
        return code, out.getvalue()

    return run


def power_calls(runner: FakeRunner) -> list:
    return [call for call in runner.calls if any("shutdown.exe" in part for part in call.args)]


def test_start_executes_at_the_deadline(cli, runner) -> None:
    code, out = cli("start", "00:00:05", "--action", "shutdown")
    assert code == 0
    assert len(power_calls(runner)) == 1
    assert "échéance" in out and "délai de grâce" in out and "exécuté" in out


@pytest.mark.parametrize(
    "argv",
    [
        ("start", "00:00:05", "--action", "shutdown", "--dry-run"),
        ("--dry-run", "start", "00:00:05", "--action", "shutdown"),
    ],
)
def test_dry_run_on_either_side_of_the_subcommand(cli, runner, argv) -> None:
    code, out = cli(*argv)
    assert code == 0
    assert power_calls(runner) == []
    assert "SIMULATION" in out and "simulé" in out


@pytest.mark.parametrize("interrupt_at", [2, 8])  # pendant le décompte, puis pendant la grâce
def test_ctrl_c_cancels(cli, runner, make, interrupt_at: int) -> None:
    code, out = cli("start", "00:00:05", "--action", "shutdown", interrupt_at=(interrupt_at,))
    assert code == 130
    assert "annulé" in out
    assert power_calls(runner) == []
    assert not make().has_saved_timer()


def test_ctrl_c_after_the_action_started_waits_for_it(make, cli) -> None:
    jobs = []
    controller = make()
    controller._spawn = jobs.append

    def sleep_hook(original=controller.tick):
        events = original()
        if jobs and controller.snapshot().executing and len(jobs) == 1:
            jobs.append(None)
        elif len(jobs) == 2:
            jobs[0]()
            jobs.clear()
        return events

    controller.tick = sleep_hook
    code, out = cli(
        "start",
        "00:00:02",
        "--action",
        "notify",
        "--no-sound",
        controller=controller,
        interrupt_at=(3,),
    )
    assert code == 0
    assert "ne peut plus être annulée" in out


def test_grace_option_is_not_persisted(cli, runner, make) -> None:
    code, out = cli("start", "00:00:05", "--action", "shutdown", "--grace", "0")
    assert code == 0
    assert "délai de grâce" not in out
    assert make().settings.grace_seconds == 30


def test_no_sound(cli, runner) -> None:
    cli("start", "00:00:05", "--action", "shutdown", "--no-sound")
    assert len(runner.calls) == 1


def test_interactive_terminal_rewrites_one_line(cli) -> None:
    code, out = cli("start", "6m", "--action", "shutdown", "--dry-run", tty=True)
    assert code == 0
    assert "\r00:05:59  Éteindre" in out
    assert "Plus que 5 min." in out and "Plus que 1 min." in out


def test_notification_prints_its_message(cli) -> None:
    code, out = cli("start", "00:00:02", "--action", "notify", "--message", "Le thé")
    assert code == 0
    assert "Le thé" in out


def test_script_with_arguments(cli, runner, tmp_path, monkeypatch) -> None:
    (tmp_path / "a.bat").write_text("", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    code, _ = cli("start", "00:00:02", "--script", "a.bat", "--arg", "un", "--arg=-x")
    assert code == 0
    call = next(call for call in runner.calls if "call" in call.args)
    assert call.args[-3:] == [str(tmp_path / "a.bat"), "un", "-x"]


def test_script_failure_gives_exit_code_1(cli, runner, tmp_path) -> None:
    script = tmp_path / "a.bat"
    script.write_text("", encoding="utf-8")
    runner.result = CommandResult(returncode=4)
    code, out = cli("start", "00:00:02", "--script", str(script))
    assert code == 1
    assert "Code de retour : 4" in out


@pytest.mark.parametrize(
    ("argv", "code", "expected"),
    [
        (("start", "5m"), 2, "--action"),
        (("start", "5m", "--action", "sleep", "--arg", "x"), 2, "run_script"),
        (("start", "5m", "--action", "sleep", "--message", "x"), 2, "notify"),
        (("start", "plus tard", "--action", "sleep"), 2, "non reconnue"),
        (("start", "5m", "--action", "hibernate"), 1, "indisponible"),
        (("start", "5m", "--action", "run_script"), 1, "Aucun script"),
    ],
)
def test_refused_commands(cli, runner, argv, code, expected) -> None:
    result, out = cli(*argv)
    assert (result, expected in out) == (code, True), out
    assert runner.calls == []


@pytest.mark.parametrize(
    "argv",
    [
        ["start"],
        ["start", "5m", "--action", "danse"],
        ["start", "5m", "--grace", "-1"],
        ["start", "5m", "--grace", "x"],
        ["inconnue"],
    ],
)
def test_usage_errors_exit_with_2(argv: list[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        build_parser().parse_args(argv)
    assert exc.value.code == 2


def test_interrupted_timer_is_not_silently_replaced(cli, make) -> None:
    make().start("1h", Shutdown(), dry_run=True)
    code, out = cli("start", "5m", "--action", "sleep")
    assert code == 1 and "resume" in out
    code, out = cli("start", "bof", "--action", "sleep", "--replace")
    assert code == 2 and make().has_saved_timer()
    code, _ = cli("start", "00:00:02", "--action", "sleep", "--dry-run", "--replace")
    assert code == 0
    assert [entry.outcome for entry in make().history.read()] == ["abandoned", "simulated"]


def test_replace_without_saved_timer_and_with_unreadable_one(cli, make, tmp_path) -> None:
    make().discard_saved_timer()
    make().start("1h", Shutdown())
    path = tmp_path / "state.json"
    path.write_text(path.read_text(encoding="utf-8").replace("shutdown", "??"), encoding="utf-8")
    make().discard_saved_timer()
    assert not make().has_saved_timer()


def test_resume_nothing(cli) -> None:
    code, out = cli("resume")
    assert code == 1 and "Aucun" in out


@pytest.mark.parametrize("paused", [False, True])
def test_resume_running_or_paused_timer(cli, make, clock, runner, paused) -> None:
    first = make()
    first.start("00:00:20", Shutdown(), dry_run=True)
    if paused:
        first.pause()
    clock.advance(5)
    code, out = cli("resume")
    assert code == 0
    assert "SIMULATION" in out
    assert power_calls(runner) == []


@pytest.mark.parametrize(
    ("answer", "code", "kept"),
    [("o", 0, False), ("n", 130, False), (EOFError(), 130, True)],
)
def test_resume_expired_timer_asks_first(cli, make, clock, runner, answer, code, kept) -> None:
    make().start("00:00:05", Shutdown())
    clock.advance(timedelta(hours=1))
    result, out = cli("resume", answer=answer)
    assert result == code, out
    assert len(power_calls(runner)) == (1 if code == 0 else 0)
    assert make().has_saved_timer() is kept


def test_history(cli) -> None:
    assert "vide" in cli("history")[1]
    cli("start", "00:00:02", "--action", "notify", "--no-sound")
    code, out = cli("history")
    assert code == 0 and "Notification" in out


def test_actions_list_marks_unavailable(cli) -> None:
    code, out = cli("actions")
    assert code == 0
    assert "hibernate" in out and "(indisponible)" in out


def test_main_dispatches_subcommands(capsys: pytest.CaptureFixture[str]) -> None:
    try:
        assert main(["history"]) == 0
    finally:
        close_logging()
    assert "vide" in capsys.readouterr().out


def test_corrupted_settings_are_reported(cli, tmp_path) -> None:
    (tmp_path / "settings.json").write_text("{", encoding="utf-8")
    assert "settings.json" in cli("history")[1]
