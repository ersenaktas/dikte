from dikte.cevir import auto_label, run_translation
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


def test_auto_target_uses_between_fn_with_selection_languages():
    calls = []

    def between(text, a, b, settings):
        calls.append((text, a, b))
        return "çıktı"

    fn = _fn("x")
    assert run_translation(" merhaba ", "auto", Settings(), fn, between) == (True, "çıktı")
    assert calls == [("merhaba", "tr", "en")] and fn.calls == []


def test_fixed_target_ignores_between_fn():
    between_calls = []
    fn = _fn("hello")
    result = run_translation("a", "de", Settings(), fn,
                             lambda *a: between_calls.append(a) or "?")
    assert result == (True, "hello") and fn.calls == [("a", "de")] and between_calls == []


def test_auto_label_from_selection_languages():
    s = Settings()
    assert auto_label(s) == "Otomatik (Türkçe ↔ İngilizce)"
    s.selection_languages = ["de", "fr"]
    assert auto_label(s) == "Otomatik (Almanca ↔ Fransızca)"
