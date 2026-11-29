"""Tout ce que l'interface graphique calcule, sans Tkinter : testable sans écran."""

from __future__ import annotations

import os
import shlex
from dataclasses import dataclass
from datetime import datetime, timedelta, tzinfo

from minuteur.actions import (
    Action,
    ActionError,
    Notify,
    Problem,
    RunScript,
    action_class,
    action_from_dict,
    action_ids,
)
from minuteur.app import i18n
from minuteur.app.controller import (
    ActionFinished,
    ActionInvalid,
    PendingTimer,
    Snapshot,
    TimerBusy,
)
from minuteur.core.durations import DurationError, format_duration
from minuteur.core.timer import InvalidTransition, TimerState
from minuteur.storage.history import HistoryEntry
from minuteur.storage.settings import (
    MAX_GRACE_SECONDS,
    MAX_WARNING_SECONDS,
    Settings,
    TimerRequest,
)
from minuteur.system.base import SystemBackend

ADJUSTMENTS_MINUTES = (-5, -1, 1, 5, 15)
POSTPONE_MINUTES = (5, 10)


@dataclass(frozen=True)
class ViewModel:
    time_text: str
    status_text: str
    deadline_text: str
    action_text: str
    simulation_text: str
    pause_text: str
    can_start: bool
    can_pause: bool
    can_cancel: bool
    can_adjust: bool  # ajouter du temps, fixer le temps restant, changer d'action
    in_grace: bool


@dataclass(frozen=True)
class ActionForm:
    """Saisie brute des champs décrivant l'action."""

    action_id: str
    script_path: str = ""
    script_args: str = ""
    message: str = ""


@dataclass(frozen=True)
class ActionChoice:
    action_id: str
    label: str


class ArgumentSyntaxError(ValueError):
    """Guillemet non fermé dans les arguments du script."""


def format_instant(instant: datetime, now: datetime, tz: tzinfo | None = None) -> str:
    """Heure locale, précédée de la date quand ce n'est pas aujourd'hui."""
    local, today = instant.astimezone(tz), now.astimezone(tz).date()
    if local.date() == today:
        return local.strftime("%H:%M:%S")
    if local.date() == today + timedelta(days=1):
        return i18n.tr("ui.tomorrow", time=local.strftime("%H:%M:%S"))
    return local.strftime("%d/%m/%Y %H:%M")


def present(snapshot: Snapshot, now: datetime, tz: tzinfo | None = None) -> ViewModel:
    state = snapshot.state
    adjustable = state in (TimerState.RUNNING, TimerState.PAUSED)
    shown = snapshot.grace_remaining if state is TimerState.GRACE else snapshot.remaining
    status = i18n.tr("ui.executing" if snapshot.executing else f"ui.state.{state.value}")
    deadline = ""
    if adjustable and snapshot.deadline is not None:
        key = "ui.deadline_paused" if state is TimerState.PAUSED else "ui.deadline"
        deadline = i18n.tr(key, time=format_instant(snapshot.deadline, now, tz))
    action = ""
    if snapshot.active and snapshot.action is not None:
        action = i18n.tr("ui.action", action=i18n.describe_action(snapshot.action))
    simulated = snapshot.dry_run and (snapshot.active or snapshot.executing)
    return ViewModel(
        time_text=format_duration(shown),
        status_text=status,
        deadline_text=deadline,
        action_text=action,
        simulation_text=i18n.tr("ui.simulation_banner") if simulated else "",
        pause_text=i18n.tr("ui.resume" if state is TimerState.PAUSED else "ui.pause"),
        can_start=not snapshot.active,
        can_pause=adjustable,
        can_cancel=snapshot.active,
        can_adjust=adjustable,
        in_grace=state is TimerState.GRACE,
    )


def action_choices(backend: SystemBackend) -> tuple[list[ActionChoice], list[str]]:
    """Actions sélectionnables, et libellés de celles que le système ne propose pas (F-18)."""
    available, unavailable = [], []
    for action_id in action_ids():
        probe = {"id": action_id, "path": ""}
        cls = action_class(action_id)
        problems = cls.from_dict(probe).validate(backend)
        if any(problem.code == "unavailable" for problem in problems):
            unavailable.append(i18n.action_label(action_id))
        else:
            available.append(ActionChoice(action_id, i18n.action_label(action_id)))
    return available, unavailable


def split_arguments(text: str) -> tuple[str, ...]:
    """Découpe à la manière d'un shell, sans traiter ``\\`` (chemins Windows)."""
    lexer = shlex.shlex(text, posix=True)
    lexer.whitespace_split = True
    lexer.escape = ""
    lexer.commenters = ""
    try:
        return tuple(lexer)
    except ValueError as error:
        raise ArgumentSyntaxError(str(error)) from error


def build_action(form: ActionForm, sound: bool) -> Action:
    if form.action_id == RunScript.id:
        path = form.script_path.strip().strip('"')
        return RunScript(os.path.abspath(path) if path else "", split_arguments(form.script_args))
    if form.action_id == Notify.id:
        message = form.message.strip() or i18n.tr("notify.default")
        return Notify(message, i18n.tr("app.name"), sound)
    return action_class(form.action_id).from_dict({"id": form.action_id})


def form_from_action(action: Action) -> ActionForm:
    if isinstance(action, RunScript):
        args = " ".join(
            f'"{arg}"' if not arg or any(c in arg for c in " \t'") else arg for arg in action.args
        )
        return ActionForm(action.id, script_path=action.path, script_args=args)
    if isinstance(action, Notify):
        return ActionForm(action.id, message=action.message)
    return ActionForm(action.id)


def form_from_request(request: TimerRequest) -> ActionForm | None:
    """Formulaire d'un minuteur enregistré, ou ``None`` si son action est illisible."""
    try:
        return form_from_action(action_from_dict(request.action))
    except ActionError:
        return None


def describe_error(error: Exception) -> str:
    if isinstance(error, DurationError):
        return i18n.describe_duration_error(error)
    if isinstance(error, ActionInvalid):
        return "\n".join(i18n.describe_problem(problem) for problem in error.problems)
    if isinstance(error, ArgumentSyntaxError):
        return i18n.tr("ui.error.arguments")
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
        rows.append(
            (
                entry.ended_at.astimezone(tz).strftime("%d/%m/%Y %H:%M"),
                action,
                i18n.tr(f"outcome.{entry.outcome}"),
                "" if entry.returncode is None else str(entry.returncode),
            )
        )
    return rows


def warnings_to_text(seconds: tuple[int, ...]) -> str:
    return ", ".join(f"{value / 60:g}" for value in seconds)


def parse_settings(current: Settings, grace: str, warnings: str, sound: bool) -> Settings:
    """Réglages saisis : délai de grâce en secondes, avertissements en minutes (« 5, 1 »)."""
    try:
        grace_seconds = int(grace.strip())
        parts = [part.strip() for part in warnings.replace(";", ",").split(",") if part.strip()]
        warning_seconds = tuple(round(float(part) * 60) for part in parts)
    except (ValueError, OverflowError) as error:
        raise ValueError(i18n.tr("ui.error.settings")) from error
    if not 0 <= grace_seconds <= MAX_GRACE_SECONDS or not all(
        1 <= value <= MAX_WARNING_SECONDS for value in warning_seconds
    ):
        raise ValueError(i18n.tr("ui.error.settings"))
    return Settings(
        grace_seconds=grace_seconds,
        warning_seconds=tuple(sorted(set(warning_seconds), reverse=True)),
        sound=sound,
        theme=current.theme,
        presets=current.presets,
        last=current.last,
    )
