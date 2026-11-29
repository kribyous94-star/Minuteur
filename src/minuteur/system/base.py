"""Contrat des backends système et choix du backend.

Un backend ne lance jamais rien : il renvoie des listes d'arguments que seul un
:class:`~minuteur.system.runner.CommandRunner` exécute. Il est donc testable sur n'importe quel OS.
"""

from __future__ import annotations

import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Protocol

POWER_ACTIONS = ("shutdown", "reboot", "sleep", "hibernate", "lock", "logout")


class UnsupportedAction(ValueError):
    """Action d'alimentation inconnue ou impossible à construire sur ce système."""


class SystemBackend(Protocol):
    name: str
    script_extensions: tuple[str, ...]

    def power_command(self, action_id: str) -> list[str]: ...

    def is_available(self, action_id: str) -> bool: ...

    def script_command(self, path: str, args: Sequence[str]) -> list[str]: ...

    def unsafe_script_value(self, path: str, args: Sequence[str]) -> str | None:
        """Première valeur que l'interpréteur de scripts détournerait, ou ``None``."""
        ...

    def data_dir(self) -> Path: ...

    def notification_command(self, title: str, message: str) -> list[str] | None: ...

    def sound_command(self) -> list[str] | None: ...


def get_backend(platform: str | None = None) -> SystemBackend:
    """Backend du système courant (ou de ``platform``, au format ``sys.platform``)."""
    platform = platform or sys.platform
    if platform == "win32":
        from minuteur.system.windows import WindowsBackend

        return WindowsBackend()
    if platform.startswith("linux"):
        from minuteur.system.linux import LinuxBackend

        return LinuxBackend()
    raise RuntimeError(f"système non pris en charge : {platform}")
