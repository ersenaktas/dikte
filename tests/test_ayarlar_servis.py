import json

import pytest

from dikte import ayarlar as a
from dikte.config import Settings, load_settings
from dikte.saglayici import PRESET_ORDER, DetectedServer


@pytest.mark.parametrize("kw,expected", [
    (dict(), "openai"),  # varsayılan ayarlar
    (dict(translate_base_url="https://api.groq.com/openai/v1"), "groq"),
    (dict(translate_provider="offline"), "offline"),
    (dict(translate_provider="local", local_base_url="http://localhost:11434/v1"), "ollama"),
    (dict(translate_provider="local", local_base_url="http://127.0.0.1:1235/v1"), "lmstudio"),
    (dict(translate_provider="local", local_base_url="http://192.168.1.5:1234/v1"), "custom"),
    (dict(translate_provider="local", local_base_url="https://api.openai.com/v1"), "custom"),
    (dict(translate_base_url="https://example.com/v1"), "custom"),
    (dict(translate_base_url="http://127.0.0.1:11434/v1"), "custom"),  # API ama yerel adres
])
def test_initial_preset(kw, expected):
    assert a.initial_preset(Settings(**kw)) == expected


def test_custom_provider_keeps_local_only_for_loaded_custom():
    s = Settings(translate_provider="local", local_base_url="http://10.0.0.2:1234/v1")
    assert a.custom_provider_for(s, "custom") == "local"
    assert a.custom_provider_for(Settings(), "custom") == "api"
    assert a.custom_provider_for(s, "ollama") == "api"  # sonradan "Özel"e geçilirse API


def test_preset_view_visibility():
    v = {k: a.preset_view(k) for k in PRESET_ORDER}
    assert [k for k in PRESET_ORDER if v[k]["key_box"]] == ["groq", "openai", "custom"]
    assert v["groq"]["key_help"] == "https://console.groq.com/keys" and v["groq"]["free_note"]
    assert v["openai"]["key_help"] and not v["openai"]["free_note"]
    assert v["custom"]["key_help"] is None
    assert [k for k in PRESET_ORDER if v[k]["local"]] == ["ollama", "lmstudio"]
    assert [k for k in PRESET_ORDER if v[k]["offline_focus"]] == ["offline"]
    assert [k for k in PRESET_ORDER if v[k]["advanced_open"]] == ["custom"]
    assert [k for k in PRESET_ORDER if v[k]["adv_api"]] == ["custom"]
    assert not v["offline"]["has_advanced"] and v["ollama"]["has_advanced"]
    assert [k for k in PRESET_ORDER if v[k]["adv_fallback"]] == ["groq", "openai", "custom"]


def test_preset_labels_come_from_language_pack():
    labels = a.preset_labels()
    assert list(labels) == PRESET_ORDER
    assert labels["offline"].startswith("Çevrimdışı") and labels["custom"].startswith("Özel")
    from dikte.i18n import set_language
    set_language("en")
    assert a.preset_labels()["offline"].startswith("Offline")


ORIG = {"translate_base_url": "https://api.openai.com/v1", "translate_model": "gpt-4o",
        "local_base_url": "http://127.0.0.1:1234/v1", "local_model": "eski",
        "fallback_to_local": False}


def test_fields_for_preset_restores_file_values_for_initial_service():
    assert a.fields_for_preset("openai", "openai", ORIG) == ORIG  # gpt-4o sıfırlanmaz


def test_fields_for_preset_api_fills_address_and_default_model():
    assert a.fields_for_preset("groq", "openai", ORIG) == {
        "translate_base_url": "https://api.groq.com/openai/v1",
        "translate_model": "qwen/qwen3.8-27b"}


def test_fields_for_preset_custom_and_offline_touch_nothing():
    assert a.fields_for_preset("custom", "openai", ORIG) == {}
    assert a.fields_for_preset("offline", "openai", ORIG) == {}


