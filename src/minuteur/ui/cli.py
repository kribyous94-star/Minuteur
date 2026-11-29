"""Ligne de commande : le minuteur tourne au premier plan, ``Ctrl+C`` l'annule."""

from __future__ import annotations

import argparse
import os
import sys
import time
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime
from typing import TextIO

from minuteur.actions import (
    Action,
    Notify,
    RunScript,
    action_class,
    action_from_dict,
    action_ids,
)
from minuteur.actions.script import DEFAULT_TIMEOUT, MAX_TIMEOUT
from minuteur.app import formatting, i18n
from minuteur.app.controller import (
    ActionFinished,
    ControllerEvent,
    Restore,
    StateNotSaved,
    TimerController,
)
from minuteur.app.instance import instance_lock, request_show
from minuteur.app.logging_setup import setup_logging
from minuteur.core.durations import DurationError, format_duration
from minuteur.core.timer import GraceStarted, TimerState, WarningReached
from minuteur.storage.paths import data_dir
from minuteur.storage.settings import MAX_GRACE_SECONDS
from minuteur.system.base import get_backend

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_USAGE = 2
EXIT_CANCELLED = 130

TICK_SECONDS = 0.2


def _grace(text: str) -> int:
    value = int(text)
    if not 0 <= value <= MAX_GRACE_SECONDS:
        raise argparse.ArgumentTypeError(i18n.tr("cli.error.grace", maximum=MAX_GRACE_SECONDS))
    return value


def _timeout(text: str) -> float:
    value = float(text)
    if not 0 <= value * 60 <= MAX_TIMEOUT:
        raise argparse.ArgumentTypeError(i18n.tr("problem.timeout_invalid"))
    return value


def add_subcommands(parser: argparse.ArgumentParser) -> None:
    commands = parser.add_subparsers(dest="command", metavar=i18n.tr("cli.metavar.command"))

    def add(name: str) -> argparse.ArgumentParser:
        text = i18n.tr(f"cli.help.{name}")
        return commands.add_parser(name, help=text, description=text)

    start = add("start")
    resume = add("resume")
    last = add("last")
    preset = add("preset")
    add("presets")
    add("history")
    add("actions")

    preset.add_argument("name", help=i18n.tr("cli.help.name"))
    for command in (last, preset):
        command.add_argument("--replace", action="store_true", help=i18n.tr("cli.help.replace"))
    for command in (start, resume, last, preset):
        # SUPPRESS : ne pas écraser un « --dry-run » placé avant la sous-commande.
        command.add_argument(
            "--dry-run",
            action="store_true",
            default=argparse.SUPPRESS,
            help=i18n.tr("cli.help.dry_run"),
        )
    start.add_argument("spec", help=i18n.tr("cli.help.spec"))
    start.add_argument("--action", choices=action_ids(), help=i18n.tr("cli.help.action"))
    start.add_argument("--script", help=i18n.tr("cli.help.script"))
    start.add_argument("--arg", action="append", default=[], help=i18n.tr("cli.help.arg"))
    start.add_argument("--timeout", type=_timeout, help=i18n.tr("cli.help.timeout"))
    start.add_argument("--message", help=i18n.tr("cli.help.message"))
    start.add_argument("--grace", type=_grace, help=i18n.tr("cli.help.grace"))
    start.add_argument("--no-sound", action="store_true", help=i18n.tr("cli.help.no_sound"))
    start.add_argument("--replace", action="store_true", help=i18n.tr("cli.help.replace"))


def build_action(args: argparse.Namespace, sound: bool) -> Action:
    """Action décrite par les options ; lève ``ValueError`` si elles sont incohérentes."""
    action_id = args.action or (RunScript.id if args.script else None)
    if action_id is None:
        raise ValueError(i18n.tr("cli.error.no_action"))
    if action_id != RunScript.id and (args.script or args.arg or args.timeout is not None):
        raise ValueError(i18n.tr("cli.error.script_options"))
    if action_id != Notify.id and args.message is not None:
        raise ValueError(i18n.tr("cli.error.message_option"))
    if action_id == RunScript.id:
        path = os.path.abspath(args.script) if args.script else ""
        timeout = DEFAULT_TIMEOUT if args.timeout is None else args.timeout * 60 or None
        return RunScript(path, tuple(args.arg), timeout=timeout)
    if action_id == Notify.id:
        message = args.message or i18n.tr("notify.default")
        return Notify(message, i18n.tr("app.name"), sound)
    return action_class(action_id).from_dict({"id": action_id})


