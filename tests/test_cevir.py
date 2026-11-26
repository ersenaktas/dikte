import queue

from dikte import cevir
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


def test_deliver_without_window_returns_false():
    assert cevir._inbox is None
    assert cevir.deliver_to_open_window("x") is False


def test_deliver_to_open_window_puts_in_queue():
    q = queue.Queue()
    cevir._inbox = q
    try:
        assert cevir.deliver_to_open_window("merhaba") is True
        assert cevir.deliver_to_open_window(None) is True
    finally:
        cevir._inbox = None
    assert q.qsize() == 2


def test_drain_inbox_takes_latest_nonblank_and_ignores_raise_only():
    q = queue.Queue()
    assert cevir.drain_inbox(q) == (False, None)
    for item in ("bir", None, "  ", "iki", None):
        q.put(item)
    assert cevir.drain_inbox(q) == (True, "iki")
    q.put(None)
    assert cevir.drain_inbox(q) == (True, None)


def test_bring_to_front_call_order():
    calls = []

    class Root:
        def deiconify(self): calls.append("deiconify")
        def attributes(self, k, v): calls.append((k, v))
        def lift(self): calls.append("lift")
        def focus_force(self): calls.append("focus_force")
        def after(self, ms, fn):
            calls.append(("after", ms))
            fn()

    cevir.bring_to_front(Root())
    assert calls == ["deiconify", ("-topmost", True), "lift", "focus_force",
                     ("after", 300), ("-topmost", False)]


def test_default_target_is_turkish_and_valid_choice():
    from dikte.ayarlar import choice_to_code, code_to_choice, language_choices
    from dikte.cevir import DEFAULT_TARGET
    assert DEFAULT_TARGET == "tr"
    assert code_to_choice(DEFAULT_TARGET) in language_choices()
    assert choice_to_code(code_to_choice(DEFAULT_TARGET)) == "tr"
