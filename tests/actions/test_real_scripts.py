"""Scripts réels et inoffensifs, créés dans un dossier temporaire et lancés pour de bon."""

from __future__ import annotations

from pathlib import Path

import pytest

from minuteur.actions import ActionResult, RunScript
from minuteur.system.base import get_backend
from minuteur.system.runner import SubprocessRunner

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    path = tmp_path / "mes scripts (essai)"
    path.mkdir()
    return path


def run(action: RunScript) -> ActionResult:
    return action.execute(get_backend(), SubprocessRunner())


@pytest.mark.windows
@pytest.mark.parametrize("extension", ["bat", "cmd"])
def test_batch_script_with_spaces(folder: Path, extension: str) -> None:
    script = folder / f"essai complet.{extension}"
    script.write_bytes(b"@echo off\r\necho recu %~1 puis %~2\r\ncd\r\nexit /b 7\r\n")
    result = run(RunScript(str(script), ("un deux", "trois")))
    assert result.returncode == 7
    assert not result.success
    assert "recu un deux puis trois" in result.output
    assert str(folder) in result.output


@pytest.mark.windows
def test_example_batch_script() -> None:
    result = run(RunScript(str(ROOT / "examples" / "exemple.bat"), ("bonjour",)))
    assert result.success, result.output
    assert "bonjour" in result.output


@pytest.mark.linux
@pytest.mark.parametrize("executable", [True, False])
def test_shell_script(folder: Path, executable: bool) -> None:
    script = folder / "essai complet.sh"
    script.write_bytes(b'#!/bin/sh\necho "recu $1 puis $2"\npwd\nexit 7\n')
    if executable:
        script.chmod(0o755)
    result = run(RunScript(str(script), ("un deux", "a & b")))
    assert result.returncode == 7
    assert "recu un deux puis a & b" in result.output
    assert str(folder) in result.output


@pytest.mark.linux
def test_example_shell_script() -> None:
    result = run(RunScript(str(ROOT / "examples" / "exemple.sh"), ("bonjour",)))
    assert result.success, result.output
    assert "bonjour" in result.output
