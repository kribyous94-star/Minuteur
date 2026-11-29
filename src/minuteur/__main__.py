"""Point d'entrée : ``python -m minuteur`` ou commande ``minuteur``."""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Sequence

from minuteur import __version__
from minuteur.app import i18n
from minuteur.ui.cli import add_subcommands, run_cli
from minuteur.ui.gui import run_gui


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="minuteur",
        description=i18n.tr("cli.description"),
    )
    parser.add_argument("--version", action="version", version=f"minuteur {__version__}")
    parser.add_argument("--dry-run", action="store_true", help=i18n.tr("cli.help.dry_run"))
    add_subcommands(parser)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    # Exécutable fenêtré (sans console) : les flux standard n'existent pas.
    windowed = sys.stdout is None
    if windowed:
        sys.stdout = sys.stderr = open(os.devnull, "w", encoding="utf-8")  # noqa: SIM115
    args = build_parser().parse_args(argv)
    if windowed and args.command is not None:
        # Un minuteur sans console serait invisible et impossible à annuler : on refuse.
        return 2
    if args.command is None:
        return run_gui(force_dry_run=args.dry_run)
    return run_cli(args)


if __name__ == "__main__":
    raise SystemExit(main())
