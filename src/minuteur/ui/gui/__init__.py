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
    from minuteur.app.instance import InstanceServer, instance_lock, request_show
    from minuteur.app.logging_setup import setup_logging
    from minuteur.storage.paths import data_dir
    from minuteur.system.base import get_backend
    from minuteur.ui.gui.main_window import MainWindow

    backend = get_backend()
    directory = data_dir(backend)
    lock = instance_lock(directory)
    if not lock.acquire():
        # Ramène la fenêtre existante ; à défaut (minuteur en ligne de commande), le dit.
        shown = request_show(directory)
        if force_dry_run or not shown:
            from tkinter import messagebox

            root.withdraw()
            key = "ui.dry_run_not_applied" if force_dry_run else "ui.already_running"
            messagebox.showwarning(i18n.tr("app.name"), i18n.tr(key))
        root.destroy()
        return 1 if force_dry_run else 0

    try:
        logger = setup_logging(directory)
        root.report_callback_exception = lambda kind, error, trace: logger.error(
            "erreur d'interface", exc_info=(kind, error, trace)
        )
        controller = TimerController(directory, backend, force_dry_run=force_dry_run)
        try:
            server = InstanceServer(directory)
        except OSError as error:
            logger.warning("second lancement non détectable : %s", error)
            server = None
        window = MainWindow(
            root,
            controller,
            show_requested=server.show_requested if server else lambda: False,
        )
        window.run()
        root.after_idle(window.restore)
        try:
            root.mainloop()
        finally:
            if server is not None:
                server.close()
            controller.wait_for_actions()  # le verrou reste pris tant qu'un script tourne
    finally:
        lock.release()
    return 0
