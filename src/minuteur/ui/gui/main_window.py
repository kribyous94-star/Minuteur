"""Fenêtre principale : affiche le modèle du présentateur et relaie les clics au contrôleur."""

from __future__ import annotations

import logging
import tkinter as tk
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from tkinter import ttk

from minuteur.actions import Action, Notify, RunScript
from minuteur.app import formatting, i18n
from minuteur.app.controller import (
    ActionFinished,
    ControllerEvent,
    Restore,
    Snapshot,
    TimerController,
)
from minuteur.core.durations import DurationError, parse_duration
from minuteur.core.timer import GraceStarted
from minuteur.storage.settings import TimerRequest
from minuteur.ui.gui import presenter
from minuteur.ui.gui.dialogs import (
    GraceDialog,
    HistoryDialog,
    MessageDialog,
    Prompts,
    SettingsDialog,
    bring_to_front,
)
from minuteur.ui.gui.theme import apply_theme

TICK_MS = 200

_logger = logging.getLogger("minuteur")


class MainWindow:
    def __init__(
        self,
        root: tk.Tk,
        controller: TimerController,
        prompts: Prompts | None = None,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
        show_requested: Callable[[], bool] = lambda: False,
    ) -> None:
        self.root = root
        self.controller = controller
        self.prompts = prompts or Prompts()
        self._now = now
        self._show_requested = show_requested
        self.grace_dialog: GraceDialog | None = None
        self.message_dialog: MessageDialog | None = None
        self.closed = False
        self._drawn: tuple[object, ...] | None = None
        self._after_id: str | None = None
        choices, self._unavailable = presenter.action_choices(controller.backend)
        self._choices = {choice.label: choice.action_id for choice in choices}

        self.spec = tk.StringVar(root, "30m")
        self.action_name = tk.StringVar(root, choices[0].label if choices else "")
        self.script_path = tk.StringVar(root)
        self.script_args = tk.StringVar(root)
        self.message = tk.StringVar(root)
        self.script_timeout = tk.StringVar(root, "60")
        self.dry_run = tk.BooleanVar(root, controller.force_dry_run)
        self.preset_name = tk.StringVar(root)

        root.title(i18n.tr("app.name"))
        root.resizable(False, False)
        root.protocol("WM_DELETE_WINDOW", self.close)
        self._build()
        apply_theme(root, controller.settings.theme)
        self._load_last()
        self.refresh()

    # -- Construction ------------------------------------------------------------------------------

    def _build(self) -> None:
        body = ttk.Frame(self.root, padding=16)
        body.grid(sticky="nsew")
        # Largeurs minimales : la fenêtre ne change pas de taille selon l'action choisie.
        body.columnconfigure(1, weight=1, minsize=280)
        body.columnconfigure(2, minsize=90)

        def label(row: int, style: str = "TLabel") -> ttk.Label:
            widget = ttk.Label(body, style=style, anchor="center", wraplength=440, justify="center")
            widget.grid(row=row, column=0, columnspan=3, sticky="ew")
            return widget

        self.time_label = label(0, "Countdown.TLabel")
        self.status_label = label(1)
        self.deadline_label = label(2)
        self.action_label = label(3)
        self.simulation_label = label(4, "Simulation.TLabel")

        ttk.Separator(body).grid(row=5, column=0, columnspan=3, sticky="ew", pady=8)

        def field(row: int, key: str, widget: tk.Widget) -> ttk.Label:
            title = ttk.Label(body, text=i18n.tr(key))
            title.grid(row=row, column=0, sticky="w", padx=(0, 8), pady=2)
            widget.grid(row=row, column=1, sticky="ew", pady=2)
            return title

        self.spec_entry = ttk.Entry(body, textvariable=self.spec, width=36)
        field(6, "ui.spec", self.spec_entry)
        ttk.Label(body, text=i18n.tr("ui.spec_hint")).grid(row=7, column=1, sticky="w")
        self.action_box = ttk.Combobox(
            body, textvariable=self.action_name, values=list(self._choices), state="readonly"
        )
        field(8, "ui.action_label", self.action_box)
        self.action_box.bind("<<ComboboxSelected>>", lambda event: self._show_action_fields())

        path_entry = ttk.Entry(body, textvariable=self.script_path)
        browse = ttk.Button(body, text=i18n.tr("ui.browse"), command=self.browse)
        args_entry = ttk.Entry(body, textvariable=self.script_args)
        message_entry = ttk.Entry(body, textvariable=self.message)
        path_title = field(9, "ui.script", path_entry)
        browse.grid(row=9, column=2, padx=(4, 0))
        args_title = field(10, "ui.arguments", args_entry)
        message_title = field(11, "ui.message", message_entry)
        # Même ligne que le message : les deux ne sont jamais affichés ensemble.
        timeout_entry = ttk.Entry(body, textvariable=self.script_timeout)
        timeout_title = field(11, "ui.timeout", timeout_entry)
        self._script_widgets = (
            path_title,
            path_entry,
            browse,
            args_title,
            args_entry,
            timeout_title,
            timeout_entry,
        )
        self._message_widgets = (message_title, message_entry)

        if self._unavailable:
            text = i18n.tr("ui.unavailable", actions=", ".join(self._unavailable))
            ttk.Label(body, text=text, wraplength=440).grid(
                row=12, column=0, columnspan=3, sticky="w"
            )
        self.dry_run_box = ttk.Checkbutton(
            body, text=i18n.tr("ui.dry_run"), variable=self.dry_run, command=self.toggle_dry_run
        )
        self.dry_run_box.grid(row=13, column=0, columnspan=3, sticky="w", pady=4)

        main_buttons = ttk.Frame(body)
        main_buttons.grid(row=14, column=0, columnspan=3, pady=6)
        self.start_button = ttk.Button(main_buttons, text=i18n.tr("ui.start"), command=self.start)
        self.pause_button = ttk.Button(main_buttons, command=self.toggle_pause)
        self.cancel_button = ttk.Button(
            main_buttons, text=i18n.tr("ui.cancel"), command=self.cancel
        )
        self.relaunch_button = ttk.Button(
            main_buttons, text=i18n.tr("ui.relaunch"), command=self.relaunch
        )
        for column, button in enumerate(
            (self.start_button, self.pause_button, self.cancel_button, self.relaunch_button)
        ):
            button.grid(row=0, column=column, padx=4)

        adjust = ttk.Frame(body)
        adjust.grid(row=15, column=0, columnspan=3)
        self.adjust_buttons = {}
        for column, minutes in enumerate(presenter.ADJUSTMENTS_MINUTES):
            button = ttk.Button(
                adjust,
                text=i18n.tr("ui.adjust", value=minutes),
                width=8,
                command=lambda value=minutes: self.add(value),
            )
            button.grid(row=0, column=column, padx=2)
            self.adjust_buttons[minutes] = button

        modify = ttk.Frame(body)
        modify.grid(row=16, column=0, columnspan=3, pady=6)
        self.set_button = ttk.Button(
            modify, text=i18n.tr("ui.set_remaining"), command=self.set_remaining
        )
        self.change_button = ttk.Button(
            modify, text=i18n.tr("ui.change_action"), command=self.change_action
        )
        self.set_button.grid(row=0, column=0, padx=4)
        self.change_button.grid(row=0, column=1, padx=4)

        self.feedback_label = label(17, "Error.TLabel")

        ttk.Separator(body).grid(row=18, column=0, columnspan=3, sticky="ew", pady=6)
        presets = ttk.Frame(body)
        presets.grid(row=19, column=0, columnspan=3, sticky="ew")
        ttk.Label(presets, text=i18n.tr("ui.preset")).grid(row=0, column=0, padx=(0, 8))
        self.preset_box = ttk.Combobox(presets, textvariable=self.preset_name, state="readonly")
        self.preset_box.grid(row=0, column=1, sticky="ew")
        self.preset_box.bind("<<ComboboxSelected>>", lambda event: self.load_preset())
        presets.columnconfigure(1, weight=1)
        self.save_preset_button = ttk.Button(
            presets, text=i18n.tr("ui.preset.save"), command=self.save_preset
        )
        self.save_preset_button.grid(row=0, column=2, padx=4)
        self.delete_preset_button = ttk.Button(
            presets, text=i18n.tr("ui.preset.delete"), command=self.delete_preset
        )
        self.delete_preset_button.grid(row=0, column=3)
        self._list_presets()

        footer = ttk.Frame(body)
        footer.grid(row=20, column=0, columnspan=3, sticky="e", pady=(8, 0))
        ttk.Button(footer, text=i18n.tr("ui.history"), command=self.show_history).grid(
            row=0, column=0, padx=4
        )
        ttk.Button(footer, text=i18n.tr("ui.settings"), command=self.show_settings).grid(
            row=0, column=1
        )
        self._show_action_fields()

    def _show_action_fields(self) -> None:
        action_id = self._choices.get(self.action_name.get())
        for widgets, wanted in (
            (self._script_widgets, RunScript.id),
            (self._message_widgets, Notify.id),
        ):
            for widget in widgets:
                if action_id == wanted:
                    widget.grid()
                else:
                    widget.grid_remove()

    # -- Formulaire --------------------------------------------------------------------------------

    def load_form(self, form: presenter.ActionForm) -> None:
        for label, action_id in self._choices.items():
            if action_id == form.action_id:
                self.action_name.set(label)
        self.script_path.set(form.script_path)
        self.script_args.set(form.script_args)
        self.message.set(form.message)
        self.script_timeout.set(form.script_timeout)
        self._show_action_fields()

    def _load_last(self) -> None:
        if self.controller.settings.last is not None:
            self._load_request(self.controller.settings.last)

    def _read_action(self) -> Action:
        form = presenter.ActionForm(
            self._choices[self.action_name.get()],
            self.script_path.get(),
            self.script_args.get(),
            self.message.get(),
            self.script_timeout.get(),
        )
        return presenter.build_action(form, self.controller.settings.sound)

    def browse(self) -> None:
        path = self.prompts.choose_script(self.root, self.controller.backend.script_extensions)
        if path:
            self.script_path.set(path)

    # -- Commandes ---------------------------------------------------------------------------------

    def _run(self, command: Callable[[], object]) -> bool:
        """Exécute une commande et affiche son erreur éventuelle dans la fenêtre."""
        self.feedback_label.configure(text="", style="Error.TLabel")
        try:
            result = command()
        except Exception as error:
            _logger.info("commande refusée : %s", error)
            self.feedback_label.configure(text=formatting.describe_error(error))
            succeeded = False
        else:
            if isinstance(result, list):
                self.handle_events(result)
            succeeded = True
        self.refresh()
        return succeeded

    def start(self) -> None:
        self._run(
            lambda: self.controller.start(self.spec.get(), self._read_action(), self.dry_run.get())
        )

    def relaunch(self) -> None:
        def command() -> None:
            self.controller.relaunch_last(self.dry_run.get())
            self._load_last()

        self._run(command)

    # -- Préréglages -------------------------------------------------------------------------------

    def _list_presets(self) -> None:
        names = [preset.name for preset in self.controller.settings.presets]
        self.preset_box.configure(values=names)
        if self.preset_name.get() not in names:
            self.preset_name.set("")

    def _load_request(self, request: TimerRequest) -> bool:
        """Remplit le formulaire ; faux si l'action n'existe pas sur ce système."""
        form = presenter.form_from_request(request)
        if form is None or form.action_id not in self._choices.values():
            return False
        self.spec.set(request.spec)
        self.load_form(form)
        # Pendant un minuteur, la case reflète celui-ci : le formulaire ne la change pas.
        if not self.controller.snapshot().active:
            self.dry_run.set(request.dry_run or self.controller.force_dry_run)
        return True

    def load_preset(self) -> None:
        """Choisir un préréglage remplit le formulaire sans démarrer."""
        preset = self.controller.find_preset(self.preset_name.get())
        if preset is None:
            return
        was_simulated = self.dry_run.get()
        loaded = self._load_request(preset.request)
        text = "" if loaded else i18n.tr("ui.error.preset_unavailable")
        if loaded and was_simulated and not self.dry_run.get():
            text = i18n.tr("ui.preset.real")
        self.feedback_label.configure(text=text, style="Error.TLabel")

    def save_preset(self) -> None:
        name = self.prompts.ask_preset_name(self.root, self.preset_name.get())
        if not name:
            return

        def command() -> None:
            self.controller.save_preset(
                name, self.spec.get(), self._read_action(), self.dry_run.get()
            )
            self._list_presets()
            self.preset_name.set(name)

        self._run(command)

    def delete_preset(self) -> None:
        def command() -> None:
            self.controller.delete_preset(self.preset_name.get())
            self._list_presets()

        self._run(command)

    def toggle_pause(self) -> None:
        paused = self.pause_button.cget("text") == i18n.tr("ui.resume")
        self._run(self.controller.resume if paused else self.controller.pause)

    def cancel(self) -> bool:
        return self._run(self.controller.cancel)

    def add(self, minutes: int) -> None:
        self._run(lambda: self.controller.add(timedelta(minutes=minutes)))

    def set_remaining(self) -> None:
        def command() -> None:
            try:
                remaining = parse_duration(self.spec.get())
            except DurationError as error:
                raise DurationError(error.code, self.spec.get()) from error
            self.controller.set_remaining(remaining)

        self._run(command)

    def toggle_dry_run(self) -> None:
        """La case s'applique tout de suite au minuteur en cours : jamais de fausse simulation."""
        snapshot = self.controller.snapshot()
        if not snapshot.active or snapshot.action is None:
            return

        def command() -> None:
            try:
                self.controller.change_action(snapshot.action, self.dry_run.get())
            finally:
                self.dry_run.set(self.controller.snapshot().dry_run)

        self._run(command)

    def change_action(self) -> None:
        self._run(lambda: self.controller.change_action(self._read_action(), self.dry_run.get()))

    def postpone(self, minutes: int) -> None:
        self._run(lambda: self.controller.postpone(timedelta(minutes=minutes)))

    def fire_now(self) -> None:
        self._run(self.controller.fire_now)

    def show_history(self) -> HistoryDialog:
        return HistoryDialog(self.root, formatting.history_rows(self.controller.history.read()))

    def show_settings(self) -> SettingsDialog:
        settings = self.controller.settings

        def save(grace: str, warnings: str, sound: bool, theme: str) -> str | None:
            try:
                updated = presenter.parse_settings(
                    self.controller.settings, grace, warnings, sound, theme
                )
                self.controller.update_settings(updated)
            except (ValueError, OSError) as error:
                return str(error)
            apply_theme(self.root, theme)
            return None

        return SettingsDialog(
            self.root,
            str(settings.grace_seconds),
            presenter.warnings_to_text(settings.warning_seconds),
            settings.sound,
            settings.theme,
            save,
        )

    # -- Cycle de vie ------------------------------------------------------------------------------

    def restore(self) -> None:
        """Reprise au lancement (F-26) : demande quoi faire si l'échéance est passée."""
        outcome = self.controller.restore()
        snapshot = self.controller.snapshot()
        if outcome is Restore.RESUMED and snapshot.action is not None:
            self.load_form(presenter.form_from_action(snapshot.action))
            self.dry_run.set(snapshot.dry_run)
        pending = self.controller.pending
        if outcome is Restore.PENDING and pending is not None:
            message = formatting.describe_pending(pending, self._now())
            execute = self.prompts.ask_execute_pending(self.root, message)
            self._run(lambda: self.controller.resolve_pending(execute))
        if self.controller.corrupted_files:
            files = ", ".join(self.controller.corrupted_files)
            self.feedback_label.configure(text=i18n.tr("warning.corrupted", files=files))
        self.refresh()

    def run(self) -> None:
        """Lance la boucle de rafraîchissement."""
        self._after_id = self.root.after(TICK_MS, self._loop)

    def _loop(self) -> None:
        if self.closed:
            return
        # Programmé d'abord : une erreur ne doit jamais arrêter le minuteur.
        self._after_id = self.root.after(TICK_MS, self._loop)
        self.tick()

    def tick(self) -> None:
        if self._show_requested():
            self.show()
        self.handle_events(self.controller.tick())
        self.refresh()

    def handle_events(self, events: list[ControllerEvent]) -> None:
        for event in events:
            if isinstance(event, GraceStarted):
                if self.controller.settings.sound:
                    self.root.bell()
                if self.grace_dialog is not None:
                    self.grace_dialog.show()
            elif isinstance(event, ActionFinished):
                self._show_result(event)

    def _show_result(self, event: ActionFinished) -> None:
        text = formatting.describe_result(event)
        style = "TLabel" if event.result.success else "Error.TLabel"
        self.feedback_label.configure(text=text, style=style)
        if isinstance(event.action, Notify):
            text = (
                f"{event.action.message}\n\n{text}"
                if event.result.dry_run
                else event.action.message
            )
        elif event.result.success:
            return
        self.message_dialog = MessageDialog(self.root, i18n.tr("app.name"), text)

    def refresh(self) -> None:
        snapshot = self.controller.snapshot()
        # La case ne doit jamais contredire le minuteur en cours.
        if snapshot.active and self.dry_run.get() != snapshot.dry_run:
            self.dry_run.set(snapshot.dry_run)
        view = presenter.present(snapshot, self._now())
        # L'affichage change une fois par seconde : ne redessiner qu'alors (NF-04).
        drawn = (view, self.controller.settings.last is not None)
        if drawn != self._drawn:
            self._drawn = drawn
            self._draw(view, snapshot)
        self._sync_grace_dialog(view, snapshot)

    def _draw(self, view: presenter.ViewModel, snapshot: Snapshot) -> None:
        self.time_label.configure(text=view.time_text)
        self.status_label.configure(text=view.status_text)
        self.deadline_label.configure(text=view.deadline_text)
        self.action_label.configure(text=view.action_text)
        self.simulation_label.configure(text=view.simulation_text)
        self.pause_button.configure(text=view.pause_text)
        self.root.title(
            f"{view.time_text} — {i18n.tr('app.name')}" if snapshot.active else i18n.tr("app.name")
        )
        enabled = [
            (self.start_button, view.can_start),
            (
                self.relaunch_button,
                view.can_start and self.controller.settings.last is not None,
            ),
            (self.pause_button, view.can_pause),
            (self.cancel_button, view.can_cancel),
            (self.set_button, view.can_adjust),
            (self.change_button, view.can_adjust),
            *((button, view.can_adjust) for button in self.adjust_buttons.values()),
        ]
        # La simulation ne se modifie ni pendant le délai de grâce, ni si elle est imposée.
        enabled.append(
            (
                self.dry_run_box,
                not self.controller.force_dry_run and (view.can_start or view.can_adjust),
            )
        )
        for button, active in enabled:
            button.state(["!disabled" if active else "disabled"])

    def _sync_grace_dialog(self, view: presenter.ViewModel, snapshot: Snapshot) -> None:
        if not view.in_grace:
            if self.grace_dialog is not None:
                self.grace_dialog.destroy()
                self.grace_dialog = None
            return
        created = self.grace_dialog is None
        if self.grace_dialog is None:
            self.grace_dialog = GraceDialog(
                self.root,
                i18n.describe_action(snapshot.action),
                on_cancel=self.cancel,
                on_postpone=self.postpone,
                on_now=self.fire_now,
            )
        self.grace_dialog.update_view(view)
        if created:  # après l'affectation : une erreur ici ne doit pas multiplier les fenêtres
            self.grace_dialog.show()

    def show(self) -> None:
        """Ramène la fenêtre (second lancement de l'application)."""
        bring_to_front(self.root)
        self.root.attributes("-topmost", False)
        if self.grace_dialog is not None:
            self.grace_dialog.show()

    def close(self) -> None:
        snapshot = self.controller.snapshot()
        if snapshot.active:
            choice = self.prompts.ask_close(self.root)
            if choice == "keep":
                self.root.iconify()
                return
            if choice != "cancel":
                return
            if not self.controller.snapshot().active:  # déclenché pendant la question
                self.feedback_label.configure(text=i18n.tr("ui.too_late"), style="Error.TLabel")
                return
            if not self.cancel():
                return  # l'erreur est affichée : ne pas fermer en silence
        elif snapshot.executing and not self.prompts.ask_quit_while_running(self.root):
            return
        self.closed = True
        if self._after_id is not None:
            self.root.after_cancel(self._after_id)
        self.root.destroy()
