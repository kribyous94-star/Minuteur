"""Fichiers de données, toujours dans un dossier temporaire."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from minuteur.storage.history import OUTPUT_LIMIT, History, HistoryEntry
from minuteur.storage.jsonfile import read_json, write_json
from minuteur.storage.paths import data_dir
from minuteur.storage.settings import Preset, Settings, SettingsStore, TimerRequest
from minuteur.storage.state import SavedTimer, StateStore
from minuteur.system.windows import WindowsBackend

NOW = datetime(2026, 1, 15, 12, 0, tzinfo=UTC)


def test_data_dir_override_and_default(tmp_path: Path) -> None:
    backend = WindowsBackend(env={"APPDATA": str(tmp_path)})
    assert data_dir(backend, {"MINUTEUR_HOME": "/ailleurs"}) == Path("/ailleurs")
    assert data_dir(backend, {}) == tmp_path / "Minuteur"
    assert data_dir().name == "home"  # MINUTEUR_HOME posé par la fixture


def test_write_is_atomic_and_leaves_no_temporary_file(tmp_path: Path) -> None:
    path = tmp_path / "a" / "x.json"
    write_json(path, {"k": "é"})
    write_json(path, {"k": "è"})
    assert read_json(path) == {"version": 1, "k": "è"}
    assert [item.name for item in path.parent.iterdir()] == ["x.json"]


def test_failed_write_keeps_previous_content(tmp_path: Path) -> None:
    path = tmp_path / "x.json"
    write_json(path, {"k": 1})
    with pytest.raises(TypeError):
        write_json(path, {"k": object()})
    assert read_json(path) == {"version": 1, "k": 1}
    assert len(list(tmp_path.iterdir())) == 1


@pytest.mark.parametrize("content", ["{oups", "[1]", '{"version": 99}', "\udcff"])
def test_corrupt_file_is_set_aside(
    tmp_path: Path, content: str, caplog: pytest.LogCaptureFixture
) -> None:
    path = tmp_path / "settings.json"
    path.write_bytes(content.encode("utf-8", errors="surrogateescape"))
    assert SettingsStore(tmp_path).load() == Settings()
    assert not path.exists()
    assert (tmp_path / "settings.json.corrompu").exists()
    assert "illisible" in caplog.text


def test_settings_round_trip(tmp_path: Path) -> None:
    store = SettingsStore(tmp_path)
    assert store.load() == Settings()
    request = TimerRequest("1h", {"id": "shutdown"}, True)
    settings = Settings(0, (120,), False, "dark", (Preset("Nuit", request),), request)
    store.save(settings)
    assert store.load() == settings
    store.save(Settings())
    assert store.load() == Settings()


def test_invalid_setting_falls_back_alone(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    write_json(
        tmp_path / "settings.json",
        {
            "grace_seconds": True,
            "warning_seconds": [0],
            "sound": False,
            "theme": "rose",
            "presets": [{"name": 3}, {"name": "ok", "spec": "1h", "action": {}, "dry_run": False}],
            "last": "hier",
        },
    )
    settings = SettingsStore(tmp_path).load()
    assert settings.sound is False
    assert (settings.grace_seconds, settings.warning_seconds) == (30, (300, 60))
    assert settings.theme == "light"
    assert [preset.name for preset in settings.presets] == ["ok"]
    assert settings.last is None
    assert "invalide" in caplog.text and "ignoré" in caplog.text


def test_presets_of_wrong_type(tmp_path: Path) -> None:
    write_json(tmp_path / "settings.json", {"presets": "aucun"})
    assert SettingsStore(tmp_path).load().presets == ()


def saved(**changes) -> SavedTimer:
    values = {
        "state": "running",
        "deadline": NOW + timedelta(hours=1),
        "remaining_seconds": 3600.0,
        "action": {"id": "shutdown"},
        "dry_run": False,
        "started_at": NOW,
    }
    return SavedTimer(**{**values, **changes})


@pytest.mark.parametrize("timer", [saved(), saved(state="paused", deadline=None, dry_run=True)])
def test_state_round_trip(tmp_path: Path, timer: SavedTimer) -> None:
    store = StateStore(tmp_path)
    assert store.load() is None
    store.save(timer)
    assert store.load() == timer
    store.clear()
    store.clear()
    assert store.load() is None


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("state", "fired"),
        ("deadline", None),
        ("deadline", "2026-01-01T00:00:00"),
        ("deadline", 3),
        ("remaining_seconds", -1),
        ("remaining_seconds", "NaN"),
        ("remaining_seconds", 1e30),
        ("action", "shutdown"),
        ("started_at", "hier"),
    ],
)
def test_incoherent_state_is_set_aside(tmp_path: Path, field: str, value: object) -> None:
    store = StateStore(tmp_path)
    store.save(saved())
    data = json.loads(store.path.read_text(encoding="utf-8"))
    data[field] = value
    store.path.write_text(json.dumps(data), encoding="utf-8")
    assert store.load() is None
    assert not store.path.exists()


@pytest.mark.parametrize("value", [None, "false", 0])
def test_doubtful_dry_run_means_simulation(tmp_path: Path, value: object) -> None:
    store = StateStore(tmp_path)
    store.save(saved())
    data = json.loads(store.path.read_text(encoding="utf-8"))
    data["dry_run"] = value
    store.path.write_text(json.dumps(data), encoding="utf-8")
    loaded = store.load()
    assert loaded is not None and loaded.dry_run is True


def entry(**changes) -> HistoryEntry:
    values = {
        "started_at": NOW,
        "ended_at": NOW + timedelta(seconds=10),
        "action": {"id": "notify"},
        "outcome": "executed",
    }
    return HistoryEntry(**{**values, **changes})


def test_history_appends_in_order(tmp_path: Path) -> None:
    history = History(tmp_path / "neuf")
    assert history.read() == []
    first = entry(returncode=0, output="été")
    second = entry(outcome="cancelled", dry_run=True)
    history.append(first)
    history.append(second)
    assert history.read() == [first, second]


def test_history_truncates_output(tmp_path: Path) -> None:
    history = History(tmp_path)
    history.append(entry(output="a" * 5000 + "FIN"))
    output = history.read()[0].output
    assert len(output) == OUTPUT_LIMIT and output.endswith("FIN")


def test_history_survives_broken_lines(tmp_path: Path) -> None:
    history = History(tmp_path)
    history.append(entry())
    with history.path.open("a", encoding="utf-8") as stream:
        stream.write('{"outcome": "autre", "action": {}}\n{"coupé')
    history.append(entry(outcome="failed"))
    assert [item.outcome for item in history.read()] == ["executed", "failed"]
