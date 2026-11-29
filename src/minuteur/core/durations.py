"""Analyse des saisies (« 1h30 », « 01:30:00 », « 23:30 ») et formatage des durées.

Règles d'interprétation :

- un nombre seul est une durée en **minutes** (``90``) ;
- ``hh:mm:ss`` (trois champs) est une durée, ``hh:mm`` (deux champs) une **heure cible** ;
- après ``h`` un nombre sans unité vaut des minutes, après ``m`` des secondes.

Les erreurs portent un code (:attr:`DurationError.code`) : l'interface choisit le texte affiché.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime, time, timedelta, tzinfo

MAX_DURATION = timedelta(hours=999)

_MINUTE_UNIT = r"(?:min|mn|m)"
_PATTERNS = (
    re.compile(rf"(?:(?P<h>\d+)h)?(?:(?P<m>\d+){_MINUTE_UNIT})?(?:(?P<s>\d+)s)?"),
    re.compile(r"(?P<h>\d+)h(?P<m>\d+)"),
    re.compile(rf"(?:(?P<h>\d+)h)?(?P<m>\d+){_MINUTE_UNIT}(?P<s>\d+)"),
    re.compile(r"(?P<m>\d+)"),
    re.compile(r"(?P<h>\d+):(?P<m>[0-5]\d):(?P<s>[0-5]\d)"),
)
_CLOCK_TIME = re.compile(r"(\d{1,2}):(\d{2})")


class DurationError(ValueError):
    """Saisie refusée. ``code`` vaut ``empty``, ``format``, ``zero``, ``too_long`` ou ``time``."""

    def __init__(self, code: str, text: str) -> None:
        super().__init__(f"{code}: {text!r}")
        self.code = code
        self.text = text


def _normalize(text: str) -> str:
    return "".join(text.split()).lower()


def parse_duration(text: str) -> timedelta:
    """Convertit une saisie de durée en ``timedelta`` strictement positif."""
    value = _normalize(text)
    if not value:
        raise DurationError("empty", text)
    for pattern in _PATTERNS:
        match = pattern.fullmatch(value)
        if match is None:
            continue
        parts = match.groupdict()
        try:
            seconds = (
                int(parts.get("h") or 0) * 3600
                + int(parts.get("m") or 0) * 60
                + int(parts.get("s") or 0)
            )
        except ValueError as error:  # nombre démesuré refusé par int()
            raise DurationError("too_long", text) from error
        if seconds == 0:
            raise DurationError("zero", text)
        if seconds > MAX_DURATION.total_seconds():
            raise DurationError("too_long", text)
        return timedelta(seconds=seconds)
    raise DurationError("format", text)


def parse_spec(text: str) -> timedelta | time:
    """Renvoie une durée (``timedelta``) ou une heure cible (``time``) selon la saisie."""
    match = _CLOCK_TIME.fullmatch(_normalize(text))
    if match is None:
        return parse_duration(text)
    hours, minutes = int(match[1]), int(match[2])
    if hours > 23 or minutes > 59:
        raise DurationError("time", text)
    return time(hours, minutes)


def next_occurrence(target: time, now: datetime, tz: tzinfo | None = None) -> datetime:
    """Prochaine occurrence (strictement future) de l'heure locale ``target``, en UTC.

    ``tz`` désigne le fuseau local ; ``None`` = celui du système, changements d'heure compris.
    """
    today = now.astimezone(tz).date()
    for offset in (0, 1, 2):
        naive = datetime.combine(today + timedelta(days=offset), target)
        aware = naive.astimezone() if tz is None else naive.replace(tzinfo=tz)
        candidate = aware.astimezone(UTC)
        if candidate > now:
            return candidate
    raise DurationError("time", target.isoformat())  # pragma: no cover - horloge incohérente


def format_duration(duration: timedelta) -> str:
    """Formate en ``hh:mm:ss``, arrondi au-dessus (``00:00:00`` = échéance atteinte)."""
    seconds = max(0, -((-duration) // timedelta(seconds=1)))
    hours, rest = divmod(seconds, 3600)
    minutes, seconds = divmod(rest, 60)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}"
