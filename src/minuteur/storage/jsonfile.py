"""Lecture tolérante et écriture atomique des fichiers JSON versionnés."""

from __future__ import annotations

import contextlib
import json
import logging
import os
import tempfile
from pathlib import Path
from typing import Any

VERSION = 1
CORRUPT_SUFFIX = ".corrompu"

_logger = logging.getLogger("minuteur")


def quarantine(path: Path, reason: str) -> None:
    """Renomme un fichier illisible pour repartir des valeurs par défaut sans le perdre."""
    target = path.with_name(path.name + CORRUPT_SUFFIX)
    _logger.warning("fichier illisible %s (%s) : renommé en %s", path, reason, target.name)
    try:
        os.replace(path, target)
    except OSError as error:
        _logger.warning("renommage impossible : %s", error)


def read_json(path: Path) -> dict[str, Any] | None:
    """Contenu du fichier, ou ``None`` s'il est absent ou illisible (alors mis de côté)."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError, RecursionError) as error:
        quarantine(path, str(error))
        return None
    if not isinstance(data, dict) or data.get("version") != VERSION:
        quarantine(path, "format ou version inattendus")
        return None
    return data


def write_json(path: Path, data: dict[str, Any]) -> None:
    """Écrit dans un fichier temporaire puis remplace : jamais de fichier à moitié écrit."""
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=path.name, suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            json.dump({"version": VERSION, **data}, stream, ensure_ascii=False, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(temporary)
