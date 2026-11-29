"""Réglages persistants (``settings.json``)."""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from minuteur.storage.jsonfile import read_json, write_json

FILE_NAME = "settings.json"
THEMES = ("light", "dark")
MAX_GRACE_SECONDS = 600
MAX_WARNING_SECONDS = 24 * 3600

_logger = logging.getLogger("minuteur")


@dataclass(frozen=True)
class TimerRequest:
    """De quoi relancer un minuteur : saisie, action sérialisée et mode simulation."""

    spec: str
    action: dict[str, Any]
    dry_run: bool = False


@dataclass(frozen=True)
class Preset:
    name: str
    request: TimerRequest


@dataclass(frozen=True)
class Settings:
    grace_seconds: int = 30
    warning_seconds: tuple[int, ...] = (300, 60)
    sound: bool = True
    theme: str = "light"
    presets: tuple[Preset, ...] = ()
    last: TimerRequest | None = None


def _request_from(data: object) -> TimerRequest | None:
    if not isinstance(data, Mapping):
        return None
    spec, action, dry_run = data.get("spec"), data.get("action"), data.get("dry_run")
    if not (isinstance(spec, str) and isinstance(action, dict) and isinstance(dry_run, bool)):
        return None
    return TimerRequest(spec, action, dry_run)


def _presets_from(data: object) -> tuple[Preset, ...] | None:
    if not isinstance(data, list):
        return None
    presets = []
    for item in data:
        request = _request_from(item)
        if request is None or not isinstance(item.get("name"), str):
            _logger.warning("préréglage ignoré : %r", item)
            continue
        presets.append(Preset(item["name"], request))
    return tuple(presets)


def _is_int(value: object, minimum: int, maximum: int) -> bool:
    return type(value) is int and minimum <= value <= maximum


_FIELDS: dict[str, Callable[[Any], Any]] = {
    "grace_seconds": lambda v: v if _is_int(v, 0, MAX_GRACE_SECONDS) else None,
    "warning_seconds": lambda v: (
        tuple(v)
        if isinstance(v, list) and all(_is_int(i, 1, MAX_WARNING_SECONDS) for i in v)
        else None
    ),
    "sound": lambda v: v if isinstance(v, bool) else None,
    "theme": lambda v: v if v in THEMES else None,
    "presets": _presets_from,
    "last": _request_from,
}


def _preset_to_dict(preset: Preset) -> dict[str, Any]:
    return {"name": preset.name, **asdict(preset.request)}


class SettingsStore:
    def __init__(self, directory: Path) -> None:
        self.path = directory / FILE_NAME

    def load(self) -> Settings:
        """Réglages enregistrés ; tout champ invalide reprend sa valeur par défaut."""
        data = read_json(self.path)
        if data is None:
            return Settings()
        values = {}
        for name, parse in _FIELDS.items():
            if name not in data or (name == "last" and data[name] is None):
                continue
            value = parse(data[name])
            if value is None:
                _logger.warning("réglage %s invalide, valeur par défaut utilisée", name)
            else:
                values[name] = value
        return Settings(**values)

    def save(self, settings: Settings) -> None:
        write_json(
            self.path,
            {
                "grace_seconds": settings.grace_seconds,
                "warning_seconds": list(settings.warning_seconds),
                "sound": settings.sound,
                "theme": settings.theme,
                "presets": [_preset_to_dict(preset) for preset in settings.presets],
                "last": None if settings.last is None else asdict(settings.last),
            },
        )
