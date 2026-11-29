"""Lancement de l'interface graphique, sans boucle d'événements."""

from __future__ import annotations

import pytest

from minuteur.app.logging_setup import close_logging
from minuteur.ui.gui import run_gui


def test_without_display_returns_an_error(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    tk = pytest.importorskip("tkinter")

    def refuse() -> None:
        raise tk.TclError("no display name")

    monkeypatch.setattr(tk, "Tk", refuse)
    assert run_gui() == 1
    assert "no display name" in capsys.readouterr().err


@pytest.mark.gui
def test_opens_the_main_window(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    import tkinter as tk

    titles = []

    def mainloop(root, n: int = 0) -> None:
        root.withdraw()
        titles.append(root.title())
        root.report_callback_exception(ValueError, ValueError("boum"), None)
        root.destroy()

    monkeypatch.setattr(tk.Tk, "mainloop", mainloop)
    try:
        assert run_gui(force_dry_run=True) == 0
    finally:
        close_logging()
    assert titles == ["Minuteur"]
    assert "boum" in (tmp_path / "home" / "minuteur.log").read_text(encoding="utf-8")
