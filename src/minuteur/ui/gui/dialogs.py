"""Fenêtres secondaires. Elles affichent et relaient les clics, sans règle métier."""

from __future__ import annotations

import contextlib
import tkinter as tk
from collections.abc import Callable
from tkinter import filedialog, messagebox, simpledialog, ttk

from minuteur.app import i18n
from minuteur.storage.settings import THEMES
from minuteur.ui.gui import presenter


def bring_to_front(window: tk.Wm) -> None:
    window.deiconify()
    window.attributes("-topmost", True)
    window.lift()
    window.focus_force()


class GraceDialog(tk.Toplevel):
    """Décompte final au premier plan. Fermer, Échap ou Entrée annulent : c'est le choix sûr."""

    def __init__(
        self,
        master: tk.Misc,
        action_text: str,
        on_cancel: Callable[[], None],
        on_postpone: Callable[[int], None],
        on_now: Callable[[], None],
    ) -> None:
        super().__init__(master)
        self.title(i18n.tr("ui.grace.title"))
        self.resizable(False, False)
        self.protocol("WM_DELETE_WINDOW", on_cancel)
        body = ttk.Frame(self, padding=20)
        body.grid(sticky="nsew")
        ttk.Label(body, text=i18n.tr("ui.grace.message", action=action_text)).grid(
            row=0, column=0, columnspan=4
        )
        self.countdown = ttk.Label(body, style="Countdown.TLabel")
        self.countdown.grid(row=1, column=0, columnspan=4, pady=10)
        self.simulation = ttk.Label(body, style="Simulation.TLabel")
        self.simulation.grid(row=2, column=0, columnspan=4)

        self.cancel_button = ttk.Button(body, text=i18n.tr("ui.cancel"), command=on_cancel)
        self.cancel_button.grid(row=3, column=0, padx=4, pady=(10, 0))
        self.postpone_buttons = []
        for column, minutes in enumerate(presenter.POSTPONE_MINUTES, start=1):
            button = ttk.Button(
                body,
                text=i18n.tr("ui.grace.postpone", value=minutes),
                command=lambda value=minutes: on_postpone(value),
            )
            button.grid(row=3, column=column, padx=4, pady=(10, 0))
            self.postpone_buttons.append(button)
        self.now_button = ttk.Button(body, text=i18n.tr("ui.grace.now"), command=on_now)
        self.now_button.grid(row=3, column=3, padx=4, pady=(10, 0))

        self.bind("<Escape>", lambda event: on_cancel())
        self.bind("<Return>", lambda event: on_cancel())

    def show(self) -> None:
        bring_to_front(self)
        self.cancel_button.focus_set()
        self.take_grab()

    def take_grab(self) -> None:
        """Une boîte modale déjà ouverte ne doit jamais empêcher d'annuler."""
        # Pas de grab_current() : il lève KeyError quand une liste déroulante est ouverte.
        with contextlib.suppress(tk.TclError):  # fenêtre pas encore visible
            if str(self.tk.call("grab", "current", str(self))) != str(self):
                self.grab_set()

    def update_view(self, view: presenter.ViewModel) -> None:
        self.take_grab()
        self.countdown.configure(text=view.time_text)
        self.simulation.configure(text=view.simulation_text)


class CloseDialog(tk.Toplevel):
    """Fermeture avec un minuteur actif (F-24). ``choice`` vaut ``cancel``, ``keep`` ou ``None``."""

    def __init__(self, master: tk.Misc) -> None:
        super().__init__(master)
        self.choice: str | None = None
        self.title(i18n.tr("ui.close.title"))
        self.resizable(False, False)
        body = ttk.Frame(self, padding=16)
        body.grid(sticky="nsew")
        ttk.Label(body, text=i18n.tr("ui.close.message")).grid(pady=(0, 8))
        self.buttons = {}
        for row, (choice, key) in enumerate(
            (
                ("cancel", "ui.close.cancel_timer"),
                ("keep", "ui.close.keep"),
                (None, "ui.close.back"),
            ),
            start=1,
        ):
            button = ttk.Button(body, text=i18n.tr(key), command=lambda c=choice: self.choose(c))
            button.grid(row=row, sticky="ew", pady=2)
            self.buttons[choice] = button
        self.bind("<Escape>", lambda event: self.choose(None))
        self.buttons[None].focus_set()

    def choose(self, choice: str | None) -> None:
        self.choice = choice
        self.destroy()


class MessageDialog(tk.Toplevel):
    """Message non bloquant : le minuteur continue pendant qu'il est affiché."""

    def __init__(self, master: tk.Misc, title: str, message: str) -> None:
        super().__init__(master)
        self.title(title)
        body = ttk.Frame(self, padding=20)
        body.grid(sticky="nsew")
        self.label = ttk.Label(body, text=message, wraplength=420, justify="center")
        self.label.grid()
        button = ttk.Button(body, text=i18n.tr("ui.ok"), command=self.destroy)
        button.grid(pady=(12, 0))
        self.bind("<Escape>", lambda event: self.destroy())
        bring_to_front(self)
        button.focus_set()


