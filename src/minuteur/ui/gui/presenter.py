"""Tout ce que l'interface graphique calcule, sans Tkinter : testable sans écran."""

from __future__ import annotations

import os
import shlex
from dataclasses import dataclass
from datetime import datetime, tzinfo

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
from minuteur.actions.script import MAX_TIMEOUT
from minuteur.app import i18n
from minuteur.app.controller import ActionInvalid, Snapshot
from minuteur.app.formatting import ArgumentSyntaxError, format_instant
from minuteur.core.durations import format_duration
from minuteur.core.timer import TimerState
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
    script_timeout: str = "60"  # minutes, 0 = aucun


@dataclass(frozen=True)
class ActionChoice:
    action_id: str
    label: str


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


def parse_timeout(text: str) -> float | None:
    """Délai maximal saisi en minutes, rendu en secondes ; ``None`` = aucun."""
    try:
        minutes = float(text.strip().replace(",", ".") or "0")
    except ValueError:
        minutes = -1.0
    if not 0 <= minutes * 60 <= MAX_TIMEOUT:
        raise ActionInvalid([Problem("timeout_invalid", text)])
    return minutes * 60 or None


def build_action(form: ActionForm, sound: bool) -> Action:
    if form.action_id == RunScript.id:
        path = form.script_path.strip().strip('"')
        return RunScript(
            os.path.abspath(path) if path else "",
            split_arguments(form.script_args),
            timeout=parse_timeout(form.script_timeout),
        )
    if form.action_id == Notify.id:
        message = form.message.strip() or i18n.tr("notify.default")
        return Notify(message, i18n.tr("app.name"), sound)
    return action_class(form.action_id).from_dict({"id": form.action_id})


def form_from_action(action: Action) -> ActionForm:
    if isinstance(action, RunScript):
        args = " ".join(
            f'"{arg}"' if not arg or any(c in arg for c in " \t'") else arg for arg in action.args
        )
        timeout = "0" if action.timeout is None else f"{action.timeout / 60:.15g}"
        return ActionForm(
            action.id, script_path=action.path, script_args=args, script_timeout=timeout
        )
    if isinstance(action, Notify):
        return ActionForm(action.id, message=action.message)
    return ActionForm(action.id)


def form_from_request(request: TimerRequest) -> ActionForm | None:
    """Formulaire d'un minuteur enregistré, ou ``None`` si son action est illisible."""
    try:
        return form_from_action(action_from_dict(request.action))
    except ActionError:
        return None


def warnings_to_text(seconds: tuple[int, ...]) -> str:
    return ", ".join(f"{value / 60:g}" for value in seconds)


def parse_settings(
    current: Settings, grace: str, warnings: str, sound: bool, theme: str
) -> Settings:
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
        theme=theme,
        presets=current.presets,
        last=current.last,
    )
