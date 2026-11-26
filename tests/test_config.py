import json
from pathlib import Path

from dikte.config import DEFAULT_SETTINGS_PATH, load_settings, save_settings


def test_load_settings_defaults_when_file_missing(tmp_path):
    s = load_settings(tmp_path / "yok.json")
    assert s.hotkeys == {"dictate": "f8", "tr_to_en": "f9", "en_to_tr": "f10"}
    assert s.asr_model == "medium"
    assert s.asr_device == "auto"
    assert s.min_record_ms == 400
    assert s.max_record_s == 600
    assert s.translate_provider == "api"
    assert s.fallback_to_local is True
    assert s.language_auto is True
    assert s.load_error is None


def test_load_settings_reads_file_and_fills_missing_keys(tmp_path):
    f = tmp_path / "s.json"
    f.write_text(json.dumps({"hotkeys": {"dictate": "f7"}}), encoding="utf-8")
    s = load_settings(f)
    assert s.hotkeys["dictate"] == "f7"
    assert s.hotkeys["tr_to_en"] == "f9"


def test_output_dir_is_path_even_when_string_in_json(tmp_path):
    f = tmp_path / "s.json"
    f.write_text(json.dumps({"output_dir": "kayitlar"}), encoding="utf-8")
    s = load_settings(f)
    assert isinstance(s.output_dir, Path)


def test_corrupt_file_falls_back_to_defaults(tmp_path):
    f = tmp_path / "s.json"
    f.write_text("{bozuk", encoding="utf-8")
    s = load_settings(f)
    assert s.asr_model == "medium"
    assert s.load_error


def test_api_key_falls_back_to_env(monkeypatch, tmp_path):
    monkeypatch.setenv("DIKTE_API_KEY", "gizli")
    s = load_settings(tmp_path / "yok.json")
    assert s.translate_api_key == "gizli"


def test_save_and_reload_roundtrip(tmp_path):
    f = tmp_path / "s.json"
    s = load_settings(f)
    s.hotkeys["dictate"] = "f6"
    save_settings(s, f)
    assert load_settings(f).hotkeys["dictate"] == "f6"


def test_default_path_is_next_to_package():
    assert DEFAULT_SETTINGS_PATH.name == "settings.json"
    assert DEFAULT_SETTINGS_PATH.parent.name == "dikte"
