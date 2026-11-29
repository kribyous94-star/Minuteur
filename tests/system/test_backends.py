"""Les deux backends sont testés sur les deux OS : ils ne produisent que des listes d'arguments."""

from __future__ import annotations

import base64
from pathlib import Path

import pytest

from minuteur.system.base import POWER_ACTIONS, UnsupportedAction, get_backend
from minuteur.system.linux import LinuxBackend, _read_text
from minuteur.system.windows import WindowsBackend

SYS32 = "C:\\Windows\\System32\\"


def windows(**kwargs) -> WindowsBackend:
    kwargs.setdefault("env", {"SystemRoot": r"C:\Windows", "APPDATA": "/data/appdata"})
    kwargs.setdefault("hibernate_enabled", lambda: True)
    return WindowsBackend(**kwargs)


def linux(
    env: dict[str, str] | None = None,
    present: tuple[str, ...] = ("systemctl", "loginctl"),
    files: dict[str, str] | None = None,
    executable: bool = False,
) -> LinuxBackend:
    files = {"/sys/power/state": "freeze mem disk\n"} if files is None else files
    return LinuxBackend(
        env={"XDG_SESSION_ID": "3"} if env is None else env,
        which=lambda name: f"/usr/bin/{name}" if name in present else None,
        read_text=lambda path: files.get(path, ""),
        is_executable=lambda path: executable,
    )


@pytest.mark.parametrize(
    ("action", "expected"),
    [
        ("shutdown", [SYS32 + "shutdown.exe", "/s", "/t", "0"]),
        ("reboot", [SYS32 + "shutdown.exe", "/r", "/t", "0"]),
        ("hibernate", [SYS32 + "shutdown.exe", "/h"]),
        ("lock", [SYS32 + "rundll32.exe", "user32.dll,LockWorkStation"]),
        ("logout", [SYS32 + "shutdown.exe", "/l"]),
    ],
)
def test_windows_power_commands(action: str, expected: list[str]) -> None:
    assert windows().power_command(action) == expected


def test_windows_sleep_does_not_hibernate() -> None:
    command = windows().power_command("sleep")
    assert command[0] == SYS32 + "WindowsPowerShell\\v1.0\\powershell.exe"
    assert command[1:4] == ["-NoProfile", "-NonInteractive", "-Command"]
    assert "SetSuspendState('Suspend', $false, $false)" in command[4]


@pytest.mark.parametrize(
    ("action", "expected"),
    [
        ("shutdown", ["systemctl", "poweroff"]),
        ("reboot", ["systemctl", "reboot"]),
        ("sleep", ["systemctl", "suspend"]),
        ("hibernate", ["systemctl", "hibernate"]),
        ("lock", ["loginctl", "lock-session"]),
        ("logout", ["loginctl", "terminate-session", "3"]),
    ],
)
def test_linux_power_commands(action: str, expected: list[str]) -> None:
    assert linux().power_command(action) == expected


@pytest.mark.parametrize("backend", [windows(), linux()], ids=["windows", "linux"])
def test_unknown_power_action(backend) -> None:
    with pytest.raises(UnsupportedAction):
        backend.power_command("explode")
    assert not backend.is_available("explode")


def test_linux_logout_needs_a_session() -> None:
    backend = linux(env={})
    assert not backend.is_available("logout")
    with pytest.raises(UnsupportedAction):
        backend.power_command("logout")


def test_windows_availability() -> None:
    assert all(windows().is_available(action) for action in POWER_ACTIONS)
    disabled = windows(hibernate_enabled=lambda: False)
    assert not disabled.is_available("hibernate")
    assert disabled.is_available("sleep")


def test_linux_availability() -> None:
    assert all(linux().is_available(action) for action in POWER_ACTIONS)
    assert not any(linux(present=()).is_available(action) for action in POWER_ACTIONS)
    assert not linux(files={}).is_available("sleep")
    assert not linux(files={"/sys/power/state": "mem"}).is_available("hibernate")
    disabled = {"/sys/power/state": "mem disk", "/sys/power/disk": "[disabled]"}
    assert not linux(files=disabled).is_available("hibernate")


def test_linux_read_text_ignores_missing_file(tmp_path: Path) -> None:
    assert _read_text(str(tmp_path / "absent")) == ""


def test_windows_script_command() -> None:
    command = windows().script_command(r"C:\Mes scripts\a.bat", ["un", "deux mots"])
    prefix = [SYS32 + "cmd.exe", "/d", "/c", "call"]
    assert command == [*prefix, r"C:\Mes scripts\a.bat", "un", "deux mots"]


def test_linux_script_command() -> None:
    assert linux(executable=True).script_command("/s/a.sh", ["x"]) == ["/s/a.sh", "x"]
    assert linux(executable=False).script_command("/s/a.sh", ["x"]) == ["sh", "/s/a.sh", "x"]


@pytest.mark.parametrize(
    "value",
    ["a&calc", "a|b", ">x", "<x", "%PATH%", 'a"b', "a^b", "!x!", "a\nb", "a,b", "a;b", "k=v"],
)
def test_windows_refuses_cmd_metacharacters(value: str) -> None:
    assert windows().unsafe_script_value(r"C:\a.bat", ["ok", value]) == value
    assert windows().unsafe_script_value(value, []) == value


def test_windows_accepts_ordinary_values() -> None:
    args = ["--dossier", r"C:\Program Files (x86)\x", "un, deux", "é à"]
    assert windows().unsafe_script_value(r"C:\Mes scripts\a.bat", args) is None


def test_linux_passes_metacharacters_untouched() -> None:
    assert linux().unsafe_script_value("/a.sh", ["a&b", "$HOME", "; rm"]) is None
    assert linux().unsafe_script_value("/a.sh", ["a\0b"]) == "a\0b"


def test_data_dirs() -> None:
    assert windows().data_dir() == Path("/data/appdata") / "Minuteur"
    assert windows(env={}).data_dir() == Path.home() / "AppData" / "Roaming" / "Minuteur"
    assert linux(env={"XDG_CONFIG_HOME": "/x/conf"}).data_dir() == Path("/x/conf/minuteur")
    assert linux(env={}).data_dir() == Path.home() / ".config" / "minuteur"
    assert linux(env={"XDG_CONFIG_HOME": "rel"}).data_dir() == Path.home() / ".config" / "minuteur"


def test_windows_notification_cannot_be_injected() -> None:
    hostile = "'; Remove-Item C:\\ -Recurse; '’"
    command = windows().notification_command("Titre", hostile)
    assert command is not None and command[-2] == "-EncodedCommand"
    script = base64.b64decode(command[-1]).decode("utf-16-le")
    assert "Remove-Item" not in script
    assert base64.b64encode(hostile.encode()).decode() in script
    assert windows().notification_command("Titre", "") is not None
    assert windows().sound_command() is not None


def test_linux_notification_and_sound() -> None:
    assert linux().notification_command("T", "m") is None
    assert linux().sound_command() is None
    backend = linux(present=("notify-send", "canberra-gtk-play"))
    assert backend.notification_command("T", "-m")[-3:] == ["--", "T", "-m"]
    assert backend.sound_command()[0] == "canberra-gtk-play"
    assert linux(present=("paplay",)).sound_command()[0] == "paplay"


def test_get_backend() -> None:
    assert get_backend("win32").name == "windows"
    assert get_backend("linux").name == "linux"
    assert get_backend().name in ("windows", "linux")
    with pytest.raises(RuntimeError):
        get_backend("darwin")
