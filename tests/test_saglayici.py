import pytest

from dikte import saglayici as sg
from dikte.config import Settings


def test_preset_table():
    assert sg.PRESET_ORDER == ["offline", "groq", "openai", "ollama", "lmstudio", "custom"]
    assert set(sg.PRESETS) == set(sg.PRESET_ORDER)
    g = sg.PRESETS["groq"]
    assert (g.kind, g.base_url, g.default_model, g.needs_key, g.key_help_url, g.i18n_key) == (
        "api", "https://api.groq.com/openai/v1", "qwen/qwen3.8-27b", True,
        "https://console.groq.com/keys", "provider.groq")
    o = sg.PRESETS["openai"]
    assert (o.base_url, o.default_model, o.key_help_url) == (
        "https://api.openai.com/v1", "gpt-4o-mini", "https://platform.openai.com/api-keys")
    assert sg.PRESETS["ollama"].base_url == "http://127.0.0.1:11434/v1"
    assert sg.PRESETS["lmstudio"].base_url == "http://127.0.0.1:1234/v1"
    assert sg.PRESETS["ollama"].kind == sg.PRESETS["lmstudio"].kind == "local"
    assert not sg.PRESETS["offline"].needs_key and sg.PRESETS["offline"].kind == "offline"
    assert sg.PRESETS["custom"].key == "custom"
    with pytest.raises(Exception):
        g.key = "x"


@pytest.mark.parametrize("url,provider,expected", [
    ("https://api.groq.com/openai/v1/", "api", "groq"),
    ("HTTPS://API.OPENAI.COM/V1", "api", "openai"),
    ("http://localhost:11434/v1", "local", "ollama"),
    ("http://localhost:1234/v1/", "local", "lmstudio"),
    ("http://127.0.0.1:1235/v1", "local", "lmstudio"),
    ("https://example.com/v1", "api", "custom"),
    ("", "api", "custom"),
    ("https://api.openai.com/v1", "offline", "offline"),
])
def test_match_preset(url, provider, expected):
    assert sg.match_preset(url, provider) == expected


def test_preset_settings_api():
    assert sg.preset_settings("groq") == {
        "translate_provider": "api", "translate_base_url": "https://api.groq.com/openai/v1",
        "translate_model": "qwen/qwen3.8-27b"}
    assert sg.preset_settings("openai", "gpt-4o")["translate_model"] == "gpt-4o"


def test_preset_settings_local_and_offline():
    assert sg.preset_settings("ollama", "qwen3:8b") == {
        "local_base_url": "http://127.0.0.1:11434/v1", "local_model": "qwen3:8b",
        "translate_provider": "local"}
    assert sg.preset_settings("lmstudio", primary=False) == {
        "local_base_url": "http://127.0.0.1:1234/v1", "local_model": ""}
    assert sg.preset_settings("lmstudio", base_url="http://127.0.0.1:1235/v1")[
        "local_base_url"].endswith(":1235/v1")
    assert sg.preset_settings("offline") == {"translate_provider": "offline"}


def test_apply_preset_keeps_api_key():
    s = Settings(translate_api_key="secret")
    sg.apply_preset(s, "ollama", model="m")
    assert (s.translate_provider, s.local_model) == ("local", "m")
    sg.apply_preset(s, "groq")
    sg.apply_preset(s, "offline")
    assert s.translate_api_key == "secret"
    assert s.translate_provider == "offline"
    assert s.translate_base_url == "https://api.groq.com/openai/v1"


def _fake(table):
    def http_get(url, timeout):
        v = table.get(url)
        if isinstance(v, Exception):
            raise v
        return v if v is not None else (404, None)
    return http_get


def _models(*ids):
    return 200, {"data": [{"id": i} for i in ids]}


OLL = "http://127.0.0.1:11434/v1/models"
LMS = "http://127.0.0.1:1234/v1/models"
LMS2 = "http://127.0.0.1:1235/v1/models"


def test_detect_ollama_only():
    out = sg.detect_local_servers(_fake({OLL: _models("qwen3:8b")}))
    assert out == [sg.DetectedServer("ollama", "http://127.0.0.1:11434/v1", ["qwen3:8b"])]


def test_detect_both_and_embedding_filter():
    out = sg.detect_local_servers(_fake({
        OLL: _models("llama3", "nomic-embed-text"),
        LMS: _models("gemma-3", "text-embedding-bge", "foo-Embedding")}))
    assert [d.preset_key for d in out] == ["ollama", "lmstudio"]
    assert out[0].models == ["llama3"]
    assert out[1].models == ["gemma-3"]


def test_detect_alt_port():
    out = sg.detect_local_servers(_fake({LMS2: _models("aya")}))
    assert out == [sg.DetectedServer("lmstudio", "http://127.0.0.1:1235/v1", ["aya"])]


def test_detect_errors_ignored():
    out = sg.detect_local_servers(_fake({
        OLL: TimeoutError("t"), LMS: ConnectionError("c"),
        LMS2: (200, {"models": []})}))
    assert out == []
    assert sg.detect_local_servers(_fake({OLL: (200, None), LMS: (500, {"data": []}),
                                          LMS2: (200, {"data": "x"})})) == []
    assert sg.detect_local_servers(_fake({OLL: (200, {"data": [1, {"id": 5}, {"id": "ok"}]})}))[
        0].models == ["ok"]


def test_pick_default_model():
    assert sg.pick_default_model("ollama", []) == ""
    assert sg.pick_default_model("ollama", ["zzz", "mistral-7b", "qwen3"]) == "qwen3"
    assert sg.pick_default_model("lmstudio", ["zzz", "yyy"]) == "zzz"
    assert sg.pick_default_model("lmstudio", ["a", "my-translate-x"]) == "my-translate-x"
