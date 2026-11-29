"""Vérifie que le paquet s'installe et que le point d'entrée répond."""

import pytest

import minuteur
from minuteur.__main__ import main


def test_version_is_defined() -> None:
    assert minuteur.__version__


def test_version_flag(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        main(["--version"])
    assert exc.value.code == 0
    assert minuteur.__version__ in capsys.readouterr().out


@pytest.mark.parametrize(("argv", "dry_run"), [([], False), (["--dry-run"], True)])
def test_no_subcommand_opens_the_gui(
    monkeypatch: pytest.MonkeyPatch, argv: list[str], dry_run: bool
) -> None:
    calls = []
    monkeypatch.setattr(
        "minuteur.__main__.run_gui", lambda force_dry_run: calls.append(force_dry_run) or 0
    )
    assert main(argv) == 0
    assert calls == [dry_run]
