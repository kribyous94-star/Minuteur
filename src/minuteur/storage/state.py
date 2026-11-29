"""État du minuteur actif (``state.json``), pour la reprise après fermeture ou plantage."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from minuteur.storage.jsonfile import quarantine, read_json, write_json

FILE_NAME = "state.json"
SAVED_STATES = ("running", "paused", "grace")


@dataclass(frozen=True)
class SavedTimer:
    state: str
    deadline: datetime | None  # échéance UTC ; ``None`` en pause
    remaining_seconds: float  # utile en pause uniquement
    action: dict[str, Any]
    dry_run: bool
    started_at: datetime


def parse_instant(text: object) -> datetime:
    """Date ISO « aware », ramenée en UTC."""
    if not isinstance(text, str):
        raise ValueError(f"date attendue : {text!r}")
    value = datetime.fromisoformat(text)
    if value.tzinfo is None:
        raise ValueError(f"fuseau absent : {text!r}")
    return value.astimezone(UTC)


class StateStore:
    def __init__(self, directory: Path) -> None:
        self.path = directory / FILE_NAME

    def load(self) -> SavedTimer | None:
        data = read_json(self.path)
        if data is None:
            return None
        try:
            state = data["state"]
            remaining = float(data["remaining_seconds"])
            deadline = None if data["deadline"] is None else parse_instant(data["deadline"])
            if (
                state not in SAVED_STATES
                or not isinstance(data["action"], dict)
                or not math.isfinite(remaining)
                or not 0 <= remaining <= 999 * 3600
                or (state != "paused" and deadline is None)
            ):
                raise ValueError("contenu incohérent")
            # Dans le doute, on simule : seul un « false » explicite autorise l'exécution réelle.
            return SavedTimer(
                state=state,
                deadline=deadline,
                remaining_seconds=remaining,
                action=data["action"],
                dry_run=data.get("dry_run") is not False,
                started_at=parse_instant(data["started_at"]),
            )
        except (KeyError, TypeError, ValueError, OverflowError) as error:
            quarantine(self.path, str(error))
            return None

    def save(self, saved: SavedTimer) -> None:
        write_json(
            self.path,
            {
                "state": saved.state,
                "deadline": None if saved.deadline is None else saved.deadline.isoformat(),
                "remaining_seconds": saved.remaining_seconds,
                "action": saved.action,
                "dry_run": saved.dry_run,
                "started_at": saved.started_at.isoformat(),
            },
        )

    def clear(self) -> None:
        self.path.unlink(missing_ok=True)
