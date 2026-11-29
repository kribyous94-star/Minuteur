"""Fenêtres réelles (masquées), contrôleur factice : rien n'est jamais exécuté."""

from __future__ import annotations

import contextlib
from collections.abc import Callable, Iterator
from datetime import UTC, timedelta
from pathlib import Path

import pytest

from fakes import FakeClock, FakeRunner
from minuteur.actions import Notify, RunScript, Shutdown
from minuteur.app.controller import TimerController
from minuteur.core.timer import TimerState
from minuteur.system.windows import WindowsBackend

tk = pytest.importorskip("tkinter")

from minuteur.ui.gui import dialogs, main_window  # noqa: E402

pytestmark = pytest.mark.gui


class FakePrompts:
    def __init__(self) -> None:
        self.close_choice: str | None = None
        self.execute = False
        self.script = ""
        self.questions: list[str] = []

    def ask_close(self, master) -> str | None:
        self.questions.append("close")
        return self.close_choice

    def ask_execute_pending(self, master, message: str) -> bool:
        self.questions.append(message)
        return self.execute

    def choose_script(self, master, extensions) -> str:
        return self.script


@pytest.fixture(autouse=True)
def _keep_windows_hidden(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(dialogs, "bring_to_front", lambda window: window.withdraw())


@pytest.fixture
def root() -> Iterator[tk.Tk]:
    root = tk.Tk()
    root.withdraw()
    yield root
    with contextlib.suppress(tk.TclError):  # déjà fermée par le test
        root.destroy()


@pytest.fixture
def runner() -> FakeRunner:
    return FakeRunner()


@pytest.fixture
def make(tmp_path: Path, root: tk.Tk, clock: FakeClock, runner: FakeRunner) -> Callable:
    def build(**kwargs):
        backend = WindowsBackend(env={}, hibernate_enabled=lambda: False)
        controller = TimerController(
            tmp_path, backend, runner, clock, spawn=lambda job: job(), tz=UTC, **kwargs
        )
        return main_window.MainWindow(root, controller, FakePrompts(), now=clock.now)

    return build


def run_for(window, clock: FakeClock, seconds: int) -> None:
    for _ in range(seconds):
        clock.advance(1)
        window.tick()


def disabled(button) -> bool:
    return button.instate(["disabled"])


def select(window, action_id: str) -> None:
    from minuteur.ui.gui.presenter import ActionForm

    window.load_form(ActionForm(action_id))


def power_calls(runner: FakeRunner) -> list:
    return [call for call in runner.calls if any("shutdown.exe" in part for part in call.args)]


def test_initial_state(make) -> None:
    window = make()
    assert window.time_label.cget("text") == "00:00:00"
    assert not disabled(window.start_button)
    assert disabled(window.pause_button) and disabled(window.cancel_button)


def test_start_pause_adjust_cancel(make, clock) -> None:
    window = make()
    window.spec.set("10m")
    select(window, "shutdown")
    window.start_button.invoke()
    assert window.time_label.cget("text") == "00:10:00"
    assert "Éteindre" in window.action_label.cget("text")
    assert disabled(window.start_button)

    window.adjust_buttons[5].invoke()
    window.adjust_buttons[-1].invoke()
    assert window.time_label.cget("text") == "00:14:00"
    window.pause_button.invoke()
    assert window.controller.snapshot().state is TimerState.PAUSED
    window.pause_button.invoke()
    assert window.controller.snapshot().state is TimerState.RUNNING

    window.spec.set("1m")
    window.set_button.invoke()
    assert window.time_label.cget("text") == "00:01:00"
    select(window, "sleep")
    window.change_button.invoke()
    assert "veille" in window.action_label.cget("text")

    window.cancel_button.invoke()
    assert window.controller.snapshot().state is TimerState.CANCELLED


def test_invalid_input_is_shown_in_the_window(make) -> None:
    window = make()
    window.spec.set("jamais")
    window.start_button.invoke()
    assert "jamais" in window.feedback_label.cget("text")
    window.spec.set("1m")
    window.start()
    window.spec.set("23:30")
    window.set_button.invoke()
    assert "23:30" in window.feedback_label.cget("text")


def test_grace_dialog_appears_and_cancels(make, clock, runner) -> None:
    window = make()
    window.spec.set("00:00:05")
    select(window, "shutdown")
    window.start()
    run_for(window, clock, 5)
    dialog = window.grace_dialog
    assert dialog is not None
    assert dialog.countdown.cget("text") == "00:00:30"
    dialog.cancel_button.invoke()
    assert window.grace_dialog is None
    run_for(window, clock, 60)
    assert power_calls(runner) == []


def test_grace_dialog_postpone_then_execute(make, clock, runner) -> None:
    window = make()
    window.spec.set("00:00:05")
    select(window, "shutdown")
    window.start()
    run_for(window, clock, 5)
    window.grace_dialog.postpone_buttons[0].invoke()
    assert window.grace_dialog is None
    assert window.time_label.cget("text") == "00:05:00"
    run_for(window, clock, 300)
    window.grace_dialog.now_button.invoke()
    window.tick()
    assert len(power_calls(runner)) == 1
    assert "exécuté" in window.feedback_label.cget("text")


def test_grace_dialog_is_brought_back_after_sleep(make, clock, monkeypatch) -> None:
    window = make()
    window.spec.set("00:00:05")
    select(window, "shutdown")
    window.start()
    run_for(window, clock, 5)
    shown = []
    monkeypatch.setattr(window.grace_dialog, "show", lambda: shown.append(True))
    clock.advance(timedelta(hours=1))
    window.tick()
    assert shown == [True]


def test_notification_shows_a_message(make, clock) -> None:
    window = make()
    window.spec.set("00:00:05")
    select(window, "notify")
    window.message.set("Le thé est prêt")
    window.start()
    run_for(window, clock, 6)
    assert window.message_dialog.label.cget("text") == "Le thé est prêt"


def test_failure_shows_a_message(make, clock, runner) -> None:
    from minuteur.system.runner import CommandResult

    window = make()
    window.spec.set("00:00:05")
    select(window, "shutdown")
    window.start()
    runner.result = CommandResult(returncode=5)
    run_for(window, clock, 36)
    assert "Code de retour : 5" in window.message_dialog.label.cget("text")


def test_dry_run_option(make, clock, runner) -> None:
    window = make()
    window.spec.set("00:00:05")
    select(window, "shutdown")
    window.dry_run.set(True)
    window.start()
    assert "SIMULATION" in window.simulation_label.cget("text")
    run_for(window, clock, 36)
    assert power_calls(runner) == []
    assert "simulé" in window.feedback_label.cget("text")


def test_forced_dry_run_locks_the_checkbox(make) -> None:
    window = make(force_dry_run=True)
    assert window.dry_run.get()
    assert window.dry_run_box.instate(["disabled"])


def test_script_fields_and_browse(make, root) -> None:
    window = make()
    path_entry = window._script_widgets[1]
    select(window, "shutdown")
    assert path_entry.winfo_manager() == ""
    select(window, "run_script")
    assert path_entry.winfo_manager() == "grid"
    window.prompts.script = ""
    window.browse()
    assert window.script_path.get() == ""
    window.prompts.script = "C:/a.bat"
    window.browse()
    assert window.script_path.get() == "C:/a.bat"


def test_last_request_fills_the_form(make) -> None:
    first = make()
    first.controller.start("45m", Notify("salut"), dry_run=True)
    second = make()
    assert second.spec.get() == "45m"
    assert second.message.get() == "salut"
    assert second.dry_run.get()


def test_close_without_timer(make) -> None:
    window = make()
    window.close()
    assert window.closed
    assert window.prompts.questions == []


@pytest.mark.parametrize("choice", [None, "keep"])
def test_close_can_be_refused_or_minimised(make, choice) -> None:
    window = make()
    window.controller.start("1h", Shutdown())
    window.prompts.close_choice = choice
    window.close()
    assert not window.closed
    assert window.controller.snapshot().active


def test_close_can_cancel_the_timer(make) -> None:
    window = make()
    window.run()
    window.controller.start("1h", Shutdown())
    window.prompts.close_choice = "cancel"
    window.close()
    assert window.closed
    assert not window.controller.snapshot().active
    window._loop()  # sans effet après fermeture


def test_loop_ticks_and_reschedules(make, clock, monkeypatch) -> None:
    window = make()
    ticks = []
    monkeypatch.setattr(window, "tick", lambda: ticks.append(True))
    window._loop()
    assert ticks == [True]
    assert window._after_id is not None


def test_restore_resumes_and_fills_the_form(make, tmp_path) -> None:
    script = tmp_path / "a.bat"
    script.write_text("", encoding="utf-8")
    make().controller.start("1h", RunScript(str(script), ("x y",)), dry_run=True)
    window = make()
    window.restore()
    assert window.controller.snapshot().state is TimerState.RUNNING
    assert window.script_args.get() == '"x y"'
    assert window.dry_run.get()


@pytest.mark.parametrize("execute", [False, True])
def test_restore_asks_when_expired(make, clock, runner, execute) -> None:
    make().controller.start("00:00:05", Shutdown())
    clock.advance(timedelta(hours=1))
    window = make()
    window.prompts.execute = execute
    window.restore()
    assert "Éteindre" in window.prompts.questions[0]
    assert (window.grace_dialog is not None) is execute
    assert power_calls(runner) == []


def test_history_dialog(make) -> None:
    window = make()
    window.controller.start("1h", Shutdown())
    window.cancel()
    dialog = window.show_history()
    values = [dialog.tree.item(item, "values") for item in dialog.tree.get_children()]
    assert len(values) == 1 and "Annulé" in values[0]


def test_settings_dialog(make) -> None:
    window = make()
    dialog = window.show_settings()
    dialog.grace.set("abc")
    dialog.save()
    assert dialog.winfo_exists() and dialog.error.cget("text")
    dialog.grace.set("10")
    dialog.warnings.set("2")
    dialog.sound.set(False)
    dialog.save()
    assert not dialog.winfo_exists()
    settings = window.controller.settings
    assert (settings.grace_seconds, settings.warning_seconds, settings.sound) == (10, (120,), False)


def test_close_dialog_choices(root) -> None:
    for choice in ("cancel", "keep", None):
        dialog = dialogs.CloseDialog(root)
        dialog.buttons[choice].invoke()
        assert dialog.choice == choice


def test_prompts(root, monkeypatch: pytest.MonkeyPatch) -> None:
    prompts = dialogs.Prompts()
    monkeypatch.setattr(root, "wait_window", lambda dialog: dialog.choose("keep"))
    monkeypatch.setattr(dialogs.CloseDialog, "grab_set", lambda self: None)
    assert prompts.ask_close(root) == "keep"
    monkeypatch.setattr(dialogs.messagebox, "askyesno", lambda *a, **k: k["default"] == "no")
    assert prompts.ask_execute_pending(root, "?") is True  # « non » est la réponse par défaut
    monkeypatch.setattr(dialogs.filedialog, "askopenfilename", lambda **k: k["filetypes"][0][1])
    assert prompts.choose_script(root, (".bat", ".cmd")) == "*.bat *.cmd"


def test_real_bring_to_front(root, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.undo()
    calls = []
    for name in ("deiconify", "attributes", "lift", "focus_force"):
        monkeypatch.setattr(root, name, lambda *args, n=name: calls.append(n))
    dialogs.bring_to_front(root)
    assert calls == ["deiconify", "attributes", "lift", "focus_force"]


def test_corrupted_files_are_reported(make, tmp_path) -> None:
    (tmp_path / "settings.json").write_text("{", encoding="utf-8")
    (tmp_path / "state.json").write_text("{", encoding="utf-8")
    window = make()
    window.restore()
    text = window.feedback_label.cget("text")
    assert "settings.json" in text and "state.json" in text
