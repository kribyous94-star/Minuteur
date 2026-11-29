"""Contrat des actions, résultat d'exécution et registre de reconstruction depuis le JSON."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, ClassVar, Protocol, TypeVar

from minuteur.system.base import SystemBackend
from minuteur.system.runner import CommandResult, CommandRunner


@dataclass(frozen=True)
class Problem:
    """Erreur identifiée par un code ; l'interface choisit le texte affiché."""

    code: str
    detail: str = ""


@dataclass(frozen=True)
class ActionResult:
    success: bool
    returncode: int | None = None
    output: str = ""
    timed_out: bool = False
    dry_run: bool = False
    problems: tuple[Problem, ...] = ()

    @classmethod
    def invalid(cls, problems: list[Problem]) -> ActionResult:
        return cls(success=False, problems=tuple(problems))

    @classmethod
    def from_command(cls, result: CommandResult) -> ActionResult:
        output = "\n".join(
            part.strip() for part in (result.stdout, result.stderr, result.error) if part.strip()
        )
        return cls(
            success=result.success,
            returncode=result.returncode,
            output=output,
            timed_out=result.timed_out,
            dry_run=result.dry_run,
        )


class Action(Protocol):
    id: ClassVar[str]
    destructive: ClassVar[bool]  # True : précédée du délai de grâce

    def validate(self, backend: SystemBackend) -> list[Problem]: ...

    def execute(self, backend: SystemBackend, runner: CommandRunner) -> ActionResult: ...

    def to_dict(self) -> dict[str, Any]: ...

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> Action: ...


class ActionError(ValueError):
    """Description d'action illisible (identifiant inconnu ou champ de type incorrect)."""


_REGISTRY: dict[str, type[Action]] = {}
_A = TypeVar("_A", bound=type)


def register(cls: _A) -> _A:
    _REGISTRY[cls.id] = cls
    return cls


def action_ids() -> tuple[str, ...]:
    return tuple(_REGISTRY)


def action_class(action_id: str) -> type[Action]:
    try:
        return _REGISTRY[action_id]
    except KeyError:
        raise ActionError(f"action inconnue : {action_id!r}") from None


def action_from_dict(data: object) -> Action:
    if not isinstance(data, Mapping) or not isinstance(data.get("id"), str):
        raise ActionError(f"description d'action invalide : {data!r}")
    return action_class(data["id"]).from_dict(data)
