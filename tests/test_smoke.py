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


def test_main_returns_zero() -> None:
    assert main([]) == 0
