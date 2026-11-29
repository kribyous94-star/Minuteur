"""Construction des exécutables et comportements propres à la version empaquetée."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

from minuteur.__main__ import main
from minuteur.system import runner

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def build():
    spec = importlib.util.spec_from_file_location("build_tool", ROOT / "tools" / "build.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(
    ("platform", "cli_only", "names"),
    [
        ("win32", False, ["minuteur", "minuteur-cli"]),
        ("win32", True, ["minuteur-cli"]),
        ("linux", False, ["minuteur"]),
        ("linux", True, ["minuteur"]),
    ],
)
def test_targets(build, platform: str, cli_only: bool, names: list[str]) -> None:
    assert [name for name, _ in build.targets(platform, cli_only)] == names


def test_arguments(build) -> None:
    args = build.arguments("minuteur", ["--windowed"], "win32")
    assert Path(args[0]).is_file()
    assert "--onefile" in args and args[-1] == "--windowed"
    assert str(ROOT / "dist" / "windows") in args


def test_build_refuses_without_tkinter(build, monkeypatch, capsys) -> None:
    monkeypatch.setattr(build.importlib.util, "find_spec", lambda name: None)
    assert build.main([]) == 1
    assert "python3-tk" in capsys.readouterr().err


def test_build_runs_pyinstaller_for_each_target(build, monkeypatch) -> None:
    import types

    calls = []
    fake = types.ModuleType("PyInstaller.__main__")
    fake.run = calls.append
    monkeypatch.setitem(sys.modules, "PyInstaller", types.ModuleType("PyInstaller"))
    monkeypatch.setitem(sys.modules, "PyInstaller.__main__", fake)
    assert build.main(["--cli-only"]) == 0
    assert len(calls) == 1


def test_build_without_pyinstaller(build, monkeypatch, capsys) -> None:
    monkeypatch.setitem(sys.modules, "PyInstaller.__main__", None)
    assert build.main(["--cli-only"]) == 1
    assert "PyInstaller" in capsys.readouterr().err


def test_windowed_executable_refuses_invisible_command_line_timers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Sans console, un minuteur en ligne de commande serait impossible à voir et à annuler."""

    def forbidden(*args, **kwargs):
        raise AssertionError("ne doit pas démarrer")

    monkeypatch.setattr("minuteur.__main__.run_cli", forbidden)
    monkeypatch.setattr(sys, "stdout", None)
    monkeypatch.setattr(sys, "stderr", None)
    assert main(["start", "1h", "--action", "shutdown"]) == 2


def test_windowed_executable_survives_usage_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "stdout", None)
    monkeypatch.setattr(sys, "stderr", None)
    with pytest.raises(SystemExit) as exc:
        main(["--inconnu"])
    assert exc.value.code == 2


@pytest.mark.parametrize(
    ("frozen", "original", "expected"),
    [(True, "/usr/lib/moi", "/usr/lib/moi"), (True, None, None), (False, "/x", "/bundle")],
)
def test_children_get_the_original_library_path(
    monkeypatch: pytest.MonkeyPatch, frozen: bool, original: str | None, expected: str | None
) -> None:
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(sys, "frozen", frozen, raising=False)
    monkeypatch.setenv("LD_LIBRARY_PATH", "/bundle")
    if original is None:
        monkeypatch.delenv("LD_LIBRARY_PATH_ORIG", raising=False)
    else:
        monkeypatch.setenv("LD_LIBRARY_PATH_ORIG", original)
    env = runner.child_environment()
    if not frozen:
        assert env is None  # environnement hérité tel quel
    else:
        assert env is not None and env.get("LD_LIBRARY_PATH") == expected
