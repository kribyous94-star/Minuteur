"""Exécution d'un script local (``.bat`` / ``.cmd`` sous Windows, ``.sh`` sous Linux)."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, ClassVar

from minuteur.actions.base import ActionError, ActionResult, Problem, register
from minuteur.system.base import SystemBackend
from minuteur.system.runner import CommandRunner

DEFAULT_TIMEOUT = 3600.0  # secondes
MAX_TIMEOUT = 999 * 3600.0


@register
@dataclass(frozen=True)
class RunScript:
    """``cwd`` vaut par défaut le dossier du script ; ``timeout=None`` supprime le délai maximal."""

    id: ClassVar[str] = "run_script"
    destructive: ClassVar[bool] = True

    path: str
    args: tuple[str, ...] = ()
    cwd: str | None = None
    timeout: float | None = DEFAULT_TIMEOUT

    def validate(self, backend: SystemBackend) -> list[Problem]:
        if not self.path.strip():
            return [Problem("script_missing")]
        path = os.path.abspath(self.path)
        problems = []
        extension = os.path.splitext(path)[1].lower()
        if extension not in backend.script_extensions:
            allowed = ", ".join(backend.script_extensions)
            problems.append(Problem("script_extension", allowed))
        if not os.path.isfile(path):
            problems.append(Problem("script_not_found", path))
        if self.cwd and not os.path.isdir(self.cwd):
            problems.append(Problem("cwd_not_found", self.cwd))
        unsafe = backend.unsafe_script_value(path, self.args)
        if unsafe is not None:
            problems.append(Problem("script_unsafe", unsafe))
        if self.timeout is not None and not 0 < self.timeout <= MAX_TIMEOUT:
            problems.append(Problem("timeout_invalid", str(self.timeout)))
        return problems

    def execute(self, backend: SystemBackend, runner: CommandRunner) -> ActionResult:
        problems = self.validate(backend)  # revalidé à l'échéance : le fichier a pu changer
        if problems:
            return ActionResult.invalid(problems)
        path = os.path.abspath(self.path)
        result = runner.run(
            backend.script_command(path, self.args),
            cwd=self.cwd or os.path.dirname(path),
            timeout=self.timeout,
        )
        return ActionResult.from_command(result)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "path": self.path,
            "args": list(self.args),
            "cwd": self.cwd,
            "timeout": self.timeout,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> RunScript:
        path = data.get("path")
        args = data.get("args", [])
        cwd = data.get("cwd")
        timeout = data.get("timeout", DEFAULT_TIMEOUT)
        if (
            not isinstance(path, str)
            or not isinstance(args, list)
            or not all(isinstance(arg, str) for arg in args)
            or not (cwd is None or isinstance(cwd, str))
            or not (timeout is None or type(timeout) in (int, float))
        ):
            raise ActionError(f"script mal décrit : {data!r}")
        return cls(path=path, args=tuple(args), cwd=cwd, timeout=timeout)
