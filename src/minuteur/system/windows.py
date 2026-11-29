"""Commandes Windows. Les exécutables sont désignés par leur chemin complet dans ``System32``."""

from __future__ import annotations

import base64
import ntpath
import os
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

from minuteur.system.base import UnsupportedAction

# Interprétés par cmd.exe même quand ils viennent d'une liste : refusés pour un script .bat/.cmd.
_CMD_METACHARACTERS = frozenset('&|<>^%!"\r\n')
_CMD_DELIMITERS = frozenset(",;=")

# Application.SetSuspendState('Suspend') met réellement en veille, contrairement à
# « rundll32 powrprof.dll,SetSuspendState » qui hiberne quand la veille prolongée est activée.
_QUIET = "$ProgressPreference = 'SilentlyContinue'; "
_SUSPEND_SCRIPT = (
    _QUIET + "Add-Type -AssemblyName System.Windows.Forms; "
    "[void][System.Windows.Forms.Application]::SetSuspendState('Suspend', $false, $false)"
)

_NOTIFICATION_SCRIPT = """\
$ProgressPreference = 'SilentlyContinue'
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
$title = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('{title}'))
$text = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('{message}'))
$icon = New-Object System.Windows.Forms.NotifyIcon
$icon.Icon = [System.Drawing.SystemIcons]::Information
$icon.Visible = $true
$icon.ShowBalloonTip(10000, $title, $text, 'Info')
Start-Sleep -Seconds 6
$icon.Dispose()
"""

_SOUND_SCRIPT = _QUIET + "[System.Media.SystemSounds]::Exclamation.Play(); Start-Sleep -Seconds 1"


def _registry_hibernate_enabled() -> bool:
    try:
        import winreg

        with winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Power"
        ) as key:
            for name in ("HibernateEnabled", "HibernateEnabledDefault"):
                try:
                    return bool(winreg.QueryValueEx(key, name)[0])
                except FileNotFoundError:
                    continue
    except (ImportError, OSError):
        return False
    return False


def _encode(text: str) -> str:
    return base64.b64encode(text.encode("utf-8")).decode("ascii")


class WindowsBackend:
    name = "windows"
    script_extensions = (".bat", ".cmd")

    def __init__(
        self,
        env: Mapping[str, str] | None = None,
        hibernate_enabled: Callable[[], bool] = _registry_hibernate_enabled,
    ) -> None:
        self._env = os.environ if env is None else env
        self._hibernate_enabled = hibernate_enabled

    def _system32(self, *parts: str) -> str:
        root = self._env.get("SystemRoot") or self._env.get("SYSTEMROOT") or r"C:\Windows"
        return ntpath.join(root, "System32", *parts)

    def _powershell(self, *arguments: str) -> list[str]:
        exe = self._system32("WindowsPowerShell", "v1.0", "powershell.exe")
        return [exe, "-NoProfile", "-NonInteractive", *arguments]

    def power_command(self, action_id: str) -> list[str]:
        shutdown = self._system32("shutdown.exe")
        rundll32 = self._system32("rundll32.exe")
        commands = {
            "shutdown": [shutdown, "/s", "/t", "0"],
            "reboot": [shutdown, "/r", "/t", "0"],
            "sleep": self._powershell("-Command", _SUSPEND_SCRIPT),
            "hibernate": [shutdown, "/h"],
            "lock": [rundll32, "user32.dll,LockWorkStation"],
            "logout": [shutdown, "/l"],
        }
        try:
            return commands[action_id]
        except KeyError:
            raise UnsupportedAction(action_id) from None

    def is_available(self, action_id: str) -> bool:
        if action_id == "hibernate":
            return self._hibernate_enabled()
        return action_id in ("shutdown", "reboot", "sleep", "lock", "logout")

    def script_command(self, path: str, args: Sequence[str]) -> list[str]:
        # « call » évite que cmd.exe ne retire les guillemets d'un chemin contenant des espaces.
        return [self._system32("cmd.exe"), "/d", "/c", "call", path, *args]

    def unsafe_script_value(self, path: str, args: Sequence[str]) -> str | None:
        for value in (path, *args):
            if _CMD_METACHARACTERS.intersection(value):
                return value
            # Sans espace, l'argument n'est pas mis entre guillemets et cmd.exe le découperait.
            if _CMD_DELIMITERS.intersection(value) and not {" ", "\t"}.intersection(value):
                return value
        return None

    def data_dir(self) -> Path:
        appdata = self._env.get("APPDATA")
        base = Path(appdata) if appdata else Path.home() / "AppData" / "Roaming"
        return base / "Minuteur"

    def notification_command(self, title: str, message: str) -> list[str] | None:
        # Les textes voyagent en base64 : aucune injection possible dans le script PowerShell.
        script = _NOTIFICATION_SCRIPT.format(
            title=_encode(title[:63]), message=_encode((message or title)[:255])
        )
        encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
        return self._powershell("-EncodedCommand", encoded)

    def sound_command(self) -> list[str] | None:
        return self._powershell("-Command", _SOUND_SCRIPT)
