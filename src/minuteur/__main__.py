"""Point d'entrée : ``python -m minuteur`` ou commande ``minuteur``."""

from __future__ import annotations

import argparse
from collections.abc import Sequence

from minuteur import __version__


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="minuteur",
        description="Minuteur qui exécute une action à l'échéance s'il n'est pas annulé.",
    )
    parser.add_argument("--version", action="version", version=f"minuteur {__version__}")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    build_parser().parse_args(argv)
    print("Minuteur est en cours de développement : voir docs/ROADMAP.md.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
