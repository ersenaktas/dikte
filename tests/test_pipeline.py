import threading

from dikte.config import Settings
from dikte.pipeline import Pipeline, Result


class FakeRec:
    def __init__(self, path=None, peak=None):
        self.path = path
        if peak is not None:
            self.peak = peak
        self.discarded = False

    def start(self):
        pass

    def stop(self):
        pass

    def result(self):
        return self.path

    def discard(self):
        self.discarded = True


def _make(tmp_path, wav=True, asr_text="Merhaba", asr_exc=None, translate_exc=None,
          translate_out="Hello", paste_result="pasted", windows=(1, 1), settings=None):
    wav_path = tmp_path / "a.wav"
    if wav:
        wav_path.write_bytes(b"")
    rec = FakeRec(wav_path if wav else None)
    calls = {"states": []}
    win_iter = iter(windows)

    def asr(wav, **kw):
        calls["asr"] = kw
        if asr_exc:
            raise asr_exc
        return asr_text

    def tr(text, **kw):
        calls["tr"] = kw
        if translate_exc:
            raise translate_exc
        return translate_out

    p = Pipeline(
        settings_provider=lambda: settings or Settings(),
        recorder_factory=lambda: rec,
        transcribe_fn=asr,
        translate_fn=tr,
        paste_fn=lambda text, target: (calls.update(paste=text, target=target), paste_result)[1],
        copy_fn=lambda text: calls.update(copied=text) or True,
        window_fn=lambda: next(win_iter, windows[-1]),
        notify_fn=lambda msg: calls.setdefault("notify", []).append(msg),
        state_fn=lambda s: calls["states"].append(s),
    )
    return p, calls, rec


def test_dictate_mode_pastes_raw_text(tmp_path):
    p, calls, rec = _make(tmp_path)
    assert p.begin("dictate") is True
    res = p.end("dictate")
    assert isinstance(res, Result) and res.status == "ok" and res.pasted
    assert calls["paste"] == "Merhaba"
    assert "tr" not in calls
    assert calls["states"] == ["recording", "processing", "idle"]
    assert rec.discarded


def test_tr_to_en_translates_with_en_target(tmp_path):
    p, calls, _ = _make(tmp_path)
    p.begin("tr_to_en")
    res = p.end("tr_to_en")
    assert res.status == "ok"
    assert calls["paste"] == "Hello"
    assert calls["tr"]["target_lang"] == "en"
    assert calls["asr"]["language"] == "tr"


def test_en_to_tr_translates_with_tr_target(tmp_path):
    p, calls, _ = _make(tmp_path)
    p.begin("en_to_tr")
    p.end("en_to_tr")
    assert calls["tr"]["target_lang"] == "tr"
    assert calls["asr"]["language"] == "en"


def test_too_short_does_nothing(tmp_path):
    p, calls, _ = _make(tmp_path, wav=False)
    p.begin("dictate")
    res = p.end("dictate")
    assert res.status == "too_short"
    assert "paste" not in calls and "copied" not in calls


def test_asr_failure_reports_and_cleans_up(tmp_path):
    p, calls, rec = _make(tmp_path, asr_exc=RuntimeError("model yok"))
    p.begin("dictate")
    res = p.end("dictate")
    assert res.status == "asr_failed"
    assert "paste" not in calls
    assert rec.discarded and calls["states"][-1] == "idle"


def test_empty_transcript_is_not_pasted(tmp_path):
    p, calls, _ = _make(tmp_path, asr_text="   ")
    p.begin("dictate")
    res = p.end("dictate")
    assert res.status == "empty"
    assert "paste" not in calls and "copied" not in calls


def test_translate_failure_copies_raw_text_without_pasting(tmp_path):
    from dikte.translate import TranslateError

    p, calls, _ = _make(tmp_path, translate_exc=TranslateError("api yok"))
    p.begin("tr_to_en")
    res = p.end("tr_to_en")
    assert res.status == "translate_failed"
    assert res.text == "Merhaba" and res.pasted is False
    assert calls["copied"] == "Merhaba"
    assert "paste" not in calls  # Ctrl+V GÖNDERİLMEDİ


