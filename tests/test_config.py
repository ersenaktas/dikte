import json
from pathlib import Path

from dikte.config import DEFAULT_SETTINGS_PATH, load_settings, save_settings


def test_load_settings_defaults_when_file_missing(tmp_path):
    s = load_settings(tmp_path / "yok.json")
    assert s.hotkeys == {"dictate": "f8", "tr_to_en": "f9", "en_to_tr": "f10", "translate_window": "f7",
                         "read_aloud": "f12"}
    assert s.read_speed == "normal"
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


def test_language_defaults(tmp_path):
    s = load_settings(tmp_path / "yok.json")
    assert s.dictate_languages == ["tr", "en"]
    assert s.translate_modes == {"tr_to_en": ["tr", "en"], "en_to_tr": ["en", "tr"]}


def test_languages_dict_has_expected_entries():
    from dikte.config import LANGUAGES
    assert len(LANGUAGES) == 15
    assert LANGUAGES["tr"] == "Türkçe" and LANGUAGES["az"] == "Azerbaycanca"


def test_language_settings_roundtrip(tmp_path):
    f = tmp_path / "s.json"
    s = load_settings(f)
    s.dictate_languages = ["de", "tr"]
    s.translate_modes = {"tr_to_en": ["tr", "de"], "en_to_tr": ["fr", "tr"]}
    save_settings(s, f)
    s2 = load_settings(f)
    assert s2.dictate_languages == ["de", "tr"]
    assert s2.translate_modes["tr_to_en"] == ["tr", "de"]
    assert s2.translate_modes["en_to_tr"] == ["fr", "tr"]


def test_invalid_language_codes_fall_back_silently(tmp_path):
    f = tmp_path / "s.json"
    f.write_text(json.dumps({
        "dictate_languages": ["xx", "DE", "de"],
        "translate_modes": {"tr_to_en": ["tr", "tr"], "en_to_tr": ["zz", "tr"]},
    }), encoding="utf-8")
    s = load_settings(f)
    assert s.dictate_languages == ["de"]  # geçersiz atılır, tekrar silinir, büyük harf düzelir
    assert s.translate_modes == {"tr_to_en": ["tr", "en"], "en_to_tr": ["en", "tr"]}
    assert s.load_error is None


def test_garbage_language_types_fall_back(tmp_path):
    f = tmp_path / "s.json"
    f.write_text(json.dumps({"dictate_languages": "tr", "translate_modes": [1]}), encoding="utf-8")
    s = load_settings(f)
    assert s.dictate_languages == ["tr", "en"]
    assert s.translate_modes["tr_to_en"] == ["tr", "en"]


def test_missing_mode_filled_with_default(tmp_path):
    f = tmp_path / "s.json"
    f.write_text(json.dumps({"translate_modes": {"tr_to_en": ["tr", "de"]}}), encoding="utf-8")
    s = load_settings(f)
    assert s.translate_modes["tr_to_en"] == ["tr", "de"]
    assert s.translate_modes["en_to_tr"] == ["en", "tr"]


def test_auto_dictate_and_source_normalization():
    from dikte.config import normalize_dictate_languages as nd, normalize_translate_modes as nm
    assert nd(["auto"]) == ["auto"]
    assert nd([" AUTO "]) == ["auto"]
    assert nd(["auto", "tr"]) == ["tr", "en"]  # karışık geçersiz → varsayılan
    modes = nm({"tr_to_en": ["auto", "en"], "en_to_tr": ["en", "auto"]})
    assert modes["tr_to_en"] == ["auto", "en"]          # auto kaynak geçerli
    assert modes["en_to_tr"] == ["en", "tr"]            # auto hedef geçersiz → varsayılan
    assert nm({"tr_to_en": ["auto", "auto"]})["tr_to_en"] == ["tr", "en"]


def test_selection_languages_default_roundtrip_and_invalid(tmp_path):
    from dikte.config import normalize_selection_languages as nsl
    assert load_settings(tmp_path / "yok.json").selection_languages == ["tr", "en"]
    s = load_settings(tmp_path / "yok.json")
    s.selection_languages = ["de", "tr"]
    save_settings(s, tmp_path / "s.json")
    assert load_settings(tmp_path / "s.json").selection_languages == ["de", "tr"]
    for bad in (["tr", "tr"], ["auto", "en"], ["tr"], "tr,en", ["zz", "en"], [1, 2], None):
        assert nsl(bad) == ["tr", "en"]
    assert nsl([" DE ", "En"]) == ["de", "en"]


def test_offline_settings_defaults_and_normalize(tmp_path):
    from dikte.config import normalize_translate_provider
    s = load_settings(tmp_path / "yok.json")
    assert s.offline_fallback is True and s.translate_provider == "api"
    for value, expected in (("offline", "offline"), (" LOCAL ", "local"), ("api", "api"),
                            ("bilinmeyen", "api"), (None, "api"), (3, "api")):
        assert normalize_translate_provider(value) == expected
    f = tmp_path / "s.json"
    f.write_text(json.dumps({"translate_provider": "offline", "offline_fallback": False}),
                 encoding="utf-8")
    s = load_settings(f)
    assert s.translate_provider == "offline" and s.offline_fallback is False
    f.write_text(json.dumps({"translate_provider": "xyz", "offline_fallback": "evet"}),
                 encoding="utf-8")
    s = load_settings(f)
    assert s.translate_provider == "api" and s.offline_fallback is True


def test_example_settings_has_offline_keys():
    example = json.loads((Path(DEFAULT_SETTINGS_PATH).parent / "settings.example.json")
                         .read_text(encoding="utf-8"))
    assert example["offline_fallback"] is True
    assert example["translate_provider"] in ("api", "local", "offline")
