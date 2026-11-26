from dikte.cevir import run_translation
from dikte.config import Settings
from dikte.translate import TranslateError


def _fn(result):
    calls = []

    def fn(text, settings, target):
        calls.append((text, target))
        if isinstance(result, Exception):
            raise result
        return result
    fn.calls = calls
    return fn


def test_empty_text_not_sent():
    fn = _fn("x")
    assert run_translation("  \n ", "en", Settings(), fn) == (False, "Çevrilecek metin boş")
    assert fn.calls == []


def test_unknown_target():
    ok, msg = run_translation("merhaba", "auto", Settings(), _fn("x"))
    assert not ok and "dil" in msg


def test_success_strips_input():
    fn = _fn("hello")
    assert run_translation(" merhaba \n", "en", Settings(), fn) == (True, "hello")
    assert fn.calls == [("merhaba", "en")]


def test_translate_error():
    ok, msg = run_translation("a", "en", Settings(), _fn(TranslateError("API anahtarı boş")))
    assert (ok, msg) == (False, "API anahtarı boş")


def test_unexpected_exception():
    ok, msg = run_translation("a", "en", Settings(), _fn(RuntimeError("patladı")))
    assert not ok and "patladı" in msg
