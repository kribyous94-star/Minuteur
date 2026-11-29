"""Horloge injectable : le cœur ne lit jamais l'heure système directement."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Protocol


class Clock(Protocol):
    """Source d'heure « aware » en UTC."""

    def now(self) -> datetime: ...


class SystemClock:
    """Horloge réelle du système."""

    def now(self) -> datetime:
        return datetime.now(UTC)
