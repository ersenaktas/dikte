import pytest

from dikte import translate as tr
from dikte.config import Settings


class FakeResp:
    def __init__(self, payload, status=200):
        self.status_code = status
        self._payload = payload

    def json(self):
        return self._payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


def _ok(content):
    return FakeResp({"choices": [{"message": {"content": content}}]})


def test_translate_returns_content(monkeypatch):
    seen = {}

    def fake_post(url, headers=None, json=None, timeout=None):
        seen.update({"url": url, "headers": headers, "json": json, "timeout": timeout})
        return _ok(" Hello world ")

    monkeypatch.setattr(tr.requests, "post", fake_post)
    out = tr.translate("Merhaba dünya", provider="api", base_url="http://x/v1",
                       api_key="k", model="m", target_lang="en")
    assert out == "Hello world"
    assert seen["url"] == "http://x/v1/chat/completions"
    assert seen["timeout"] == 20.0
    assert "translat" in seen["json"]["messages"][0]["content"].lower()
    assert "en" in seen["json"]["messages"][0]["content"]


def test_translate_empty_key_raises_for_api():
    with pytest.raises(tr.TranslateError):
        tr.translate("a", provider="api", base_url="http://x/v1", api_key="",
                     model="m", target_lang="en")


def test_translate_network_error_raises(monkeypatch):
    def boom(*a, **kw):
        raise OSError("baglanti yok")

    monkeypatch.setattr(tr.requests, "post", boom)
    with pytest.raises(tr.TranslateError):
        tr.translate("a", provider="local", base_url="http://127.0.0.1:1234/v1",
                     api_key="", model="m", target_lang="en")


def test_fallback_uses_local_when_api_fails(monkeypatch):
    urls = []

    def fake_post(url, headers=None, json=None, timeout=None):
        urls.append(url)
        if "openai" in url:
            raise OSError("api kapalı")
        return _ok("Hello")

    monkeypatch.setattr(tr.requests, "post", fake_post)
    s = Settings(translate_api_key="k")
    assert tr.translate_with_fallback("Merhaba", s, "en") == "Hello"
    assert len(urls) == 2 and "127.0.0.1" in urls[1]


def test_fallback_disabled_raises(monkeypatch):
    monkeypatch.setattr(tr.requests, "post", lambda *a, **kw: (_ for _ in ()).throw(OSError("x")))
    s = Settings(translate_api_key="k", fallback_to_local=False)
    with pytest.raises(tr.TranslateError):
        tr.translate_with_fallback("Merhaba", s, "en")


def test_fallback_both_fail_raises_first_error(monkeypatch):
    monkeypatch.setattr(tr.requests, "post", lambda *a, **kw: (_ for _ in ()).throw(OSError("x")))
    s = Settings(translate_api_key="")  # anahtar boş → birincil hata, yerel de düşer
    with pytest.raises(tr.TranslateError) as ei:
        tr.translate_with_fallback("Merhaba", s, "en")
    assert "anahtar" in str(ei.value).lower()


def test_translate_between_prompt_and_fallback(monkeypatch):
    bodies = []

    def fake_post(url, headers=None, json=None, timeout=None):
        bodies.append(json["messages"][0]["content"])
        if "openai" in url:
            raise OSError("api kapalı")
        return _ok("Hello")

    monkeypatch.setattr(tr.requests, "post", fake_post)
    s = Settings(translate_api_key="k")
    assert tr.translate_between("Merhaba", "tr", "en", s) == "Hello"
    assert len(bodies) == 2  # API → yerel yedek
    assert "(tr)" in bodies[0] and "(en)" in bodies[0] and "otherwise" in bodies[0]
    assert bodies[0] == bodies[1]


# --- Çevrimdışı adım: API → yerel → çevrimdışı ---------------------------------------

from dikte import offline_mt


def _all_http_fail(monkeypatch):
    urls = []

    def fake_post(url, headers=None, json=None, timeout=None):
        urls.append(url)
        raise OSError("bağlantı yok")

    monkeypatch.setattr(tr.requests, "post", fake_post)
    return urls


