"""Préréglages, relance, thème et retour au premier plan dans la fenêtre principale."""

from __future__ import annotations

import pytest

from gui_helpers import run_for, select
from minuteur.actions import Shutdown
from minuteur.app.instance import InstanceServer, instance_lock
from minuteur.app.logging_setup import close_logging
from minuteur.storage.settings import Preset, TimerRequest

tk = pytest.importorskip("tkinter")

from minuteur.ui.gui import dialogs, run_gui  # noqa: E402

pytestmark = pytest.mark.gui


def test_save_load_and_delete_a_preset(make) -> None:
    window = make()
    window.spec.set("20m")
    select(window, "notify")
    window.message.set("pause")
    window.prompts.preset = ""
    window.save_preset()
    assert window.controller.settings.presets == ()
    window.prompts.preset = "Pause café"
    window.save_preset_button.invoke()
    assert list(window.preset_box.cget("values")) == ["Pause café"]

    window.spec.set("1h")
    select(window, "shutdown")
    window.load_preset()
    assert (window.spec.get(), window.message.get()) == ("20m", "pause")
    assert not window.controller.snapshot().active  # choisir ne démarre pas

    window.delete_preset_button.invoke()
    assert window.preset_name.get() == ""
    assert window.controller.settings.presets == ()
    window.load_preset()  # sans préréglage choisi : sans effet


def test_invalid_preset_shows_an_error(make) -> None:
    window = make()
    window.spec.set("bof")
    window.prompts.preset = "x"
    window.save_preset()
    assert "bof" in window.feedback_label.cget("text")


def test_preset_with_unavailable_action(make) -> None:
    from dataclasses import replace

    window = make()
    preset = Preset("H", TimerRequest("1h", {"id": "hibernate"}))
    window.controller.update_settings(replace(window.controller.settings, presets=(preset,)))
    window.preset_name.set("H")
    window.load_preset()
    assert "indisponible" in window.feedback_label.cget("text")


def test_relaunch_button(make) -> None:
    window = make()
    assert window.relaunch_button.instate(["disabled"])
    window.controller.start("45m", Shutdown(), dry_run=True)
    window.cancel()
    window.spec.set("1m")
    window.relaunch_button.invoke()
    assert window.controller.snapshot().active
    assert window.spec.get() == "45m"


@pytest.mark.parametrize("sound", [True, False])
def test_bell_at_grace_follows_the_sound_setting(make, clock, monkeypatch, sound) -> None:
    from dataclasses import replace

    window = make()
    window.controller.update_settings(replace(window.controller.settings, sound=sound))
    bells = []
    monkeypatch.setattr(window.root, "bell", lambda: bells.append(True))
    window.controller.start("00:00:02", Shutdown(), dry_run=True)
    run_for(window, clock, 3)
    assert bool(bells) is sound


def test_theme_is_applied_and_reverted(make, root) -> None:
    from tkinter import ttk

    window = make()
    style = ttk.Style(root)
    native = style.theme_use()
    dialog = window.show_settings()
    dialog.theme.set("Sombre")
    dialog.save()
    assert style.theme_use() == "clam"
    assert root.cget("background") == "#1e1e1e"
    assert window.controller.settings.theme == "dark"

    dialog = window.show_settings()
    dialog.theme.set("Clair")
    dialog.save()
    assert style.theme_use() == native


def test_second_launch_brings_the_window_back(make, monkeypatch) -> None:
    window = make()
    requests = iter([True, False])
    window._show_requested = lambda: next(requests)
    shown = []
    monkeypatch.setattr(window, "show", lambda: shown.append(True))
    window.tick()
    window.tick()
    assert shown == [True]


def test_show_also_raises_the_grace_dialog(make, clock, monkeypatch) -> None:
    window = make()
    window.controller.start("00:00:02", Shutdown(), dry_run=True)
    run_for(window, clock, 2)
    shown = []
    monkeypatch.setattr(window.grace_dialog, "show", lambda: shown.append(True))
    monkeypatch.setattr("minuteur.ui.gui.main_window.bring_to_front", lambda w: None)
    window.show()
    assert shown == [True]


def test_ask_preset_name(root, monkeypatch) -> None:
    answers = iter(["  Nuit ", None])
    monkeypatch.setattr(dialogs.simpledialog, "askstring", lambda *a, **k: next(answers))
    assert dialogs.Prompts().ask_preset_name(root, "") == "Nuit"
    assert dialogs.Prompts().ask_preset_name(root, "") == ""


@pytest.mark.parametrize("forced", [False, True])
@pytest.mark.parametrize("reachable", [True, False])
def test_second_gui_does_not_open(monkeypatch, tmp_path, reachable, forced) -> None:
    from tkinter import messagebox

    directory = tmp_path / "home"
    lock = instance_lock(directory)
    assert lock.acquire()
    server = InstanceServer(directory) if reachable else None
    messages = []
    monkeypatch.setattr(messagebox, "showwarning", lambda *a: messages.append(a[1]))
    monkeypatch.setattr(tk.Tk, "mainloop", lambda self, n=0: pytest.fail("ne doit pas s'ouvrir"))
    try:
        assert run_gui(force_dry_run=forced) == (1 if forced else 0)
        assert len(messages) == (1 if forced or not reachable else 0)
        if forced:
            assert "--dry-run" in messages[0]
        if server:
            assert server.show_requested()
    finally:
        if server:
            server.close()
        lock.release()
        close_logging()


def test_simulation_checkbox_applies_to_the_running_timer(make, clock, runner) -> None:
    window = make()
    window.controller.start("00:00:05", Shutdown())
    window.refresh()
    window.dry_run_box.invoke()
    assert window.controller.snapshot().dry_run
    assert "SIMULATION" in window.simulation_label.cget("text")
    window.dry_run_box.invoke()
    assert not window.controller.snapshot().dry_run
    window.dry_run_box.invoke()
    run_for(window, clock, 5)
    assert window.dry_run_box.instate(["disabled"])  # figée pendant le délai de grâce
    run_for(window, clock, 30)
    assert not any("shutdown.exe" in part for call in runner.calls for part in call.args)


def test_simulation_checkbox_keeps_reality_when_the_change_fails(make, monkeypatch) -> None:
    window = make()
    window.dry_run_box.invoke()  # sans minuteur : simple choix pour le prochain
    assert window.dry_run.get()
    window.controller.start("1h", Shutdown(), dry_run=False)
    monkeypatch.setattr(window.controller.backend, "is_available", lambda action: False)
    window.toggle_dry_run()
    assert window.dry_run.get() is False
    assert window.feedback_label.cget("text")


def test_grace_dialog_takes_over_another_modal_window(make, clock, root) -> None:
    window = make()
    other = tk.Toplevel(root)
    root.deiconify()
    other.update()
    other.grab_set()
    window.controller.start("00:00:02", Shutdown(), dry_run=True)
    run_for(window, clock, 2)
    dialog = window.grace_dialog
    dialog.deiconify()  # la fixture masque les fenêtres : celle-ci doit être visible
    dialog.update()
    window.tick()
    assert dialog.grab_current() is dialog


def test_widgets_are_redrawn_only_when_something_changes(make, clock, monkeypatch) -> None:
    window = make()
    window.controller.start("1h", Shutdown(), dry_run=True)
    window.refresh()
    drawn = []
    monkeypatch.setattr(window, "_draw", lambda view, snapshot: drawn.append(view.time_text))
    for _ in range(4):
        window.tick()
    assert drawn == []
    run_for(window, clock, 2)
    assert drawn == ["00:59:59", "00:59:58"]
