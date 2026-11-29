"""Point d'entrée : ``python -m minuteur`` ou commande ``minuteur``."""

from __future__ import annotations

import argparse
from collections.abc import Sequence

from minuteur import __version__
from minuteur.app import i18n
from minuteur.ui.gui import run_gui


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="minuteur",
        description=i18n.tr("cli.description"),
    )
    parser.add_argument("--version", action="version", version=f"minuteur {__version__}")
    parser.add_argument("--dry-run", action="store_true", help=i18n.tr("cli.help.dry_run"))
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return run_gui(force_dry_run=args.dry_run)


if __name__ == "__main__":
    raise SystemExit(main())
