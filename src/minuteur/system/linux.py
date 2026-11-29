"""Commandes Linux (systemd)."""

from __future__ import annotations

import os
import shutil
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

from minuteur.system.base import UnsupportedAction

_SOUND_FILE = "/usr/share/sounds/freedesktop/stereo/complete.oga"


def _read_text(path: str) -> str:
    try:
        return Path(path).read_text(encoding="ascii", errors="replace")
    except OSError:
        return ""


def _is_executable(path: str) -> bool:
    return os.access(path, os.X_OK)


class LinuxBackend:
    name = "linux"
    script_extensions = (".sh",)

    def __init__(
        self,
        env: Mapping[str, str] | None = None,
        which: Callable[[str], str | None] = shutil.which,
        read_text: Callable[[str], str] = _read_text,
        is_executable: Callable[[str], bool] = _is_executable,
    ) -> None:
        self._env = os.environ if env is None else env
        self._which = which
        self._read_text = read_text
        self._is_executable = is_executable

    def power_command(self, action_id: str) -> list[str]:
        if action_id == "logout":
            session = self._env.get("XDG_SESSION_ID")
            if not session:
                raise UnsupportedAction("logout : XDG_SESSION_ID absent")
            return ["loginctl", "terminate-session", session]
        commands = {
            "shutdown": ["systemctl", "poweroff"],
            "reboot": ["systemctl", "reboot"],
            "sleep": ["systemctl", "suspend"],
            "hibernate": ["systemctl", "hibernate"],
            "lock": ["loginctl", "lock-session"],
        }
        try:
            return commands[action_id]
        except KeyError:
            raise UnsupportedAction(action_id) from None

    def is_available(self, action_id: str) -> bool:
        if action_id in ("shutdown", "reboot"):
            return self._which("systemctl") is not None
        if action_id in ("sleep", "hibernate"):
            if self._which("systemctl") is None:
                return False
            states = self._read_text("/sys/power/state").split()
            if action_id == "sleep":
                return "mem" in states or "freeze" in states
            return "disk" in states and "[disabled]" not in self._read_text("/sys/power/disk")
        if action_id == "lock":
            return self._which("loginctl") is not None
        if action_id == "logout":
            return self._which("loginctl") is not None and bool(self._env.get("XDG_SESSION_ID"))
        return False

    def script_command(self, path: str, args: Sequence[str]) -> list[str]:
        if self._is_executable(path):
            return [path, *args]
        return ["sh", path, *args]

    def unsafe_script_value(self, path: str, args: Sequence[str]) -> str | None:
        return next((value for value in (path, *args) if "\0" in value), None)

    def data_dir(self) -> Path:
        configured = self._env.get("XDG_CONFIG_HOME", "")
        # La spécification XDG demande d'ignorer un chemin relatif.
        base = Path(configured) if configured.startswith("/") else Path.home() / ".config"
        return base / "minuteur"

    def notification_command(self, title: str, message: str) -> list[str] | None:
        if self._which("notify-send") is None:
            return None
        return ["notify-send", "--app-name=Minuteur", "--", title, message]

    def sound_command(self) -> list[str] | None:
        if self._which("canberra-gtk-play") is not None:
            return ["canberra-gtk-play", "-i", "complete"]
        if self._which("paplay") is not None:
            return ["paplay", _SOUND_FILE]
        return None
