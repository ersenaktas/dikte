from unittest.mock import patch
from pathlib import Path

from dikte import __main__ as entry


def test_main_parses_settings_flag(tmp_path):
    captured = {}

    def fake_run(settings_path):
        captured["p"] = settings_path
        return 0

    with patch.object(entry, "_run", fake_run):
        rc = entry.main(["--settings", str(tmp_path / "s.json")])
    assert rc == 0
    assert captured["p"].name == "s.json"


def test_main_defaults_to_package_settings():
    captured = {}

    def fake_run(settings_path):
        captured["p"] = settings_path
        return 0

    with patch.object(entry, "_run", fake_run):
        assert entry.main([]) == 0
    assert captured["p"].name == "settings.json"
    assert captured["p"].parent.name == "dikte"  # çalışma dizininden bağımsız


def test_validate_hotkeys_rejects_duplicates():
    assert entry.validate_hotkeys({"dictate": "f8", "tr_to_en": "f8", "en_to_tr": "f10"}) is not None
    assert entry.validate_hotkeys({"dictate": "f8", "tr_to_en": "f9", "en_to_tr": "f10"}) is None