class Console:
    """Affichage : une ligne réécrite dans un terminal, un message par changement sinon."""

    def __init__(self, out: TextIO) -> None:
        self.out = out
        self._interactive = out.isatty()
        self._width = 0
        self._last_state: TimerState | None = None

    def line(self, text: str = "") -> None:
        """Écrit une ligne définitive, après avoir effacé le décompte en cours."""
        if self._width:
            self.out.write("\r" + " " * self._width + "\r")
            self._width = 0
        self.out.write(text + "\n")
        self.out.flush()

    def countdown(self, state: TimerState, text: str) -> None:
        if self._interactive:
            self.out.write("\r" + text.ljust(self._width))
            self.out.flush()
            self._width = len(text)
        elif state is not self._last_state:
            self.line(text)
        self._last_state = state


def _show_events(console: Console, events: list[ControllerEvent]) -> int | None:
    """Affiche les événements ; renvoie le code de sortie si l'action est terminée."""
    for event in events:
        if isinstance(event, WarningReached):
            delay = i18n.describe_delay(event.threshold)
            console.line(i18n.tr("cli.warning", delay=delay))
        elif isinstance(event, GraceStarted):
            console.line(i18n.tr("cli.grace_started"))
        elif isinstance(event, ActionFinished):
            if isinstance(event.action, Notify):
                console.line(event.action.message)
            console.line(formatting.describe_result(event))
            return EXIT_OK if event.result.success else EXIT_ERROR
    return None


def follow(
    controller: TimerController,
    console: Console,
    sleep: Callable[[float], None],
    events: list[ControllerEvent] | None = None,
) -> int:
    """Suit le minuteur jusqu'à son terme."""
    pending = list(events or [])
    while True:
        try:
            pending += controller.tick()
            code = _show_events(console, pending)
            pending = []
            if code is not None:
                return code
            snapshot = controller.snapshot()
            if snapshot.active:
                grace = snapshot.state is TimerState.GRACE
                assert snapshot.action is not None
                remaining = snapshot.grace_remaining if grace else snapshot.remaining
                key = "cli.countdown_grace" if grace else "cli.countdown"
                console.countdown(
                    snapshot.state,
                    i18n.tr(
                        key,
                        time=format_duration(remaining),
                        action=i18n.describe_action(snapshot.action),
                    ),
                )
            elif not snapshot.executing:
                return _show_events(console, controller.tick()) or EXIT_ERROR
            sleep(TICK_SECONDS)
        except KeyboardInterrupt:
            if controller.snapshot().active:
                try:
                    controller.cancel()
                except StateNotSaved as error:
                    console.line(formatting.describe_error(error))
                console.line(i18n.tr("cli.cancelled"))
                return EXIT_CANCELLED
            console.line(i18n.tr("cli.too_late"))


def _print_history(controller: TimerController, console: Console) -> int:
    rows = formatting.history_rows(controller.history.read())
    if not rows:
        console.line(i18n.tr("cli.history_empty"))
    for start, deadline, end, action, outcome, code in rows:
        details = i18n.tr("cli.history_details", start=start, deadline=deadline)
        console.line(f"{end}  {outcome:<10} {code:>3}  {action}  {details}")
    return EXIT_OK


def _print_presets(controller: TimerController, console: Console) -> int:
    if not controller.settings.presets:
        console.line(i18n.tr("cli.no_presets"))
    for preset in controller.settings.presets:
        action = i18n.action_label(str(preset.request.action.get("id")))
        note = f"  ({i18n.tr('outcome.simulated').lower()})" if preset.request.dry_run else ""
        console.line(f"{preset.name}  —  {preset.request.spec}  {action}{note}")
    return EXIT_OK


def _print_actions(controller: TimerController, console: Console) -> int:
    for action_id in action_ids():
        probe = action_class(action_id).from_dict({"id": action_id, "path": ""})
        unavailable = any(p.code == "unavailable" for p in controller.validate(probe))
        note = f"  ({i18n.tr('cli.unavailable')})" if unavailable else ""
        console.line(f"{action_id:<12} {i18n.action_label(action_id)}{note}")
    return EXIT_OK


