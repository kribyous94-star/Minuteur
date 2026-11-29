"""Relecture : ne jamais laisser croire à une simulation ou à une annulation."""

from __future__ import annotations

from dataclasses import replace

import pytest

from gui_helpers import power_calls, run_for
from minuteur.actions import RunScript, Shutdown
from minuteur.core.timer import TimerState
from minuteur.storage.settings import Preset, TimerRequest

tk = pytest.importorskip("tkinter")

from tkinter import ttk  # noqa: E402

from minuteur.ui.gui import dialogs  # noqa: E402

pytestmark = pytest.mark.gui

SIMULATED = Preset("essai", TimerRequest("1h", {"id": "shutdown"}, True))
REAL = Preset("nuit", TimerRequest("1h", {"id": "shutdown"}, False))


def with_presets(window) -> None:
    settings = replace(window.controller.settings, presets=(SIMULATED, REAL))
    window.controller.update_settings(settings)


def test_choosing_a_simulated_preset_does_not_tick_the_box_of_a_real_timer(make) -> None:
    window = make()
    with_presets(window)
    window.controller.start("1h", Shutdown())
    window.refresh()
    window.preset_name.set("essai")
    window.load_preset()
    assert window.dry_run.get() is False


def test_a_real_preset_replacing_simulation_is_announced(make) -> None:
    window = make()
    with_presets(window)
    window.dry_run.set(True)
    window.preset_name.set("nuit")
    window.load_preset()
    assert window.dry_run.get() is False
    assert "pas en simulation" in window.feedback_label.cget("text")


def test_box_follows_the_timer_after_an_expired_one(make, clock) -> None:
    first = make()
    first.controller.start("1h", Shutdown(), dry_run=False)
    first.controller.change_action(Shutdown(), dry_run=True)
    first.controller.change_action(Shutdown(), dry_run=False)
    first.controller.settings = replace(
        first.controller.settings, last=replace(first.controller.settings.last, dry_run=True)
    )
    first.controller.update_settings(first.controller.settings)
    clock.advance(7200)
    window = make()
    assert window.dry_run.get() is True  # dernier formulaire
    window.prompts.execute = True
    window.restore()
    assert window.controller.snapshot().dry_run is False
    assert window.dry_run.get() is False


def test_relaunch_honours_the_ticked_box(make, clock, runner) -> None:
    window = make()
    window.controller.start("00:00:05", Shutdown())
    window.cancel()
    window.dry_run.set(True)
    window.relaunch()
    assert window.controller.snapshot().dry_run
    run_for(window, clock, 40)
    assert power_calls(runner) == []


def test_relaunch_uses_the_mode_last_applied(make) -> None:
    window = make()
    window.controller.start("1h", Shutdown())
    window.refresh()
    window.dry_run_box.invoke()  # passe en simulation en cours de route
    window.cancel()
    window.controller.relaunch_last()
    assert window.controller.snapshot().dry_run


@pytest.mark.parametrize("grace", [0, 30])
def test_cancel_and_quit_after_firing_does_not_close_silently(make, clock, grace) -> None:
    window = make()
    window.controller.update_settings(replace(window.controller.settings, grace_seconds=grace))
    window.controller.start("00:00:02", Shutdown(), dry_run=True)

    def answer_too_late(master) -> str:
        run_for(window, clock, 2 + grace)
        return "cancel"

    window.prompts.ask_close = answer_too_late
    window.close()
    assert not window.closed
    assert "Trop tard" in window.feedback_label.cget("text")


def test_failed_cancellation_keeps_the_window_open(make, monkeypatch) -> None:
    window = make()
    window.controller.start("1h", Shutdown(), dry_run=True)

    def locked() -> None:
        raise OSError("verrouillé")

    monkeypatch.setattr(window.controller._state_store, "clear", locked)
    window.prompts.close_choice = "cancel"
    window.close()
    assert not window.closed
    assert "pas pu être effacé" in window.feedback_label.cget("text")
    assert window.controller.snapshot().state is TimerState.CANCELLED


@pytest.mark.parametrize("quit_anyway", [False, True])
def test_closing_while_an_action_runs_asks_first(make, clock, tmp_path, quit_anyway) -> None:
    script = tmp_path / "a.bat"
    script.write_text("", encoding="utf-8")
    window = make()
    jobs = []
    window.controller._spawn = jobs.append
    window.controller.start("00:00:02", RunScript(str(script)), dry_run=True)
    run_for(window, clock, 35)
    assert window.controller.snapshot().executing
    window.prompts.quit_while_running = quit_anyway
    window.close()
    assert window.closed is quit_anyway
    assert window.prompts.questions == ["running"]
    for job in jobs:
        job()
    window.controller.wait_for_actions()


def test_open_drop_down_list_does_not_break_the_grace_dialog(make, clock, root) -> None:
    window = make()
    root.deiconify()
    root.update()
    window.controller.start("00:00:02", Shutdown(), dry_run=True)
    root.tk.call("ttk::combobox::Post", str(window.action_box))
    root.update()
    run_for(window, clock, 3)
    dialog = window.grace_dialog
    assert dialog is not None
    assert len([w for w in root.winfo_children() if isinstance(w, dialogs.GraceDialog)]) == 1
    assert isinstance(window.action_box, ttk.Combobox)
    assert dialog.countdown.cget("text") != ""


def test_script_timeout_field(make, tmp_path) -> None:
    script = tmp_path / "a.bat"
    script.write_text("", encoding="utf-8")
    window = make()
    from minuteur.ui.gui.presenter import ActionForm

    window.load_form(ActionForm("run_script", str(script), script_timeout="90"))
    window.spec.set("1h")
    window.start()
    assert window.controller.snapshot().action.timeout == 5400
    window.cancel()
    window.script_timeout.set("0")
    window.start()
    assert window.controller.snapshot().action.timeout is None
    window.cancel()
    window.script_timeout.set("longtemps")
    window.start()
    assert "Délai maximal" in window.feedback_label.cget("text")


def test_quit_question_defaults_to_no(root, monkeypatch) -> None:
    monkeypatch.setattr(dialogs.messagebox, "askyesno", lambda *a, **k: k["default"] == "no")
    assert dialogs.Prompts().ask_quit_while_running(root)
