"""Construit les exécutables autonomes avec PyInstaller, pour l'OS sur lequel on le lance.

Usage : ``python tools/build.py`` (après ``pip install -e ".[build]"``).

Windows produit ``minuteur.exe`` (graphique, sans console) et ``minuteur-cli.exe`` (ligne de
commande) ; Linux produit un unique ``minuteur``. Résultat dans ``dist/<système>/``.
"""

from __future__ import annotations

import argparse
import importlib.util
import sys
from collections.abc import Sequence
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENTRY = ROOT / "tools" / "entry.py"


def targets(platform: str, cli_only: bool) -> list[tuple[str, list[str]]]:
    """Exécutables à produire : nom et options propres à chacun."""
    if cli_only:
        name = "minuteur-cli" if platform == "win32" else "minuteur"
        return [(name, ["--console", "--exclude-module", "tkinter"])]
    if platform == "win32":
        return [("minuteur", ["--windowed"]), ("minuteur-cli", ["--console"])]
    return [("minuteur", ["--console"])]


def arguments(name: str, options: Sequence[str], platform: str) -> list[str]:
    system = "windows" if platform == "win32" else "linux"
    return [
        str(ENTRY),
        "--name",
        name,
        "--onefile",
        "--noconfirm",
        "--clean",
        "--paths",
        str(ROOT / "src"),
        "--distpath",
        str(ROOT / "dist" / system),
        "--workpath",
        str(ROOT / "build" / system / name),
        "--specpath",
        str(ROOT / "build" / system),
        *options,
    ]


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Construit les exécutables de Minuteur.")
    parser.add_argument("--cli-only", action="store_true", help="sans interface graphique")
    args = parser.parse_args(argv)
    if not args.cli_only and importlib.util.find_spec("tkinter") is None:
        print(
            "Tkinter est absent : installez-le (Ubuntu : sudo apt install python3-tk)"
            " ou ajoutez --cli-only.",
            file=sys.stderr,
        )
        return 1
    try:
        from PyInstaller.__main__ import run
    except ImportError:
        print('PyInstaller est absent : pip install -e ".[build]"', file=sys.stderr)
        return 1
    for name, options in targets(sys.platform, args.cli_only):
        run(arguments(name, options, sys.platform))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
