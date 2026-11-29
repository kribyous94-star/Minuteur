"""Mise en forme commune aux deux interfaces (graphique et ligne de commande)."""

from __future__ import annotations

from datetime import datetime, timedelta, tzinfo

from minuteur.actions import ActionError, Problem, action_from_dict
from minuteur.app import i18n
from minuteur.app.controller import (
    ActionFinished,
    ActionInvalid,
    NothingToRelaunch,
    PendingTimer,
    StateNotSaved,
    TimerBusy,
)
from minuteur.core.durations import DurationError
from minuteur.core.timer import InvalidTransition
from minuteur.storage.history import HistoryEntry


class ArgumentSyntaxError(ValueError):
    """Guillemet non fermé dans les arguments d'un script."""


def format_instant(instant: datetime, now: datetime, tz: tzinfo | None = None) -> str:
    """Heure locale, précédée de la date quand ce n'est pas aujourd'hui."""
    local, today = instant.astimezone(tz), now.astimezone(tz).date()
    if local.date() == today:
        return local.strftime("%H:%M:%S")
    if local.date() == today + timedelta(days=1):
        return i18n.tr("ui.tomorrow", time=local.strftime("%H:%M:%S"))
    return local.strftime("%d/%m/%Y %H:%M")


def describe_error(error: Exception) -> str:
    if isinstance(error, DurationError):
        return i18n.describe_duration_error(error)
    if isinstance(error, ActionInvalid):
        return "\n".join(i18n.describe_problem(problem) for problem in error.problems)
    if isinstance(error, ArgumentSyntaxError):
        return i18n.tr("ui.error.arguments")
    if isinstance(error, StateNotSaved):
        return i18n.tr("ui.error.state_not_saved")
    if isinstance(error, NothingToRelaunch):
        return i18n.tr("ui.error.no_last")
    if isinstance(error, TimerBusy):
        return i18n.tr("ui.error.busy")
    if isinstance(error, InvalidTransition):
        return i18n.tr("ui.error.transition")
    return i18n.describe_problem(Problem("unexpected", str(error)))


def describe_result(event: ActionFinished) -> str:
    action = i18n.describe_action(event.action)
    result = event.result
    if result.success:
        key = "ui.result.simulated" if result.dry_run else "ui.result.done"
        return i18n.tr(key, action=action)
    if result.problems:
        reason = " ".join(i18n.describe_problem(problem) for problem in result.problems)
    elif result.timed_out:
        reason = i18n.tr("ui.result.timeout")
    else:
        reason = i18n.tr("ui.result.code", code=result.returncode)
        if result.output:
            reason += "\n" + result.output[-300:]
    return i18n.tr("ui.result.failed", action=action, reason=reason)


def describe_pending(pending: PendingTimer, now: datetime, tz: tzinfo | None = None) -> str:
    key = "ui.pending.simulated" if pending.dry_run else "ui.pending.question"
    return i18n.tr(
        key,
        action=i18n.describe_action(pending.action),
        time=format_instant(pending.deadline, now, tz),
    )


def history_rows(entries: list[HistoryEntry], tz: tzinfo | None = None) -> list[tuple[str, ...]]:
    """Lignes du tableau d'historique, la plus récente d'abord."""
    rows = []
    for entry in reversed(entries):
        try:
            action = i18n.describe_action(action_from_dict(entry.action))
        except ActionError:
            action = str(entry.action.get("id", "?"))
        start, deadline, end = (
            "" if instant is None else instant.astimezone(tz).strftime("%d/%m/%Y %H:%M")
            for instant in (entry.started_at, entry.deadline, entry.ended_at)
        )
        rows.append(
            (
                start,
                deadline,
                end,
                action,
                i18n.tr(f"outcome.{entry.outcome}"),
                "" if entry.returncode is None else str(entry.returncode),
            )
        )
    return rows
