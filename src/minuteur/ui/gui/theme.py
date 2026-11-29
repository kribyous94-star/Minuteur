"""Thèmes clair (celui du système) et sombre (F-33)."""

from __future__ import annotations

import tkinter as tk
from tkinter import font, ttk

_LIGHT = {"warning": "#b35c00", "error": "#b00020"}
_DARK = {
    "background": "#1e1e1e",
    "foreground": "#e8e8e8",
    "field": "#2b2b2b",
    "button": "#363636",
    "active": "#454545",
    "disabled": "#7a7a7a",
    "warning": "#ff9f43",
    "error": "#ff6b6b",
}


def apply_theme(root: tk.Tk, theme: str) -> None:
    style = ttk.Style(root)
    if not hasattr(root, "_native_theme"):
        root._native_theme = style.theme_use()  # type: ignore[attr-defined]
    dark = theme == "dark"
    style.theme_use("clam" if dark else root._native_theme)  # type: ignore[attr-defined]
    colors = _DARK if dark else _LIGHT

    if dark:
        background, foreground = colors["background"], colors["foreground"]
        field, button = colors["field"], colors["button"]
        style.configure(
            ".",
            background=background,
            foreground=foreground,
            fieldbackground=field,
            insertcolor=foreground,
            bordercolor=button,
            lightcolor=button,
            darkcolor=button,
            troughcolor=field,
        )
        style.map(".", foreground=[("disabled", colors["disabled"])])
        style.configure("TButton", background=button)
        style.map("TButton", background=[("active", colors["active"]), ("disabled", background)])
        style.map("TCheckbutton", background=[("active", background)])
        style.configure("TCombobox", arrowcolor=foreground)
        style.map("TCombobox", fieldbackground=[("readonly", field)])
        style.configure("Treeview", background=field, fieldbackground=field)
        style.configure("Treeview.Heading", background=button)

    # Les styles appartiennent au thème courant : à redéfinir après chaque changement.
    family = font.nametofont("TkFixedFont", root=root).actual("family")
    style.configure("Countdown.TLabel", font=(family, 36, "bold"))
    style.configure("Simulation.TLabel", foreground=colors["warning"])
    style.configure("Error.TLabel", foreground=colors["error"])

    frame_background = style.lookup("TFrame", "background")
    for window in (root, *(w for w in root.winfo_children() if isinstance(w, tk.Toplevel))):
        window.configure(background=frame_background)
    root.option_add("*Toplevel.background", frame_background)
    root.option_add("*TCombobox*Listbox.background", colors.get("field", "white"))
    root.option_add("*TCombobox*Listbox.foreground", colors.get("foreground", "black"))
