"""Doublures de test partagées."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from minuteur.system.runner import CommandResult


class FakeClock:
    """Horloge avancée à la main."""

    def __init__(self, start: datetime | None = None) -> None:
        self.current = start or datetime(2026, 1, 15, 12, 0, tzinfo=UTC)

    def now(self) -> datetime:
        return self.current

    def advance(self, delta: timedelta | float) -> None:
        if not isinstance(delta, timedelta):
            delta = timedelta(seconds=delta)
        self.current += delta


@dataclass(frozen=True)
class Call:
    args: list[str]
    cwd: str | None
    timeout: float | None


class FakeRunner:
    """Enregistre les commandes sans jamais les lancer."""

    def __init__(self, result: CommandResult | None = None) -> None:
        self.result = result or CommandResult()
        self.calls: list[Call] = []

    def run(
        self, args: Sequence[str], *, cwd: str | None = None, timeout: float | None = None
    ) -> CommandResult:
        self.calls.append(Call(list(args), cwd, timeout))
        return self.result
