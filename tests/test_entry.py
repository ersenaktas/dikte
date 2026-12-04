from unittest.mock import patch
from pathlib import Path

from dikte import __main__ as entry


def test_main_parses_settings_flag(tmp_path):
    captured = {}

    def fake_run(settings_path):
        captured["p"] = settings_path
        return 0

    with patch.object(entry, "_run", fake_run):
        rc = entry.main(["--settings", str(tmp_path / "s.json")])
    assert rc == 0
    assert captured["p"].name == "s.json"


def test_main_defaults_to_package_settings():
    captured = {}

    def fake_run(settings_path):
        captured["p"] = settings_path
        return 0

    with patch.object(entry, "_run", fake_run):
        assert entry.main([]) == 0
    assert captured["p"].name == "settings.json"
    assert captured["p"].parent.name == "dikte"  # çalışma dizininden bağımsız


def test_validate_hotkeys_rejects_duplicates():
    assert entry.validate_hotkeys({"dictate": "f8", "tr_to_en": "f8", "en_to_tr": "f10"}) is not None
    assert entry.validate_hotkeys({"dictate": "f8", "tr_to_en": "f9", "en_to_tr": "f10"}) is None


def test_validate_hotkeys_rejects_translate_window_duplicate():
    hk = {"dictate": "f8", "tr_to_en": "f9", "en_to_tr": "f10", "translate_window": "f9"}
    assert entry.validate_hotkeys(hk) is not None
    hk["translate_window"] = "f7"
    assert entry.validate_hotkeys(hk) is None


def _router():
    import threading
    calls = []
    ready = threading.Event()
    return calls, ready, dict(
        begin=lambda m: calls.append(("begin", m)),
        open_window=lambda text=None: calls.append(("open", text)),
        notify=lambda m: calls.append(("notify", m)))


def test_route_start_translate_window_opens_window_even_when_not_ready():
    calls, ready, kw = _router()
    entry.route_start("translate_window", ready, **kw)
    assert calls == [("open", None)]  # model yüklenmemiş, pipeline.begin yok


def test_route_start_recording_modes_go_to_pipeline():
    calls, ready, kw = _router()
    ready.set()
    for m in ("dictate", "tr_to_en", "en_to_tr"):
        entry.route_start(m, ready, **kw)
    assert calls == [("begin", "dictate"), ("begin", "tr_to_en"), ("begin", "en_to_tr")]


def test_route_start_recording_mode_waits_for_model():
    calls, ready, kw = _router()
    entry.route_start("dictate", ready, **kw)
    assert calls == [("notify", "Model yükleniyor, birazdan deneyin")]


def test_route_end_ignores_translate_window():
    ended = []
    entry.route_end("translate_window", ended.append)
    entry.route_end("dictate", ended.append)
    assert ended == ["dictate"]


def _selection_router(selection):
    calls, ready, kw = _router()

    def selection_fn():
        calls.append("selection")
        return selection

    kw["selection_fn"] = selection_fn
    kw["spawn"] = lambda fn: (calls.append("spawn"), fn())
    return calls, ready, kw


def test_translate_window_no_selection_opens_empty_window():
    calls, ready, kw = _selection_router(None)
    entry.route_start("translate_window", ready, **kw)  # model yüklenmemiş: yine de çalışır
    assert calls == ["spawn", "selection", ("open", None)]


def test_translate_window_with_selection_opens_window_with_text():
    calls, ready, kw = _selection_router("merhaba dünya")
    entry.route_start("translate_window", ready, **kw)
    assert calls == ["spawn", "selection", ("open", "merhaba dünya")]


def test_translate_window_selection_runs_off_hook_thread():
    calls, ready, kw = _selection_router("x")
    deferred = []
    kw["spawn"] = deferred.append  # çalıştırılmadı: kanca callback'i hemen döner
    entry.route_start("translate_window", ready, **kw)
    assert calls == [] and len(deferred) == 1
    deferred[0]()
    assert calls == ["selection", ("open", "x")]


def test_translate_window_selection_crash_notifies_and_does_not_open():
    calls, ready, kw = _selection_router(None)

    def boom():
        raise RuntimeError("x")

    kw["selection_fn"] = boom
    entry.route_start("translate_window", ready, **kw)
    assert ("notify", "Seçim alınamadı") in calls
    assert not any(isinstance(c, tuple) and c[0] == "open" for c in calls)


def test_translate_window_clipboard_restored_end_to_end():
    from dikte import secim
    from tests.test_secim import FakeEnv
    env = FakeEnv(clip="eski pano", selection="seçili")
    opened = []
    calls, ready, kw = _router()
    kw["open_window"] = opened.append
    kw["selection_fn"] = lambda: secim.capture_and_restore_selection(
        env.get, env.set, env.send, env.sleep, env.clock, lock=__import__("threading").Lock())
    kw["spawn"] = lambda fn: fn()
    entry.route_start("translate_window", ready, **kw)
    assert opened == ["seçili"] and env.clip == "eski pano"


# --- F12 seçili metni oku ---

class FakeReader:
    def __init__(self, busy=False, error=None):
        self._busy, self.error, self.calls = busy, error, []

    def busy(self):
        return self._busy

    def stop(self):
        self.calls.append("stop")

    def read_text(self, text):
        self.calls.append(("read", text))
        return self.error


def test_read_aloud_captures_selection_off_hook_thread_and_reads():
    calls, ready, kw = _selection_router("merhaba")
    reader = FakeReader()
    entry.route_start("read_aloud", ready, reader=reader, **kw)  # model yüklenmemiş: yine de çalışır
    assert reader.calls == [("read", "merhaba")]
    assert calls[:2] == ["spawn", "selection"]


def test_read_aloud_hook_returns_immediately():
    calls, ready, kw = _selection_router("x")
    deferred = []
    kw["spawn"] = deferred.append
    entry.route_start("read_aloud", ready, reader=FakeReader(), **kw)
    assert calls == [] and len(deferred) == 1


def test_read_aloud_toggle_stops_when_reading_without_capturing():
    calls, ready, kw = _selection_router("x")
    reader = FakeReader(busy=True)
    entry.route_start("read_aloud", ready, reader=reader, **kw)
    assert reader.calls == ["stop"] and calls == []


def test_read_aloud_empty_selection_notifies():
    for selection in (None, "   "):
        calls, ready, kw = _selection_router(selection)
        reader = FakeReader()
        entry.route_start("read_aloud", ready, reader=reader, **kw)
        assert ("notify", "Okunacak seçili metin yok") in calls and reader.calls == []


def test_read_aloud_error_is_notified():
    calls, ready, kw = _selection_router("x")
    entry.route_start("read_aloud", ready, reader=FakeReader(error="boom"), **kw)
    assert ("notify", "boom") in calls


def test_read_aloud_selection_crash_notifies():
    calls, ready, kw = _selection_router(None)
    kw["selection_fn"] = lambda: 1 / 0
    reader = FakeReader()
    entry.route_start("read_aloud", ready, reader=reader, **kw)
    assert ("notify", "Seçim alınamadı") in calls and reader.calls == []


def test_route_end_ignores_read_aloud():
    ended = []
    entry.route_end("read_aloud", ended.append)
    assert ended == []


def test_validate_hotkeys_rejects_read_aloud_duplicate():
    hk = {"dictate": "f8", "tr_to_en": "f9", "en_to_tr": "f10", "translate_window": "f7",
          "read_aloud": "f8"}
    assert entry.validate_hotkeys(hk) is not None
    hk["read_aloud"] = "f12"
    assert entry.validate_hotkeys(hk) is None
