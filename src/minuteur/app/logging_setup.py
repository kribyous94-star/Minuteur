"""Journal horodaté avec rotation (``minuteur.log``)."""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

FILE_NAME = "minuteur.log"
MAX_BYTES = 1_000_000
BACKUPS = 3


def close_logging() -> None:
    """Ferme les fichiers de journal ouverts par :func:`setup_logging`."""
    logger = logging.getLogger("minuteur")
    for handler in list(logger.handlers):
        if isinstance(handler, RotatingFileHandler):
            logger.removeHandler(handler)
            handler.close()


def setup_logging(directory: Path) -> logging.Logger:
    close_logging()
    directory.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(
        directory / FILE_NAME, maxBytes=MAX_BYTES, backupCount=BACKUPS, encoding="utf-8"
    )
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logger = logging.getLogger("minuteur")
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    return logger
