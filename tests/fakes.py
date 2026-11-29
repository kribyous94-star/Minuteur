"""Doublures de test partagées."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta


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
