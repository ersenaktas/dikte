from types import SimpleNamespace

import pytest

from dikte import offline_mt as om
from dikte.config import LANGUAGES

# conftest yamalarından önce (toplama anında) alınan gerçek fonksiyonlar
REAL_IS_AVAILABLE = om.is_available
REAL_GET_MODEL = om._get_model


# --- Saf yardımcılar -----------------------------------------------------------------

def test_code_table_covers_all_supported_languages():
    assert set(om.NLLB_CODES) == set(LANGUAGES)
    assert om.nllb_code("tr") == "tur_Latn" and om.nllb_code(" EN ") == "eng_Latn"
    assert om.nllb_code("zh") == "zho_Hans" and om.nllb_code("az") == "azj_Latn"


def test_unsupported_language_raises():
    with pytest.raises(om.OfflineTranslateError) as ei:
        om.nllb_code("xx")
    assert "xx" in str(ei.value)


def test_pick_candidate():
    probs = [("de", 0.6), ("tr", 0.3), ("en", 0.1)]
    assert om.pick_candidate(probs) == "de"
    assert om.pick_candidate(probs, ["tr", "en"]) == "tr"
    assert om.pick_candidate(probs, ["fr"]) is None
    assert om.pick_candidate([], None) is None
    assert om.pick_candidate([("zh-cn", 0.9)], ["zh", "en"]) == "zh"


def test_split_sentences_and_lines_preserved():
    count = lambda s: len(s.split())  # noqa: E731
    lines = om.split_segments("Merhaba dünya. Nasılsın?\n\nİyiyim!", count)
    assert lines == [["Merhaba dünya.", "Nasılsın?"], [], ["İyiyim!"]]
    assert om.join_segments(lines, "en") == "Merhaba dünya. Nasılsın?\n\nİyiyim!"
    assert om.join_segments([["a", "b"]], "ja") == "ab"


def test_cjk_sentences_split_without_spaces():
    count = lambda s: len(s)  # noqa: E731
    lines = om.split_segments("今日は。明日は！", count)
    assert lines == [["今日は。", "明日は！"]]
    assert om.join_segments(lines, "ja") == "今日は。明日は！"


def test_long_sentence_split_by_token_budget():
    count = lambda s: len(s.split())  # noqa: E731
    sentence = " ".join(f"k{i}" for i in range(10))
    parts = om.split_long(sentence, count, 4)
    assert parts == ["k0 k1 k2 k3", "k4 k5 k6 k7", "k8 k9"]
    assert om.split_segments(sentence, count, 4) == [parts]


def test_strip_target_token_and_progress():
    assert om.strip_target_token(["eng_Latn", "▁Hi"], "eng_Latn") == ["▁Hi"]
    assert om.strip_target_token(["▁Hi"], "eng_Latn") == ["▁Hi"]
    assert om.progress_fraction(0, 100) == 0.0
    assert om.progress_fraction(50, 100) == 0.5
    assert om.progress_fraction(500, 100) == 0.99
    assert om.progress_fraction(-5, 100) == 0.0


# --- Önbellek (geçici dizinle, ağ yok) -------------------------------------------------

def _fake_cache(root, files):
    repo = root / ("models--" + om.REPO_ID.replace("/", "--"))
    (repo / "refs").mkdir(parents=True, exist_ok=True)
    (repo / "refs" / "main").write_text("abc123", encoding="utf-8")
    snap = repo / "snapshots" / "abc123"
    snap.mkdir(parents=True, exist_ok=True)
    for name in files:
        (snap / name).write_text("x", encoding="utf-8")
    return snap


def test_is_available_false_when_cache_empty(tmp_path):
    assert REAL_IS_AVAILABLE(tmp_path) is False
    assert om.model_dir(tmp_path) is None


def test_is_available_false_when_partial(tmp_path):
    _fake_cache(tmp_path, om.REQUIRED_FILES[:2])
    assert REAL_IS_AVAILABLE(tmp_path) is False


def test_is_available_true_when_all_files_cached(tmp_path):
    snap = _fake_cache(tmp_path, om.REQUIRED_FILES)
    assert REAL_IS_AVAILABLE(tmp_path) is True
    assert om.model_dir(tmp_path) == snap


