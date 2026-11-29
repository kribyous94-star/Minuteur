"""Emplacement des fichiers de données."""

from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path

from minuteur.system.base import SystemBackend, get_backend

HOME_VARIABLE = "MINUTEUR_HOME"


def data_dir(backend: SystemBackend | None = None, env: Mapping[str, str] | None = None) -> Path:
    """``MINUTEUR_HOME`` s'il est défini, sinon le dossier standard de l'OS."""
    env = os.environ if env is None else env
    override = env.get(HOME_VARIABLE)
    if override:
        return Path(override)
    return (backend or get_backend()).data_dir()