def test_fields_for_preset_local_uses_detection():
    srv = DetectedServer("lmstudio", "http://127.0.0.1:1235/v1", ["zzz", "gemma-3"])
    assert a.fields_for_preset("lmstudio", "openai", ORIG, srv) == {
        "local_base_url": "http://127.0.0.1:1235/v1", "local_model": "gemma-3"}
    assert a.fields_for_preset("ollama", "openai", ORIG) == {
        "local_base_url": "http://127.0.0.1:11434/v1", "local_model": ""}


def test_save_values_sets_provider_and_never_contains_key():
    fields = dict(ORIG)
    assert a.save_values("groq", fields)["translate_provider"] == "api"
    assert a.save_values("ollama", fields)["translate_provider"] == "local"
    assert a.save_values("offline", fields)["translate_provider"] == "offline"
    assert a.save_values("custom", fields, "local")["translate_provider"] == "local"
    for key in PRESET_ORDER:
        out = a.save_values(key, fields)
        assert "translate_api_key" not in out
        assert {k: out[k] for k in ORIG} == ORIG  # alanlar korunur (dosyadaki elle girilenler)


def test_api_key_is_never_lost():
    assert a.key_to_save("", "sk-eski") == "sk-eski"
    assert a.key_to_save("   ", "sk-eski") == "sk-eski"
    assert a.key_to_save(" sk-yeni ", "sk-eski") == "sk-yeni"
    assert a.key_to_save("", "") == ""
    # ortam değişkeninden gelen anahtar dosyaya yazılmasın diye kutuda boş görünür
    assert a.shown_api_key("env", "env") == ""
    assert a.shown_api_key("dosya", "env") == "dosya"
    assert a.shown_api_key("dosya", "") == "dosya"


def test_pick_server_prefers_current_address():
    s1 = DetectedServer("lmstudio", "http://127.0.0.1:1234/v1", ["a"])
    s2 = DetectedServer("lmstudio", "http://127.0.0.1:1235/v1", ["b"])
    oll = DetectedServer("ollama", "http://127.0.0.1:11434/v1", [])
    assert a.pick_server("lmstudio", [oll, s1, s2]) is s1
    assert a.pick_server("lmstudio", [s1, s2], "http://localhost:1235/v1/") is s2
    assert a.pick_server("ollama", [s1]) is None


def test_model_choices_and_default():
    assert a.model_choices(["a", "b"], "eski") == ["a", "b", "eski"]
    assert a.model_choices(["a", "b"], "a") == ["a", "b"]
    assert a.model_choices([], "") == []
    assert a.default_local_model("ollama", ["zzz", "qwen3:8b"], "") == "qwen3:8b"
    assert a.default_local_model("ollama", ["zzz", "qwen3:8b"], "benim") == "benim"


def test_detect_message():
    srv = DetectedServer("ollama", "u", ["a", "b"])
    assert a.detect_message("ollama", None, False) == "Algılanıyor…"
    assert a.detect_message("ollama", srv, True) == "Bulundu: 2 model"
    assert "Ollama" in a.detect_message("ollama", None, True)
    assert "LM Studio" in a.detect_message("lmstudio", None, True)
    assert "model" in a.detect_message("ollama", DetectedServer("ollama", "u", []), True)


def test_old_settings_file_roundtrip_keeps_everything(tmp_path):
    """Eski biçim (servis alanı yok, elle adres/model) yüklenir; Özel olarak eşleşir ve
    kaydetme değerleri değiştirmez."""
    f = tmp_path / "settings.json"
    f.write_text(json.dumps({"translate_provider": "api",
                             "translate_base_url": "https://llm.example.org/v1",
                             "translate_model": "benim-model", "translate_api_key": "sk-x",
                             "fallback_to_local": True, "local_base_url": "http://127.0.0.1:1234/v1",
                             "local_model": "yerel"}), encoding="utf-8")
    s = load_settings(f)
    key = a.initial_preset(s)
    assert key == "custom"
    out = a.save_values(key, a.original_fields(s), a.custom_provider_for(s, key))
    assert out["translate_base_url"] == "https://llm.example.org/v1"
    assert out["translate_model"] == "benim-model" and out["translate_provider"] == "api"
    assert a.key_to_save(a.shown_api_key(s.translate_api_key, ""), "sk-x") == "sk-x"
