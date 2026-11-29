"""Chaque code d'erreur, action et résultat a un texte français."""

from __future__ import annotations

from datetime import timedelta

import pytest

from minuteur.actions import Problem, RunScript, Shutdown, action_ids
from minuteur.app import i18n
from minuteur.core.durations import DurationError
from minuteur.storage.history import OUTCOMES


def test_every_action_and_outcome_has_a_label() -> None:
    for action_id in action_ids():
        assert i18n.action_label(action_id) != action_id
    for outcome in OUTCOMES:
        assert i18n.tr(f"outcome.{outcome}")


@pytest.mark.parametrize(
    "code",
    [
        "unavailable",
        "script_missing",
        "script_not_found",
        "script_extension",
        "cwd_not_found",
        "script_unsafe",
        "timeout_invalid",
        "notification_unavailable",
        "unexpected",
    ],
)
def test_every_problem_has_a_text(code: str) -> None:
    assert i18n.describe_problem(Problem(code, "x"))


@pytest.mark.parametrize("code", ["empty", "format", "zero", "too_long", "time"])
def test_every_duration_error_has_a_text(code: str) -> None:
    assert i18n.describe_duration_error(DurationError(code, "abc"))


def test_unavailable_problem_names_the_action() -> None:
    assert "Veille prolongée" in i18n.describe_problem(Problem("unavailable", "hibernate"))


def test_describe_action() -> None:
    assert i18n.describe_action(Shutdown()) == "Éteindre"
    assert i18n.describe_action(RunScript(r"C:\s\sauve.bat")) == "Exécuter un script : sauve.bat"


@pytest.mark.parametrize(
    ("delay", "expected"),
    [
        (timedelta(minutes=5), "5 min"),
        (timedelta(hours=1, seconds=30), "1 h 30 s"),
        (timedelta(0), "0 s"),
    ],
)
def test_describe_delay(delay: timedelta, expected: str) -> None:
    assert i18n.describe_delay(delay) == expected