def test_download_model_reports_progress_and_wraps_errors(tmp_path, monkeypatch):
    import huggingface_hub

    def fake_download(repo_id, allow_patterns=None, cache_dir=None, **kw):
        assert repo_id == om.REPO_ID and set(allow_patterns) == set(om.REQUIRED_FILES)
        return str(_fake_cache(tmp_path, om.REQUIRED_FILES))

    monkeypatch.setattr(huggingface_hub, "snapshot_download", fake_download)
    seen = []
    path = om.download_model(seen.append, cache_dir=tmp_path, poll_s=60)
    assert path == om.model_dir(tmp_path)
    assert seen[0] == 0.0 and seen[-1] == 1.0

    def boom(*a, **kw):
        raise OSError("ağ yok")

    monkeypatch.setattr(huggingface_hub, "snapshot_download", boom)
    with pytest.raises(om.OfflineTranslateError) as ei:
        om.download_model(None, cache_dir=tmp_path / "bos")
    assert "ağ yok" in str(ei.value)


# --- Dil algılama ----------------------------------------------------------------------

def test_detect_language_short_text_is_none(monkeypatch):
    monkeypatch.setattr(om, "_detect_probs", lambda text: pytest.fail("çağrılmamalı"))
    assert om.detect_language("") is None and om.detect_language(" a ") is None


def test_detect_language_uses_candidates(monkeypatch):
    monkeypatch.setattr(om, "_detect_probs", lambda text: [("az", 0.5), ("tr", 0.4)])
    assert om.detect_language("Salam necəsən") == "az"
    assert om.detect_language("Salam necəsən", ["tr", "en"]) == "tr"


# --- Çeviri (sahte model) --------------------------------------------------------------

class FakeSP:
    def encode(self, text, out_type=str):
        return text.split()

    def decode(self, tokens):
        return " ".join(tokens)


class FakeTranslator:
    def __init__(self):
        self.calls = []

    def translate_batch(self, batch, target_prefix=None, beam_size=None, max_decoding_length=None):
        self.calls.append({"batch": batch, "prefix": target_prefix, "beam": beam_size})
        return [SimpleNamespace(hypotheses=[[p[0]] + [w.upper() for w in src[1:-1]]])
                for src, p in zip(batch, target_prefix)]


@pytest.fixture
def fake_model(monkeypatch):
    tr = FakeTranslator()
    monkeypatch.setattr(om, "_get_model", lambda: (tr, FakeSP()))
    return tr


def test_translate_with_fake_model(fake_model):
    out = om.translate("merhaba dünya. iyi misin?\nevet", "tr", "en")
    assert out == "MERHABA DÜNYA. IYI MISIN?\nEVET"
    call = fake_model.calls[0]
    assert call["batch"][0] == ["tur_Latn", "merhaba", "dünya.", "</s>"]
    assert call["prefix"] == [["eng_Latn"]] * 3
    assert call["beam"] == om.BEAM_SIZE


def test_translate_auto_source_detects(fake_model, monkeypatch):
    seen = {}

    def fake_detect(text, candidates=None):
        seen["candidates"] = candidates
        return "de"

    monkeypatch.setattr(om, "detect_language", fake_detect)
    assert om.translate("guten tag", "auto", "tr") == "GUTEN TAG"
    assert fake_model.calls[0]["batch"][0][0] == "deu_Latn"
    assert set(seen["candidates"]) == set(LANGUAGES)
    om.translate("guten tag", None, "tr", candidates=["de", "en"])
    assert seen["candidates"] == ["de", "en"]


def test_translate_detect_failure_and_edge_cases(fake_model, monkeypatch):
    monkeypatch.setattr(om, "detect_language", lambda text, candidates=None: None)
    with pytest.raises(om.OfflineTranslateError):
        om.translate("???", "auto", "en")
    assert om.translate("  ", "tr", "en") == ""
    assert om.translate("hello", "en", "en") == "hello"
    with pytest.raises(om.OfflineTranslateError):
        om.translate("hello", "en", "xx")
    assert fake_model.calls == []


def test_model_errors_become_offline_errors(monkeypatch):
    class Broken(FakeTranslator):
        def translate_batch(self, *a, **kw):
            raise RuntimeError("bellek yetmedi")

    monkeypatch.setattr(om, "_get_model", lambda: (Broken(), FakeSP()))
    with pytest.raises(om.OfflineTranslateError) as ei:
        om.translate("merhaba", "tr", "en")
    assert "bellek yetmedi" in str(ei.value)


def test_get_model_without_download_raises(monkeypatch):
    monkeypatch.setattr(om, "model_dir", lambda cache_dir=None: None)
    with pytest.raises(om.OfflineTranslateError) as ei:
        REAL_GET_MODEL()
    assert str(ei.value) == "Çevrimdışı model indirilmedi"

