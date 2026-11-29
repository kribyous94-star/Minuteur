"""Fixtures et garde-fous communs à toute la suite."""

from __future__ import annotations

import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

from fakes import FakeClock

# Fragments qui désignent une commande d'alimentation ou de session : aucun test ne doit en lancer.
_FORBIDDEN = (
    "shutdown",
    "systemctl",
    "loginctl",
    "rundll32",
    "setsuspendstate",
    "lockworkstation",
    "poweroff",
    "reboot",
    "-encodedcommand",
)


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture(autouse=True)
def _isolated_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Aucun test n'écrit dans le vrai dossier de données de l'utilisateur."""
    monkeypatch.setenv("MINUTEUR_HOME", str(tmp_path / "home"))


@pytest.fixture(autouse=True)
def _forbid_power_commands(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Dernier filet de sécurité : tout processus d'alimentation est refusé avant d'être créé."""
    original = subprocess.Popen.__init__
    blocked: list[str] = []

    def guarded(self: subprocess.Popen, args, *rest, **kwargs) -> None:
        line = args if isinstance(args, str) else " ".join(str(part) for part in args)
        if any(word in line.lower() for word in _FORBIDDEN):
            blocked.append(line)
            raise AssertionError(f"commande interdite pendant les tests : {line}")
        original(self, args, *rest, **kwargs)

    monkeypatch.setattr(subprocess.Popen, "__init__", guarded)
    yield
    assert not blocked, f"un test a tenté de lancer : {blocked}"


def _display_problem() -> str | None:
    try:
        import tkinter

        tkinter.Tk().destroy()
    except Exception as error:  # Tkinter absent ou aucun affichage
        return f"pas d'interface graphique : {error}"
    return None


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    on_windows = sys.platform == "win32"
    gui_items = [item for item in items if item.get_closest_marker("gui")]
    problem = _display_problem() if gui_items else None
    if problem:
        for item in gui_items:
            item.add_marker(pytest.mark.skip(reason=problem))
    for item in items:
        if item.get_closest_marker("windows") and not on_windows:
            item.add_marker(pytest.mark.skip(reason="Windows uniquement"))
        if item.get_closest_marker("linux") and not sys.platform.startswith("linux"):
            item.add_marker(pytest.mark.skip(reason="Linux uniquement"))