def test_focus_changed_leaves_text_on_clipboard(tmp_path):
    p, calls, _ = _make(tmp_path, paste_result="focus_changed", windows=(5, 9))
    p.begin("dictate")
    res = p.end("dictate")
    assert res.status == "focus_changed" and res.pasted is False
    assert calls["target"] == 5  # bırakma anındaki pencere paste_fn'e verildi


def test_paste_failure_status(tmp_path):
    p, _, _ = _make(tmp_path, paste_result="failed")
    p.begin("dictate")
    assert p.end("dictate").status == "paste_failed"


def test_begin_while_busy_is_ignored(tmp_path):
    p, calls, _ = _make(tmp_path)
    assert p.begin("dictate") is True
    assert p.begin("tr_to_en") is False   # kayıt sürerken ikinci mod başlamaz
    assert p.end("tr_to_en").status == "ignored"  # yanlış mod bırakması yok sayılır
    assert p.end("dictate").status == "ok"


def test_end_async_runs_in_worker_thread(tmp_path):
    p, calls, _ = _make(tmp_path)
    p.begin("dictate")
    main = threading.get_ident()
    seen = {}
    orig = p._transcribe_fn
    p._transcribe_fn = lambda wav, **kw: (seen.setdefault("tid", threading.get_ident()), orig(wav, **kw))[1]
    t = p.end_async("dictate")
    t.join(timeout=5)
    assert seen["tid"] != main


def test_silent_recording_skips_asr(tmp_path):
    p, calls, rec = _make(tmp_path)
    rec.peak = 0.005
    p.begin("dictate")
    res = p.end("dictate")
    assert res.status == "empty"
    assert "asr" not in calls and "paste" not in calls
    assert "mikrofon seviyesi çok düşük" in calls["notify"][-1]
    assert rec.discarded and calls["states"] == ["recording", "idle"]


def test_audible_peak_goes_to_asr(tmp_path):
    p, calls, rec = _make(tmp_path)
    rec.peak = 0.3
    p.begin("dictate")
    assert p.end("dictate").status == "ok"


def test_translate_languages_come_from_settings(tmp_path):
    s = Settings(translate_modes={"tr_to_en": ["de", "en"], "en_to_tr": ["en", "tr"]})
    p, calls, _ = _make(tmp_path, settings=s)
    p.begin("tr_to_en")
    p.end("tr_to_en")
    assert calls["asr"]["language"] == "de"
    assert calls["tr"]["target_lang"] == "en"


def test_dictate_multiple_languages_means_auto(tmp_path):
    p, calls, _ = _make(tmp_path, settings=Settings(dictate_languages=["tr", "de", "en"]))
    p.begin("dictate")
    p.end("dictate")
    assert calls["asr"]["language"] is None


def test_dictate_single_language_is_pinned(tmp_path):
    p, calls, _ = _make(tmp_path, settings=Settings(dictate_languages=["de"]))
    p.begin("dictate")
    p.end("dictate")
    assert calls["asr"]["language"] == "de"
    assert "tr" not in calls


def test_dictate_language_auto_off_uses_first_language(tmp_path):
    p, calls, _ = _make(tmp_path, settings=Settings(language_auto=False,
                                                    dictate_languages=["en", "tr"]))
    p.begin("dictate")
    p.end("dictate")
    assert calls["asr"]["language"] == "en"


def test_dictate_auto_is_unrestricted_sentinel(tmp_path):
    p, calls, _ = _make(tmp_path, settings=Settings(dictate_languages=["auto"]))
    p.begin("dictate")
    p.end("dictate")
    assert calls["asr"]["language"] == "auto"


def test_translate_auto_source_uses_sentinel(tmp_path):
    p, calls, _ = _make(tmp_path, settings=Settings(
        translate_modes={"tr_to_en": ["auto", "en"], "en_to_tr": ["en", "tr"]}))
    p.begin("tr_to_en")
    p.end("tr_to_en")
    assert calls["asr"]["language"] == "auto"
    assert calls["tr"]["target_lang"] == "en"
