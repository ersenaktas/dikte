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
