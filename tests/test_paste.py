from dikte.paste import copy_only, paste_text


def test_paste_sets_clipboard_then_sends_ctrl_v():
    calls = []
    res = paste_text("merhaba", target_window=7,
                     copy_fn=lambda t: calls.append(("copy", t)),
                     send_fn=lambda *a: calls.append(("send", a)),
                     window_fn=lambda: 7)
    assert res == "pasted"
    assert calls == [("copy", "merhaba"), ("send", ("ctrl+v",))]


def test_focus_changed_copies_but_does_not_paste():
    calls = []
    res = paste_text("x", target_window=7,
                     copy_fn=lambda t: calls.append("copy"),
                     send_fn=lambda *a: calls.append("send"),
                     window_fn=lambda: 99)
    assert res == "focus_changed"
    assert calls == ["copy"]


def test_send_failure_keeps_clipboard_and_returns_failed():
    calls = []

    def boom(*a):
        raise RuntimeError("pencere yok")

    res = paste_text("x", copy_fn=lambda t: calls.append("copy"), send_fn=boom,
                     window_fn=lambda: 1)
    assert res == "failed"
    assert calls == ["copy"]


def test_copy_only_never_sends():
    sent = []
    ok = copy_only("ham metin", copy_fn=lambda t: sent.append(t))
    assert ok is True and sent == ["ham metin"]