def _start(
    args: argparse.Namespace,
    controller: TimerController,
    console: Console,
    sleep: Callable[[float], None],
) -> int:
    try:
        action = build_action(args, controller.settings.sound and not args.no_sound)
    except ValueError as error:
        console.line(str(error))
        return EXIT_USAGE
    if controller.has_saved_timer() and not args.replace:
        console.line(i18n.tr("cli.saved_timer"))
        return EXIT_ERROR
    try:
        controller.check(args.spec, action)  # avant d'abandonner l'ancien minuteur
        if args.replace:
            controller.discard_saved_timer()
        controller.start(
            args.spec,
            action,
            dry_run=getattr(args, "dry_run", False),
            grace_seconds=args.grace,
            sound=False if args.no_sound else None,
        )
    except Exception as error:
        console.line(formatting.describe_error(error))
        return EXIT_USAGE if isinstance(error, DurationError) else EXIT_ERROR
    return _announce(controller, console, sleep)


def _start_saved(
    args: argparse.Namespace,
    controller: TimerController,
    console: Console,
    sleep: Callable[[float], None],
) -> int:
    """Commandes ``last`` et ``preset``."""
    if args.command == "preset":
        preset = controller.find_preset(args.name)
        if preset is None:
            console.line(i18n.tr("cli.error.unknown_preset", name=args.name))
            return EXIT_USAGE
        request = preset.request
    else:
        request = controller.settings.last
        if request is None:
            console.line(i18n.tr("ui.error.no_last"))
            return EXIT_ERROR
    if controller.has_saved_timer() and not args.replace:
        console.line(i18n.tr("cli.saved_timer"))
        return EXIT_ERROR
    if getattr(args, "dry_run", False):
        request = replace(request, dry_run=True)
    try:
        controller.check(request.spec, action_from_dict(request.action))
        if args.replace:
            controller.discard_saved_timer()
        controller.start_request(request)
    except Exception as error:
        console.line(formatting.describe_error(error))
        return EXIT_ERROR
    return _announce(controller, console, sleep)


def _announce(controller: TimerController, console: Console, sleep: Callable[[float], None]) -> int:
    snapshot = controller.snapshot()
    assert snapshot.deadline is not None and snapshot.action is not None
    console.line(
        i18n.tr(
            "cli.started",
            action=i18n.describe_action(snapshot.action),
            time=formatting.format_instant(snapshot.deadline, datetime.now(UTC)),
        )
    )
    if snapshot.dry_run:
        console.line(i18n.tr("ui.simulation_banner"))
    return follow(controller, console, sleep)


def _resume(
    controller: TimerController,
    console: Console,
    sleep: Callable[[float], None],
    ask: Callable[[str], str],
) -> int:
    outcome = controller.restore()
    if outcome is Restore.NOTHING:
        console.line(i18n.tr("cli.nothing_to_resume"))
        return EXIT_ERROR
    events: list[ControllerEvent] = []
    if outcome is Restore.PENDING:
        assert controller.pending is not None
        console.line(formatting.describe_pending(controller.pending, datetime.now(UTC)))
        try:
            answer = ask(i18n.tr("cli.confirm"))
        except (EOFError, KeyboardInterrupt):
            console.line(i18n.tr("cli.kept"))
            return EXIT_CANCELLED
        execute = answer.strip().lower() in ("o", "oui")
        events = controller.resolve_pending(execute)
        if not execute:
            console.line(i18n.tr("cli.cancelled"))
            return EXIT_CANCELLED
    elif controller.snapshot().state is TimerState.PAUSED:
        controller.resume()
    if controller.snapshot().dry_run:
        console.line(i18n.tr("ui.simulation_banner"))
    return follow(controller, console, sleep, events)


def run_cli(
    args: argparse.Namespace,
    controller: TimerController | None = None,
    out: TextIO | None = None,
    sleep: Callable[[float], None] = time.sleep,
    ask: Callable[[str], str] = input,
) -> int:
    console = Console(out or sys.stdout)
    if controller is None:
        backend = get_backend()
        directory = data_dir(backend)
        setup_logging(directory)  # avant le contrôleur, pour journaliser ses avertissements
        controller = TimerController(
            directory, backend, force_dry_run=getattr(args, "dry_run", False)
        )
    if controller.corrupted_files:
        files = ", ".join(controller.corrupted_files)
        console.line(i18n.tr("warning.corrupted", files=files))
    if args.command == "history":
        return _print_history(controller, console)
    if args.command == "actions":
        return _print_actions(controller, console)
    if args.command == "presets":
        return _print_presets(controller, console)

    lock = instance_lock(controller.directory)
    if not lock.acquire():
        console.line(i18n.tr("cli.already_running"))
        request_show(controller.directory)
        return EXIT_ERROR
    try:
        if args.command == "resume":
            return _resume(controller, console, sleep, ask)
        if args.command == "start":
            return _start(args, controller, console, sleep)
        return _start_saved(args, controller, console, sleep)
    finally:
        lock.release()