class HistoryDialog(tk.Toplevel):
    _COLUMNS = ("start", "deadline", "date", "action", "outcome", "code")

    def __init__(self, master: tk.Misc, rows: list[tuple[str, ...]]) -> None:
        super().__init__(master)
        self.title(i18n.tr("ui.history.title"))
        self.tree = ttk.Treeview(self, columns=self._COLUMNS, show="headings", height=15)
        for column, width in zip(self._COLUMNS, (120, 120, 120, 220, 90, 50), strict=True):
            self.tree.heading(column, text=i18n.tr(f"ui.history.{column}"))
            self.tree.column(column, width=width)
        for row in rows:
            self.tree.insert("", "end", values=row)
        scrollbar = ttk.Scrollbar(self, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        scrollbar.grid(row=0, column=1, sticky="ns")
        ttk.Button(self, text=i18n.tr("ui.close_window"), command=self.destroy).grid(
            row=1, column=0, columnspan=2, pady=6
        )
        self.rowconfigure(0, weight=1)
        self.columnconfigure(0, weight=1)


class SettingsDialog(tk.Toplevel):
    """``on_save(grâce, avertissements, son, thème)`` renvoie un message d'erreur, ou ``None``."""

    def __init__(
        self,
        master: tk.Misc,
        grace: str,
        warnings: str,
        sound: bool,
        theme: str,
        on_save: Callable[[str, str, bool, str], str | None],
    ) -> None:
        super().__init__(master)
        self.title(i18n.tr("ui.settings.title"))
        self.resizable(False, False)
        self._on_save = on_save
        self.grace = tk.StringVar(self, grace)
        self.warnings = tk.StringVar(self, warnings)
        self.sound = tk.BooleanVar(self, sound)
        self._themes = {i18n.tr(f"ui.theme.{name}"): name for name in THEMES}
        self.theme = tk.StringVar(self, i18n.tr(f"ui.theme.{theme}"))
        body = ttk.Frame(self, padding=16)
        body.grid(sticky="nsew")
        for row, (key, variable) in enumerate(
            (("ui.settings.grace", self.grace), ("ui.settings.warnings", self.warnings))
        ):
            ttk.Label(body, text=i18n.tr(key)).grid(row=row, column=0, sticky="w", pady=2)
            ttk.Entry(body, textvariable=variable, width=12).grid(row=row, column=1, padx=8)
        ttk.Checkbutton(body, text=i18n.tr("ui.settings.sound"), variable=self.sound).grid(
            row=2, column=0, sticky="w"
        )
        ttk.Label(body, text=i18n.tr("ui.settings.theme")).grid(row=3, column=0, sticky="w")
        ttk.Combobox(
            body,
            textvariable=self.theme,
            values=list(self._themes),
            state="readonly",
            width=10,
        ).grid(row=3, column=1, padx=8, pady=2)
        self.error = ttk.Label(body, style="Error.TLabel", wraplength=360)
        self.error.grid(row=4, column=0, columnspan=2)
        ttk.Button(body, text=i18n.tr("ui.settings.save"), command=self.save).grid(
            row=5, column=0, columnspan=2, pady=(8, 0)
        )

    def save(self) -> None:
        message = self._on_save(
            self.grace.get(),
            self.warnings.get(),
            self.sound.get(),
            self._themes[self.theme.get()],
        )
        if message is None:
            self.destroy()
        else:
            self.error.configure(text=message)


class Prompts:
    """Questions bloquantes, regroupées pour être remplacées dans les tests."""

    def ask_close(self, master: tk.Misc) -> str | None:
        dialog = CloseDialog(master)
        dialog.transient(master.winfo_toplevel())
        dialog.grab_set()
        master.wait_window(dialog)
        return dialog.choice

    def ask_execute_pending(self, master: tk.Misc, message: str) -> bool:
        return messagebox.askyesno(
            i18n.tr("ui.pending.title"), message, default=messagebox.NO, parent=master
        )

    def ask_quit_while_running(self, master: tk.Misc) -> bool:
        return messagebox.askyesno(
            i18n.tr("app.name"), i18n.tr("ui.quit_running"), default=messagebox.NO, parent=master
        )

    def ask_preset_name(self, master: tk.Misc, initial: str) -> str:
        name = simpledialog.askstring(
            i18n.tr("ui.preset"),
            i18n.tr("ui.preset.name"),
            initialvalue=initial,
            parent=master,
        )
        return (name or "").strip()

    def choose_script(self, master: tk.Misc, extensions: tuple[str, ...]) -> str:
        patterns = " ".join(f"*{extension}" for extension in extensions)
        return filedialog.askopenfilename(
            parent=master,
            title=i18n.tr("ui.choose_script"),
            filetypes=[
                (i18n.tr("ui.script_files"), patterns),
                (i18n.tr("ui.all_files"), "*"),
            ],
        )
