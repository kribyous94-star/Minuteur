"""Analyse et formatage des durées."""

from __future__ import annotations

from datetime import UTC, datetime, time, timedelta, timezone, tzinfo

import pytest

from minuteur.core.durations import (
    MAX_DURATION,
    DurationError,
    format_duration,
    next_occurrence,
    parse_duration,
    parse_spec,
)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("90", timedelta(minutes=90)),
        ("1h30", timedelta(hours=1, minutes=30)),
        ("1h", timedelta(hours=1)),
        ("45m", timedelta(minutes=45)),
        ("45min", timedelta(minutes=45)),
        ("10mn", timedelta(minutes=10)),
        ("90s", timedelta(seconds=90)),
        ("2m30", timedelta(minutes=2, seconds=30)),
        ("1h30m15s", timedelta(hours=1, minutes=30, seconds=15)),
        ("1h2m3", timedelta(hours=1, minutes=2, seconds=3)),
        (" 1 H 30 ", timedelta(hours=1, minutes=30)),
        ("01:30:00", timedelta(hours=1, minutes=30)),
        ("0:00:10", timedelta(seconds=10)),
        ("999h", MAX_DURATION),
    ],
)
def test_parse_duration(text: str, expected: timedelta) -> None:
    assert parse_duration(text) == expected


@pytest.mark.parametrize(
    ("text", "code"),
    [
        ("", "empty"),
        ("   ", "empty"),
        ("abc", "format"),
        ("-5", "format"),
        ("1.5h", "format"),
        ("h30", "format"),
        ("30s15m", "format"),
        ("01:99:00", "format"),
        ("0", "zero"),
        ("0h0m", "zero"),
        ("1000h", "too_long"),
        ("9" * 30, "too_long"),
        ("9" * 6000, "too_long"),
    ],
)
def test_parse_duration_rejects(text: str, code: str) -> None:
    with pytest.raises(DurationError) as exc:
        parse_duration(text)
    assert exc.value.code == code


def test_parse_spec_distinguishes_time_and_duration() -> None:
    assert parse_spec("23:30") == time(23, 30)
    assert parse_spec("7:05") == time(7, 5)
    assert parse_spec("00:30:00") == timedelta(minutes=30)
    assert parse_spec("90") == timedelta(minutes=90)


@pytest.mark.parametrize("text", ["24:00", "12:60"])
def test_parse_spec_rejects_impossible_time(text: str) -> None:
    with pytest.raises(DurationError) as exc:
        parse_spec(text)
    assert exc.value.code == "time"


NOW = datetime(2026, 1, 15, 12, 0, tzinfo=UTC)
PLUS_ONE = timezone(timedelta(hours=1))  # 13:00 en heure locale


def test_next_occurrence_today() -> None:
    assert next_occurrence(time(23, 30), NOW, PLUS_ONE) == datetime(2026, 1, 15, 22, 30, tzinfo=UTC)


def test_next_occurrence_tomorrow_when_past() -> None:
    assert next_occurrence(time(12, 0), NOW, PLUS_ONE) == datetime(2026, 1, 16, 11, 0, tzinfo=UTC)


def test_next_occurrence_tomorrow_when_exactly_now() -> None:
    assert next_occurrence(time(13, 0), NOW, PLUS_ONE) == datetime(2026, 1, 16, 12, 0, tzinfo=UTC)


class _SpringForward(tzinfo):
    """UTC+1 jusqu'au 29 mars 2026 à 2 h (locale), UTC+2 ensuite."""

    def utcoffset(self, value: datetime | None) -> timedelta:
        assert value is not None
        return timedelta(hours=1) + self.dst(value)

    def dst(self, value: datetime | None) -> timedelta:
        assert value is not None
        changed = value.replace(tzinfo=None) >= datetime(2026, 3, 29, 2)
        return timedelta(hours=1 if changed else 0)

    def fromutc(self, value: datetime) -> datetime:
        changed = value.replace(tzinfo=None) >= datetime(2026, 3, 29, 1)
        return value + timedelta(hours=2 if changed else 1)


def test_next_occurrence_across_time_change() -> None:
    now = datetime(2026, 3, 28, 22, 0, tzinfo=UTC)  # 23:00 locale, veille du changement
    target = next_occurrence(time(12, 0), now, _SpringForward())
    assert target == datetime(2026, 3, 29, 10, 0, tzinfo=UTC)


def test_next_occurrence_system_timezone_is_future_and_within_a_day() -> None:
    target = next_occurrence(time(8, 15), NOW)
    assert NOW < target <= NOW + timedelta(hours=25)
    assert target.astimezone().time() == time(8, 15)
    assert target.tzinfo is UTC


@pytest.mark.parametrize(
    ("duration", "expected"),
    [
        (timedelta(0), "00:00:00"),
        (timedelta(seconds=-3), "00:00:00"),
        (timedelta(seconds=10), "00:00:10"),
        (timedelta(seconds=9, microseconds=1), "00:00:10"),
        (timedelta(hours=1, minutes=30), "01:30:00"),
        (timedelta(hours=27, seconds=1), "27:00:01"),
    ],
)
def test_format_duration(duration: timedelta, expected: str) -> None:
    assert format_duration(duration) == expected
