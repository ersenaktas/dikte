from dikte import asr


class FakeSeg:
    def __init__(self, text):
        self.text = text


class FakeModel:
    def __init__(self, fail=False):
        self.kwargs_seen = None
        self.fail = fail

    def transcribe(self, wav, language=None, vad_filter=True):
        if self.fail:
            raise RuntimeError("cublas64_12.dll bulunamadı")
        self.kwargs_seen = {"wav": wav, "language": language, "vad_filter": vad_filter}
        return [FakeSeg(" merhaba"), FakeSeg(" dünya ")], {"language": "tr"}


def test_transcribe_joins_segments_and_passes_language(monkeypatch, tmp_path):
    fake = FakeModel()
    monkeypatch.setattr(asr, "_get_model", lambda m, d: fake)
    wav = tmp_path / "a.wav"
    wav.write_bytes(b"")
    text = asr.transcribe(wav, model="medium", device="cpu", language="tr")
    assert text == "merhaba dünya"
    assert fake.kwargs_seen["language"] == "tr"
    assert isinstance(fake.kwargs_seen["wav"], str)  # Path değil, str yol


def test_transcribe_auto_language_picks_among_candidates(monkeypatch, tmp_path):
    fake = FakeModel()
    monkeypatch.setattr(asr, "_get_model", lambda m, d: fake)
    # Rusça en yüksek olsa da yalnız tr/en adaylarından biri seçilir.
    monkeypatch.setattr(asr, "_detect_probs",
                        lambda m, w: [("ru", 0.40), ("en", 0.30), ("tr", 0.20)])
    wav = tmp_path / "a.wav"
    wav.write_bytes(b"")
    asr.transcribe(wav, model="medium", device="cpu", language=None)
    assert fake.kwargs_seen["language"] == "en"


def test_auto_language_falls_back_when_detection_fails(monkeypatch, tmp_path):
    fake = FakeModel()
    monkeypatch.setattr(asr, "_get_model", lambda m, d: fake)

    def boom(m, w):
        raise RuntimeError("algılanamadı")

    monkeypatch.setattr(asr, "_detect_probs", boom)
    wav = tmp_path / "a.wav"
    wav.write_bytes(b"")
    asr.transcribe(wav, model="medium", device="cpu", language=None)
    assert fake.kwargs_seen["language"] is None  # Whisper'ın kendi tahmini


def test_explicit_language_skips_detection(monkeypatch, tmp_path):
    fake = FakeModel()
    monkeypatch.setattr(asr, "_get_model", lambda m, d: fake)
    monkeypatch.setattr(asr, "_detect_probs", lambda m, w: (_ for _ in ()).throw(AssertionError("çağrılmamalı")))
    wav = tmp_path / "a.wav"
    wav.write_bytes(b"")
    asr.transcribe(wav, model="medium", device="cpu", language="tr")
    assert fake.kwargs_seen["language"] == "tr"


def test_cuda_failure_during_transcribe_retries_on_cpu(monkeypatch, tmp_path):
    cuda_model, cpu_model = FakeModel(fail=True), FakeModel()
    seen = []

    def get(model, device):
        seen.append(device)
        return cuda_model if device == "auto" else cpu_model

    monkeypatch.setattr(asr, "_get_model", get)
    asr._force_cpu.clear()
    wav = tmp_path / "a.wav"
    wav.write_bytes(b"")
    text = asr.transcribe(wav, model="medium", device="auto", language="tr")
    assert text == "merhaba dünya"
    assert seen == ["auto", "cpu"]
    assert ("medium", "auto") in asr._force_cpu  # sonraki çağrılar doğrudan CPU


def test_cpu_pin_expires_and_gpu_is_retried(monkeypatch, tmp_path):
    gpu, cpu = FakeModel(), FakeModel()
    seen = []

    def get(model, device):
        seen.append(device)
        return gpu if device == "auto" else cpu

    monkeypatch.setattr(asr, "_get_model", get)
    wav = tmp_path / "a.wav"
    wav.write_bytes(b"")
    asr._force_cpu.clear()
    asr._force_cpu[("medium", "auto")] = 100.0
    now = {"t": 50.0}
    monkeypatch.setattr(asr.time, "monotonic", lambda: now["t"])

    asr.transcribe(wav, model="medium", device="auto", language="tr")
    assert seen == ["cpu"]            # süre dolmadı: CPU
    now["t"] = 101.0
    asr.transcribe(wav, model="medium", device="auto", language="tr")
    assert seen == ["cpu", "auto"]    # süre doldu: GPU yeniden denendi
    assert ("medium", "auto") not in asr._force_cpu


def test_candidates_restrict_language_choice(monkeypatch, tmp_path):
    fake = FakeModel()
    monkeypatch.setattr(asr, "_get_model", lambda m, d: fake)
    monkeypatch.setattr(asr, "_detect_probs",
                        lambda m, w: [("en", 0.50), ("de", 0.30), ("tr", 0.20)])
    wav = tmp_path / "a.wav"
    wav.write_bytes(b"")
    asr.transcribe(wav, model="medium", device="cpu", language=None, candidates=["de", "tr"])
    assert fake.kwargs_seen["language"] == "de"


def test_candidates_none_uses_default_tr_en(monkeypatch, tmp_path):
    fake = FakeModel()
    monkeypatch.setattr(asr, "_get_model", lambda m, d: fake)
    monkeypatch.setattr(asr, "_detect_probs", lambda m, w: [("de", 0.60), ("tr", 0.20)])
    wav = tmp_path / "a.wav"
    wav.write_bytes(b"")
    asr.transcribe(wav, model="medium", device="cpu", language=None)
    assert fake.kwargs_seen["language"] == "tr"


def test_empty_candidates_means_unrestricted(monkeypatch, tmp_path):
    fake = FakeModel()
    monkeypatch.setattr(asr, "_get_model", lambda m, d: fake)

    def boom(*a, **k):
        raise AssertionError("_pick_language çağrılmamalı")
    monkeypatch.setattr(asr, "_pick_language", boom)
    wav = tmp_path / "a.wav"
    wav.write_bytes(b"")
    asr.transcribe(wav, model="medium", device="cpu", language=None, candidates=())
    assert fake.kwargs_seen["language"] is None
