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
        open_window=lambda: calls.append("open"),
        notify=lambda m: calls.append(("notify", m)))


def test_route_start_translate_window_opens_window_even_when_not_ready():
    calls, ready, kw = _router()
    entry.route_start("translate_window", ready, **kw)
    assert calls == ["open"]  # model yüklenmemiş, pipeline.begin yok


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