def _offline_ready(monkeypatch, result="Hello"):
    calls = []

    def fake_translate(text, source, target, candidates=None):
        calls.append((text, source, target))
        if isinstance(result, Exception):
            raise result
        return result

    monkeypatch.setattr(offline_mt, "is_available", lambda cache_dir=None: True)
    monkeypatch.setattr(offline_mt, "translate", fake_translate)
    return calls


def test_chain_api_then_local_then_offline(monkeypatch):
    urls = _all_http_fail(monkeypatch)
    calls = _offline_ready(monkeypatch)
    assert tr.translate_with_fallback("Merhaba", Settings(translate_api_key="k"), "en") == "Hello"
    assert len(urls) == 2 and "127.0.0.1" in urls[1]
    assert calls == [("Merhaba", "auto", "en")]


def test_chain_without_model_adds_download_hint(monkeypatch):
    _all_http_fail(monkeypatch)
    monkeypatch.setattr(offline_mt, "translate", lambda *a, **kw: pytest.fail("model yok"))
    with pytest.raises(tr.TranslateError) as ei:
        tr.translate_with_fallback("Merhaba", Settings(translate_api_key="k"), "en")
    msg = str(ei.value)
    assert "Ayarlar'dan modeli indirebilirsiniz" in msg and "yerel yedek" in msg
    assert ei.value.offline_missing and "Ayarlar" not in ei.value.detail


def test_offline_fallback_disabled_keeps_old_error(monkeypatch):
    _all_http_fail(monkeypatch)
    _offline_ready(monkeypatch)
    s = Settings(translate_api_key="k", offline_fallback=False)
    with pytest.raises(tr.TranslateError) as ei:
        tr.translate_with_fallback("Merhaba", s, "en")
    assert "Ayarlar" not in str(ei.value) and not ei.value.offline_missing


def test_offline_failure_reports_all_errors(monkeypatch):
    _all_http_fail(monkeypatch)
    _offline_ready(monkeypatch, offline_mt.OfflineTranslateError("dil algılanamadı"))
    with pytest.raises(tr.TranslateError) as ei:
        tr.translate_with_fallback("Merhaba", Settings(translate_api_key="k"), "en")
    msg = str(ei.value)
    assert "yerel yedek" in msg and "çevrimdışı yedek" in msg and "dil algılanamadı" in msg


def test_local_provider_falls_through_to_offline(monkeypatch):
    urls = _all_http_fail(monkeypatch)
    _offline_ready(monkeypatch)
    assert tr.translate_with_fallback("Merhaba", Settings(translate_provider="local"), "en") == "Hello"
    assert len(urls) == 1 and "127.0.0.1" in urls[0]


def test_offline_provider_only_uses_offline(monkeypatch):
    urls = _all_http_fail(monkeypatch)
    calls = _offline_ready(monkeypatch, "Merhaba")
    s = Settings(translate_provider="offline", offline_fallback=False)
    assert tr.translate_with_fallback("Hello", s, "tr") == "Merhaba"
    assert urls == [] and calls == [("Hello", "auto", "tr")]


def test_offline_provider_without_model(monkeypatch):
    urls = _all_http_fail(monkeypatch)
    with pytest.raises(tr.TranslateError) as ei:
        tr.translate_with_fallback("Hello", Settings(translate_provider="offline"), "tr")
    assert urls == [] and ei.value.offline_missing
    assert "indirilmedi" in str(ei.value) and "Ayarlar" in str(ei.value)


def test_between_direction():
    assert tr.between_direction("tr", "tr", "en") == ("tr", "en")
    assert tr.between_direction("en", "tr", "en") == ("en", "tr")
    assert tr.between_direction(None, "tr", "en") == ("en", "tr")  # algılanamadı → B→A


def test_translate_between_offline_uses_pair_candidates(monkeypatch):
    _all_http_fail(monkeypatch)
    calls = _offline_ready(monkeypatch, "Merhaba")
    seen = {}

    def fake_detect(text, candidates=None):
        seen["candidates"] = candidates
        return "en"

    monkeypatch.setattr(offline_mt, "detect_language", fake_detect)
    assert tr.translate_between("Hello", "tr", "en", Settings(translate_api_key="k")) == "Merhaba"
    assert seen["candidates"] == ["tr", "en"]
    assert calls == [("Hello", "en", "tr")]
