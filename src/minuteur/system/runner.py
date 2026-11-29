"""Exécution des commandes : seul module qui appelle ``subprocess``, toujours sans shell."""

from __future__ import annotations

import contextlib
import logging
import os
import signal
import subprocess
import sys
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass
from typing import IO, Protocol

OUTPUT_LIMIT = 64 * 1024  # octets conservés (la fin) pour chaque flux


@dataclass(frozen=True)
class CommandResult:
    returncode: int | None = 0
    stdout: str = ""
    stderr: str = ""
    timed_out: bool = False
    error: str = ""
    dry_run: bool = False

    @property
    def success(self) -> bool:
        return self.returncode == 0 and not self.timed_out and not self.error


class CommandRunner(Protocol):
    def run(
        self, args: Sequence[str], *, cwd: str | None = None, timeout: float | None = None
    ) -> CommandResult: ...


class DryRunRunner:
    """Mode simulation : journalise la commande et renvoie un succès sans rien lancer."""

    def __init__(self, logger: logging.Logger | None = None) -> None:
        self._logger = logger or logging.getLogger("minuteur")

    def run(
        self, args: Sequence[str], *, cwd: str | None = None, timeout: float | None = None
    ) -> CommandResult:
        self._logger.info("simulation : commande non exécutée %s (dossier %s)", list(args), cwd)
        return CommandResult(dry_run=True)


def _decode(data: bytes) -> str:
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        try:
            return data.decode("oem", errors="replace")  # page de codes de la console Windows
        except LookupError:
            return data.decode("utf-8", errors="replace")


def _tail(stream: IO[bytes]) -> str:
    size = stream.seek(0, os.SEEK_END)
    stream.seek(max(0, size - OUTPUT_LIMIT))
    return _decode(stream.read()).replace("\r\n", "\n")


def _kill_tree(process: subprocess.Popen[bytes]) -> None:
    """Termine le processus et ses descendants."""
    if sys.platform == "win32":
        root = os.environ.get("SYSTEMROOT", r"C:\Windows")
        taskkill = os.path.join(root, "System32", "taskkill.exe")
        with contextlib.suppress(OSError, subprocess.SubprocessError):
            subprocess.run(
                [taskkill, "/T", "/F", "/PID", str(process.pid)],
                capture_output=True,
                timeout=10,
                creationflags=subprocess.CREATE_NO_WINDOW,
                check=False,
            )
    else:
        with contextlib.suppress(OSError):
            os.killpg(process.pid, signal.SIGKILL)
    process.kill()
    process.wait()


def child_environment() -> dict[str, str] | None:
    """Environnement des processus lancés ; ``None`` = hérité tel quel.

    Sous Linux, un exécutable PyInstaller modifie ``LD_LIBRARY_PATH`` : sans le rétablir, les
    scripts et commandes système chargeraient les bibliothèques embarquées.
    """
    if not (sys.platform.startswith("linux") and getattr(sys, "frozen", False)):
        return None
    env = dict(os.environ)
    original = env.pop("LD_LIBRARY_PATH_ORIG", None)
    if original is None:
        env.pop("LD_LIBRARY_PATH", None)
    else:
        env["LD_LIBRARY_PATH"] = original
    return env


class SubprocessRunner:
    """Exécution réelle, avec délai maximal et capture de la sortie.

    La sortie passe par des fichiers temporaires plutôt que par des tubes : un processus lancé en
    arrière-plan par un script ne peut ainsi pas bloquer le minuteur.
    """

    def run(
        self, args: Sequence[str], *, cwd: str | None = None, timeout: float | None = None
    ) -> CommandResult:
        with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
            try:
                process = subprocess.Popen(
                    list(args),
                    cwd=cwd,
                    env=child_environment(),
                    stdin=subprocess.DEVNULL,
                    stdout=out,
                    stderr=err,
                    shell=False,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                    start_new_session=sys.platform != "win32",
                )
            except (OSError, ValueError) as error:
                return CommandResult(returncode=None, error=str(error))

            timed_out = False
            try:
                process.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                timed_out = True
                _kill_tree(process)
            except BaseException:
                _kill_tree(process)
                raise
            return CommandResult(
                returncode=process.returncode,
                stdout=_tail(out),
                stderr=_tail(err),
                timed_out=timed_out,
            )
