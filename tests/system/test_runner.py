"""Exécuteurs : seuls des processus inoffensifs sont lancés (l'interpréteur Python lui-même)."""

from __future__ import annotations

import logging
import subprocess
import sys
import time
from pathlib import Path

import pytest

from minuteur.system.runner import OUTPUT_LIMIT, DryRunRunner, SubprocessRunner


def python(code: str, *args: str) -> list[str]:
    return [sys.executable, "-c", code, *args]


def test_captures_output_and_return_code(tmp_path: Path) -> None:
    code = "import os,sys; print(os.getcwd()); print('é', file=sys.stderr); sys.exit(3)"
    result = SubprocessRunner().run(python(code), cwd=str(tmp_path), timeout=30)
    assert result.returncode == 3
    assert not result.success
    assert tmp_path.name in result.stdout
    assert result.stderr.strip()


def test_arguments_are_never_interpreted_by_a_shell() -> None:
    result = SubprocessRunner().run(python("import sys; print(sys.argv[1])", "a & echo b"))
    assert result.success
    assert result.stdout == "a & echo b\n"


def test_missing_executable_is_reported(tmp_path: Path) -> None:
    result = SubprocessRunner().run([str(tmp_path / "absent")])
    assert result.returncode is None
    assert result.error
    assert not result.success


def test_timeout_kills_the_whole_process_tree() -> None:
    code = (
        "import subprocess,sys,time;"
        "subprocess.Popen([sys.executable,'-c','import time; time.sleep(60)']);"
        "print('parti', flush=True); time.sleep(60)"
    )
    started = time.monotonic()
    result = SubprocessRunner().run(python(code), timeout=3)
    assert result.timed_out
    assert not result.success
    assert time.monotonic() - started < 30


def test_background_child_does_not_block() -> None:
    code = (
        "import subprocess,sys;"
        "subprocess.Popen([sys.executable,'-c','import time; time.sleep(8)']);"
        "print('fini')"
    )
    started = time.monotonic()
    result = SubprocessRunner().run(python(code), timeout=30)
    assert result.success
    assert time.monotonic() - started < 6


def test_only_the_end_of_a_large_output_is_kept() -> None:
    code = "import sys; sys.stdout.write('a'*200000 + 'FIN')"
    result = SubprocessRunner().run(python(code))
    assert result.stdout.endswith("FIN")
    assert len(result.stdout) == OUTPUT_LIMIT


def test_non_utf8_output_does_not_crash() -> None:
    code = "import sys; sys.stdout.buffer.write(bytes([0x82, 0xff]))"
    result = SubprocessRunner().run(python(code))
    assert result.success
    assert len(result.stdout) == 2


def test_interruption_kills_the_process(monkeypatch: pytest.MonkeyPatch) -> None:
    original = subprocess.Popen.wait
    processes: list[subprocess.Popen] = []

    def interrupted(self, timeout=None):
        processes.append(self)
        if len(processes) == 1:
            raise KeyboardInterrupt
        return original(self, timeout=timeout)

    monkeypatch.setattr(subprocess.Popen, "wait", interrupted)
    with pytest.raises(KeyboardInterrupt):
        SubprocessRunner().run(python("import time; time.sleep(60)"))
    assert processes[0].poll() is not None


def test_dry_run_never_starts_anything(
    caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(subprocess, "Popen", None)
    with caplog.at_level(logging.INFO, logger="minuteur"):
        result = DryRunRunner().run(["programme", "argument"], cwd="ici")
    assert result.success and result.dry_run
    assert "simulation" in caplog.text and "programme" in caplog.text
