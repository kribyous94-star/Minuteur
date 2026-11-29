"""Gestes répétés dans les tests de l'interface graphique."""

from __future__ import annotations


def run_for(window, clock, seconds: int) -> None:
    for _ in range(seconds):
        clock.advance(1)
        window.tick()


def select(window, action_id: str) -> None:
    from minuteur.ui.gui.presenter import ActionForm

    window.load_form(ActionForm(action_id))


def power_calls(runner) -> list:
    return [call for call in runner.calls if any("shutdown.exe" in part for part in call.args)]


def disabled(button) -> bool:
    return button.instate(["disabled"])
