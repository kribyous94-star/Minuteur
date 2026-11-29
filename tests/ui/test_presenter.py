"""Présentateur de l'interface graphique : aucun écran nécessaire."""

from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta

import pytest

from minuteur.actions import Notify, RunScript, Shutdown, Sleep
from minuteur.actions.base import ActionResult, Problem
from minuteur.app import formatting
from minuteur.app.controller import (
    ActionFinished,
    ActionInvalid,
    PendingTimer,
    Snapshot,
    TimerBusy,
)
from minuteur.core.durations import DurationError
from minuteur.core.timer import InvalidTransition, TimerState
from minuteur.storage.history import HistoryEntry
from minuteur.storage.settings import Settings, TimerRequest
from minuteur.system.windows import WindowsBackend
from minuteur.ui.gui import presenter

NOW = datetime(2026, 1, 15, 12, 0, tzinfo=UTC)
MIN = timedelta(minutes=1)


def snapshot(state: TimerState, **changes) -> Snapshot:
    values = {
        "state": state,
        "remaining": 90 * MIN,
        "grace_remaining": timedelta(seconds=12),
        "deadline": NOW + 90 * MIN,
        "action": Shutdown(),
        "dry_run": False,
        "executing": False,
    }
    return Snapshot(**{**values, **changes})


@pytest.mark.parametrize(
    ("state", "start", "pause", "cancel", "adjust", "time"),
    [
        (TimerState.IDLE, True, False, False, False, "01:30:00"),
        (TimerState.RUNNING, False, True, True, True, "01:30:00"),
        (TimerState.PAUSED, False, True, True, True, "01:30:00"),
        (TimerState.GRACE, False, False, True, False, "00:00:12"),
        (TimerState.FIRED, True, False, False, False, "01:30:00"),
        (TimerState.CANCELLED, True, False, False, False, "01:30:00"),
    ],
)
def test_buttons_follow_the_state(state, start, pause, cancel, adjust, time) -> None:
    view = presenter.present(snapshot(state), NOW, UTC)
    assert (view.can_start, view.can_pause, view.can_cancel, view.can_adjust) == (
        start,
        pause,
        cancel,
        adjust,
    )
    assert view.time_text == time
    assert view.in_grace is (state is TimerState.GRACE)
    assert view.status_text


def test_running_texts() -> None:
    view = presenter.present(snapshot(TimerState.RUNNING), NOW, UTC)
    assert view.deadline_text == "Échéance : 13:30:00"
    assert view.action_text == "Action : Éteindre"
    assert view.pause_text == "Pause"
    assert view.simulation_text == ""


def test_paused_and_simulated_texts() -> None:
    view = presenter.present(snapshot(TimerState.PAUSED, dry_run=True), NOW, UTC)
    assert view.pause_text == "Reprendre"
    assert "si reprise" in view.deadline_text
    assert "SIMULATION" in view.simulation_text


def test_executing_status() -> None:
    view = presenter.present(snapshot(TimerState.FIRED, executing=True), NOW, UTC)
    assert view.status_text == "Action en cours…"
    assert view.action_text == ""


@pytest.mark.parametrize(
    ("offset", "expected"),
    [
        (timedelta(hours=1), "13:00:00"),
        (timedelta(days=1), "demain 12:00:00"),
        (timedelta(days=3), "18/01/2026 12:00"),
    ],
)
def test_format_instant(offset: timedelta, expected: str) -> None:
    assert formatting.format_instant(NOW + offset, NOW, UTC) == expected


def test_unavailable_actions_are_listed_apart() -> None:
    backend = WindowsBackend(env={}, hibernate_enabled=lambda: False)
    choices, unavailable = presenter.action_choices(backend)
    ids = [choice.action_id for choice in choices]
    assert "hibernate" not in ids
    assert {"shutdown", "run_script", "notify"} <= set(ids)
    assert unavailable == ["Veille prolongée"]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("", ()),
        ("a  b", ("a", "b")),
        ('"deux mots" C:\\x\\y', ("deux mots", "C:\\x\\y")),
        ("#1 ''", ("#1", "")),
    ],
)
def test_split_arguments(text: str, expected: tuple[str, ...]) -> None:
    assert presenter.split_arguments(text) == expected


def test_unclosed_quote() -> None:
    with pytest.raises(presenter.ArgumentSyntaxError):
        presenter.split_arguments('"oups')


