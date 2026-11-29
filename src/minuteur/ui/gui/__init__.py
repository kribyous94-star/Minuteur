"""Interface graphique Tkinter.

Ce module n'importe pas Tkinter à l'import : le présentateur reste utilisable sans lui.
"""

from __future__ import annotations

import sys


def run_gui(force_dry_run: bool = False) -> int:
    """Ouvre la fenêtre principale ; renvoie le code de sortie du processus."""
    from minuteur.app import i18n

    try:
        import tkinter as tk

        root = tk.Tk()
    except Exception as error:  # Tkinter absent ou pas d'affichage
        print(i18n.tr("ui.error.no_display", detail=error), file=sys.stderr)
        return 1

    from minuteur.app.controller import TimerController
    from minuteur.app.logging_setup import setup_logging
    from minuteur.storage.paths import data_dir
    from minuteur.system.base import get_backend
    from minuteur.ui.gui.main_window import MainWindow

    backend = get_backend()
    directory = data_dir(backend)
    logger = setup_logging(directory)
    root.report_callback_exception = lambda kind, error, trace: logger.error(
        "erreur d'interface", exc_info=(kind, error, trace)
    )
    controller = TimerController(directory, backend, force_dry_run=force_dry_run)
    window = MainWindow(root, controller)
    window.run()
    root.after_idle(window.restore)
    root.mainloop()
    return 0
