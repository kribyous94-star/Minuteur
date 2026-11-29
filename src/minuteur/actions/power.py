"""Actions d'alimentation et de session : la commande vient du backend, le runner l'exécute."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, ClassVar

from minuteur.actions.base import ActionResult, Problem, register
from minuteur.system.base import SystemBackend
from minuteur.system.runner import CommandRunner


@dataclass(frozen=True)
class PowerAction:
    id: ClassVar[str]
    destructive: ClassVar[bool] = True

    def validate(self, backend: SystemBackend) -> list[Problem]:
        if not backend.is_available(self.id):
            return [Problem("unavailable", self.id)]
        return []

    def execute(self, backend: SystemBackend, runner: CommandRunner) -> ActionResult:
        problems = self.validate(backend)
        if problems:
            return ActionResult.invalid(problems)
        # Pas de délai maximal : une mise en veille peut ne rendre la main qu'au réveil.
        return ActionResult.from_command(runner.run(backend.power_command(self.id)))

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id}

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> PowerAction:
        return cls()


@register
class Shutdown(PowerAction):
    id = "shutdown"


@register
class Reboot(PowerAction):
    id = "reboot"


@register
class Sleep(PowerAction):
    id = "sleep"


@register
class Hibernate(PowerAction):
    id = "hibernate"


@register
class Lock(PowerAction):
    id = "lock"


@register
class Logout(PowerAction):
    id = "logout"