def test_build_actions() -> None:
    assert presenter.build_action(presenter.ActionForm("sleep"), True) == Sleep()
    notify = presenter.build_action(presenter.ActionForm("notify", message="  "), False)
    assert notify == Notify("Le minuteur est terminé.", "Minuteur", False)
    script = presenter.build_action(
        presenter.ActionForm("run_script", '"essai.bat"', 'a "b c"'), True
    )
    assert script == RunScript(os.path.abspath("essai.bat"), ("a", "b c"))
    assert presenter.build_action(presenter.ActionForm("run_script"), True) == RunScript("")


@pytest.mark.parametrize(
    "action",
    [
        Shutdown(),
        Notify("bonjour", "Minuteur", True),
        RunScript(os.path.abspath("a.sh"), ("x", "deux mots", "", "l'été")),
    ],
)
def test_form_round_trip(action) -> None:
    form = presenter.form_from_action(action)
    if isinstance(action, RunScript):
        # L'apostrophe impose des guillemets doubles à la relecture.
        assert presenter.split_arguments(form.script_args) == action.args
    assert presenter.build_action(form, True) == action


def test_form_from_request() -> None:
    form = presenter.form_from_request(TimerRequest("1h", {"id": "sleep"}))
    assert form == presenter.ActionForm("sleep")
    assert presenter.form_from_request(TimerRequest("1h", {"id": "??"})) is None


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (DurationError("format", "abc"), "abc"),
        (ActionInvalid([Problem("script_missing")]), "script"),
        (formatting.ArgumentSyntaxError("x"), "guillemet"),
        (TimerBusy(), "déjà actif"),
        (InvalidTransition("pause", TimerState.IDLE), "impossible"),
        (RuntimeError("boum"), "boum"),
    ],
)
def test_describe_error(error: Exception, expected: str) -> None:
    assert expected in formatting.describe_error(error)


@pytest.mark.parametrize(
    ("result", "expected"),
    [
        (ActionResult(True, 0), "exécuté"),
        (ActionResult(True, 0, dry_run=True), "simulé"),
        (ActionResult(False, problems=(Problem("script_missing"),)), "Aucun script"),
        (ActionResult(False, timed_out=True), "Délai maximal"),
        (ActionResult(False, 3, "détail"), "Code de retour : 3.\ndétail"),
        (ActionResult(False, 3), "Code de retour : 3."),
    ],
)
def test_describe_result(result: ActionResult, expected: str) -> None:
    assert expected in formatting.describe_result(ActionFinished(Shutdown(), result))


@pytest.mark.parametrize("dry_run", [False, True])
def test_describe_pending(dry_run: bool) -> None:
    pending = PendingTimer(Shutdown(), NOW, dry_run, NOW)
    text = formatting.describe_pending(pending, NOW, UTC)
    assert "Éteindre" in text and "12:00:00" in text
    assert ("simulation" in text) is dry_run


def test_history_rows_newest_first() -> None:
    entries = [
        HistoryEntry(NOW, NOW, {"id": "shutdown"}, "cancelled"),
        HistoryEntry(NOW, NOW + MIN, {"id": "disparue"}, "failed", returncode=2),
    ]
    assert formatting.history_rows(entries, UTC) == [
        ("15/01/2026 12:00", "", "15/01/2026 12:01", "disparue", "Échec", "2"),
        ("15/01/2026 12:00", "", "15/01/2026 12:00", "Éteindre", "Annulé", ""),
    ]


def test_settings_form() -> None:
    current = Settings(theme="dark")
    updated = presenter.parse_settings(current, " 10 ", "1; 10, 0.5", False, "dark")
    assert updated == Settings(10, (600, 60, 30), False, "dark")
    assert presenter.warnings_to_text(updated.warning_seconds) == "10, 1, 0.5"
    assert presenter.parse_settings(current, "0", "", True, "light").warning_seconds == ()


@pytest.mark.parametrize(
    ("grace", "warnings"),
    [("x", "5"), ("-1", "5"), ("601", "5"), ("30", "cinq"), ("30", "0"), ("30", "inf")],
)
def test_settings_form_rejects(grace: str, warnings: str) -> None:
    with pytest.raises(ValueError):
        presenter.parse_settings(Settings(), grace, warnings, True, "light")
