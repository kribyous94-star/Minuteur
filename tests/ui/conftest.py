"""Fixtures des tests ouvrant de vraies fenêtres (masquées), avec un contrôleur factice."""

from __future__ import annotations

import contextlib
from collections.abc import Callable, Iterator
from datetime import UTC
from pathlib import Path

import pytest

from fakes import FakeClock, FakeRunner
from minuteur.app.controller import TimerController
from minuteur.system.windows import WindowsBackend


class FakePrompts:
    def __init__(self) -> None:
        self.close_choice: str | None = None
        self.execute = False
        self.script = ""
        self.preset = ""
        self.quit_while_running = False
        self.questions: list[str] = []

    def ask_close(self, master) -> str | None:
        self.questions.append("close")
        return self.close_choice

    def ask_execute_pending(self, master, message: str) -> bool:
        self.questions.append(message)
        return self.execute

    def ask_quit_while_running(self, master) -> bool:
        self.questions.append("running")
        return self.quit_while_running

    def ask_preset_name(self, master, initial: str) -> str:
        return self.preset

    def choose_script(self, master, extensions) -> str:
        return self.script


@pytest.fixture
def root(monkeypatch: pytest.MonkeyPatch) -> Iterator:
    tk = pytest.importorskip("tkinter")
    from minuteur.ui.gui import dialogs

    monkeypatch.setattr(dialogs, "bring_to_front", lambda window: window.withdraw())
    root = tk.Tk()
    root.withdraw()
    yield root
    with contextlib.suppress(tk.TclError):  # déjà fermée par le test
        root.destroy()


@pytest.fixture
def runner() -> FakeRunner:
    return FakeRunner()


@pytest.fixture
def make(tmp_path: Path, root, clock: FakeClock, runner: FakeRunner) -> Callable:
    """Chaque appel construit une fenêtre sur les mêmes fichiers, comme un nouveau lancement."""

    def build(**kwargs):
        from minuteur.ui.gui.main_window import MainWindow

        backend = WindowsBackend(env={}, hibernate_enabled=lambda: False)
        controller = TimerController(
            tmp_path, backend, runner, clock, spawn=lambda job: job(), tz=UTC, **kwargs
        )
        return MainWindow(root, controller, FakePrompts(), now=clock.now)

    return build
