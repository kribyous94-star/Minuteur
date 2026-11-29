"""Historique (``history.jsonl``) : une ligne par minuteur terminé."""

from __future__ import annotations

import json
import logging
import threading
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from minuteur.storage.state import parse_instant

FILE_NAME = "history.jsonl"
OUTPUT_LIMIT = 2000  # caractères de sortie conservés (la fin)
OUTCOMES = ("executed", "simulated", "failed", "cancelled", "abandoned")

_logger = logging.getLogger("minuteur")


@dataclass(frozen=True)
class HistoryEntry:
    started_at: datetime
    ended_at: datetime
    action: dict[str, Any]
    outcome: str
    dry_run: bool = False
    returncode: int | None = None
    output: str = ""
    deadline: datetime | None = None


class History:
    def __init__(self, directory: Path) -> None:
        self.path = directory / FILE_NAME
        self._lock = threading.Lock()  # l'exécution d'une action écrit depuis son propre fil

    def append(self, entry: HistoryEntry) -> None:
        line = json.dumps(
            {
                "version": 1,
                "started_at": entry.started_at.isoformat(),
                "ended_at": entry.ended_at.isoformat(),
                "deadline": None if entry.deadline is None else entry.deadline.isoformat(),
                "action": entry.action,
                "outcome": entry.outcome,
                "dry_run": entry.dry_run,
                "returncode": entry.returncode,
                "output": entry.output[-OUTPUT_LIMIT:],
            },
            ensure_ascii=False,
        )
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a+b") as stream:
                # Une écriture interrompue ne doit pas contaminer la ligne suivante.
                if stream.seek(0, 2) > 0:
                    stream.seek(-1, 2)
                    if stream.read(1) != b"\n":
                        stream.write(b"\n")
                stream.write(line.encode("utf-8", errors="replace") + b"\n")

    def read(self) -> list[HistoryEntry]:
        """Entrées de la plus ancienne à la plus récente ; les lignes illisibles sont ignorées."""
        try:
            lines = self.path.read_text(encoding="utf-8", errors="replace").splitlines()
        except FileNotFoundError:
            return []
        entries = []
        for line in lines:
            try:
                data = json.loads(line)
                if data["outcome"] not in OUTCOMES or not isinstance(data["action"], dict):
                    raise ValueError("entrée incohérente")
                entries.append(
                    HistoryEntry(
                        started_at=parse_instant(data["started_at"]),
                        ended_at=parse_instant(data["ended_at"]),
                        action=data["action"],
                        outcome=data["outcome"],
                        dry_run=bool(data["dry_run"]),
                        returncode=data["returncode"],
                        output=str(data["output"]),
                        deadline=parse_instant(data["deadline"]) if data.get("deadline") else None,
                    )
                )
            except (KeyError, TypeError, ValueError, RecursionError) as error:
                _logger.warning("ligne d'historique ignorée : %s", error)
        return entries
