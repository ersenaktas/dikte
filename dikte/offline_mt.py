"""Çevrimdışı çeviri: NLLB-200 (CTranslate2 int8) ile API/internet olmadan çeviri.

Model kullanıcıya dayatılmaz: yalnız onaylı indirmeyle (`download_model`) gelir; çeviri
zinciri modeli yalnız yerelde varsa (`is_available`) kullanır. Ağır bağımlılıklar
(ctranslate2, huggingface_hub, sentencepiece, langdetect) tembel içe aktarılır; saf
yardımcılar (kod eşleme, metin bölme, aday seçimi) model ve ağ olmadan test edilir.
"""
from pathlib import Path
from typing import Callable
import logging
import re
import threading

from dikte.i18n import t

log = logging.getLogger(__name__)

REPO_ID = "JustFrederik/nllb-200-distilled-600M-ct2-int8"
APPROX_SIZE_MB = 650
LICENSE = "CC-BY-NC-4.0"
# Çeviri için gereken dosyalar (tokenizer.json / special_tokens_map.json gerekmez).
REQUIRED_FILES = ("model.bin", "config.json", "sentencepiece.bpe.model", "shared_vocabulary.txt")
MAX_SEGMENT_TOKENS = 200
BEAM_SIZE = 4
MAX_DECODING_LENGTH = 2 * MAX_SEGMENT_TOKENS
AUTO = "auto"

# config.LANGUAGES kodları → NLLB-200 (FLORES-200) kodları
NLLB_CODES = {
    "tr": "tur_Latn", "en": "eng_Latn", "de": "deu_Latn", "fr": "fra_Latn",
    "es": "spa_Latn", "it": "ita_Latn", "pt": "por_Latn", "ru": "rus_Cyrl",
    "ar": "arb_Arab", "fa": "pes_Arab", "nl": "nld_Latn", "ja": "jpn_Jpan",
    "zh": "zho_Hans", "ko": "kor_Hang", "az": "azj_Latn",
}
# Boşluksuz yazılan diller: parçalar birleştirilirken araya boşluk konmaz.
_NO_SPACE = {"ja", "zh"}
# Latin/Arap noktalamadan sonra boşlukta; Japonca/Çince noktalamadan sonra boşluksuz da bölünür.
_SENTENCE_END = re.compile(r"(?<=[.!?…؟])\s+|(?<=[。！？])\s*")


class OfflineTranslateError(Exception):
    pass


# --- Saf yardımcılar -----------------------------------------------------------------

def nllb_code(code: str) -> str:
    """'tr' → 'tur_Latn'; desteklenmeyen dil → OfflineTranslateError."""
    try:
        return NLLB_CODES[(code or "").strip().lower()]
    except KeyError:
        raise OfflineTranslateError(t("offline.unsupported_language", code=code)) from None


def normalize_detected(code: str) -> str:
    """langdetect kodu → config kodu ('zh-cn'/'zh-tw' → 'zh')."""
    return (code or "").strip().lower().split("-")[0]


def pick_candidate(probs, candidates=None) -> str | None:
    """[(kod, olasılık), ...] → en olası dil (candidates verilirse yalnız onlar arasından).
    Kodlar normalize edilir; uygun aday yoksa None."""
    allowed = {c.strip().lower() for c in candidates} if candidates else None
    best, best_p = None, 0.0
    for code, prob in probs:
        code = normalize_detected(code)
        if allowed is not None and code not in allowed:
            continue
        if prob > best_p:
            best, best_p = code, prob
    return best


def split_sentences(line: str) -> list[str]:
    return [s.strip() for s in _SENTENCE_END.split(line.strip()) if s and s.strip()]


def split_long(sentence: str, count: Callable[[str], int], max_tokens: int) -> list[str]:
    """Belirteç sınırını aşan cümleyi kelime sınırlarından parçalar (tek kelime aşsa da bölünmez)."""
    if count(sentence) <= max_tokens:
        return [sentence]
    parts, current = [], []
    for word in sentence.split():
        if current and count(" ".join(current + [word])) > max_tokens:
            parts.append(" ".join(current))
            current = [word]
        else:
            current.append(word)
    if current:
        parts.append(" ".join(current))
    return parts


def split_segments(text: str, count: Callable[[str], int],
                   max_tokens: int = MAX_SEGMENT_TOKENS) -> list[list[str]]:
    """Metin → satırlar → (≤ max_tokens belirteçlik) parçalar. Boş satır boş liste olur;
    satır sonları böylece korunur."""
    lines = []
    for line in text.split("\n"):
        segments = []
        for sentence in split_sentences(line):
            segments.extend(split_long(sentence, count, max_tokens))
        lines.append(segments)
    return lines


def join_segments(lines: list[list[str]], target: str) -> str:
    sep = "" if target in _NO_SPACE else " "
    return "\n".join(sep.join(s.strip() for s in segs) for segs in lines)


def strip_target_token(tokens: list[str], tgt_code: str) -> list[str]:
    """Çıktının başındaki hedef dil belirtecini atar."""
    return tokens[1:] if tokens and tokens[0] == tgt_code else tokens


def progress_fraction(done_bytes: int, total_bytes: int = APPROX_SIZE_MB * 1024 * 1024) -> float:
    """İndirilen bayt → 0..0.99 (son değer 1.0 yalnız indirme bitince bildirilir)."""
    if total_bytes <= 0:
        return 0.0
    return max(0.0, min(0.99, done_bytes / total_bytes))


# --- Model önbelleği -------------------------------------------------------------------

def _repo_cache_dir(cache_dir=None) -> Path:
    if cache_dir is None:
        from huggingface_hub import constants
        cache_dir = constants.HF_HUB_CACHE
    return Path(cache_dir) / ("models--" + REPO_ID.replace("/", "--"))


def model_dir(cache_dir=None) -> Path | None:
    """Gerekli dosyaların hepsi yerel önbellekteyse model klasörü; yoksa None. İnternete gitmez."""
    try:
        from huggingface_hub import try_to_load_from_cache
        folder = None
        for name in REQUIRED_FILES:
            found = try_to_load_from_cache(REPO_ID, name, cache_dir=cache_dir)
            if not isinstance(found, str) or not Path(found).is_file():
                return None
            folder = folder or Path(found).parent
        return folder
    except Exception:
        log.exception("Çevrimdışı model önbelleği okunamadı")
        return None


def is_available(cache_dir=None) -> bool:
    return model_dir(cache_dir) is not None


def _dir_size(path: Path) -> int:
    total = 0
    try:
        for p in path.rglob("*"):
            try:
                if p.is_file():
                    total += p.stat().st_size
            except OSError:
                pass
    except OSError:
        pass
    return total


def download_model(progress_cb: Callable[[float], None] | None = None, cache_dir=None,
                   poll_s: float = 0.5) -> Path:
    """Modeli indirir (yalnız REQUIRED_FILES); ilerlemeyi 0..1 olarak bildirir. Hata →
    OfflineTranslateError. İlerleme, önbellek klasörünün boyutu yoklanarak hesaplanır."""
    try:
        from huggingface_hub import snapshot_download
    except ImportError as exc:
        raise OfflineTranslateError(t("offline.missing_package", package="huggingface_hub")) from exc
    repo_dir = _repo_cache_dir(cache_dir)
    start = _dir_size(repo_dir)
    done = threading.Event()

    def poll():
        while not done.wait(poll_s):
            try:
                progress_cb(progress_fraction(_dir_size(repo_dir) - start))
            except Exception:
                log.exception("İndirme ilerlemesi bildirilemedi")

    if progress_cb:
        progress_cb(0.0)
        threading.Thread(target=poll, daemon=True).start()
    try:
        path = snapshot_download(REPO_ID, allow_patterns=list(REQUIRED_FILES), cache_dir=cache_dir)
    except Exception as exc:
        log.exception("Çevrimdışı model indirilemedi")
        raise OfflineTranslateError(t("offline.download_failed", error=exc)) from exc
    finally:
        done.set()
    if model_dir(cache_dir) is None:
        raise OfflineTranslateError(t("offline.download_incomplete"))
    if progress_cb:
        progress_cb(1.0)
    return Path(path)


# --- Dil algılama ----------------------------------------------------------------------

_detect_lock = threading.Lock()


def _detect_probs(text: str) -> list[tuple[str, float]]:
    try:
        from langdetect import DetectorFactory, detect_langs
        from langdetect.lang_detect_exception import LangDetectException
    except ImportError as exc:
        raise OfflineTranslateError(t("offline.missing_package", package="langdetect")) from exc
    with _detect_lock:
        DetectorFactory.seed = 0  # deterministik sonuç
        try:
            return [(r.lang, r.prob) for r in detect_langs(text)]
        except LangDetectException:
            return []


def detect_language(text: str, candidates=None) -> str | None:
    """Metnin dili (config kodu). candidates verilirse yalnız onlar arasından; kısa/boş
    metinde ya da algılanamazsa None."""
    text = (text or "").strip()
    if len(text) < 2:
        return None
    return pick_candidate(_detect_probs(text), candidates)


# --- Çeviri ----------------------------------------------------------------------------

_model_lock = threading.Lock()
_model: tuple | None = None  # (ctranslate2.Translator, SentencePieceProcessor)


def _get_model():
    """Süreç boyunca tek örnek: (translator, tokenizer)."""
    global _model
    with _model_lock:
        if _model is not None:
            return _model
        folder = model_dir()
        if folder is None:
            raise OfflineTranslateError(t("offline.not_downloaded"))
        try:
            import sentencepiece
        except ImportError as exc:
            raise OfflineTranslateError(t("offline.missing_package", package="sentencepiece")) from exc
        try:
            import ctranslate2
            translator = ctranslate2.Translator(str(folder), device="cpu", compute_type="int8",
                                                inter_threads=1)
            sp = sentencepiece.SentencePieceProcessor(model_file=str(folder / "sentencepiece.bpe.model"))
        except Exception as exc:
            log.exception("Çevrimdışı model yüklenemedi")
            raise OfflineTranslateError(t("offline.load_failed", error=exc)) from exc
        _model = (translator, sp)
        return _model


def translate(text: str, source: str | None, target: str, candidates=None) -> str:
    """text'i source → target çevirir. source "auto"/None ise dil algılanır (candidates
    verilirse yalnız onlar arasından, yoksa desteklenen 15 dil)."""
    if not (text or "").strip():
        return ""
    tgt = nllb_code(target)
    if source in (None, "", AUTO):
        source = detect_language(text, candidates or list(NLLB_CODES))
        if source is None:
            raise OfflineTranslateError(t("offline.detect_failed"))
    src = nllb_code(source)
    if source == target:
        return text.strip()
    translator, sp = _get_model()
    count = lambda s: len(sp.encode(s, out_type=str))  # noqa: E731
    lines = split_segments(text.strip(), count)
    flat = [seg for segs in lines for seg in segs]
    if not flat:
        return ""
    batch = [[src] + sp.encode(seg, out_type=str) + ["</s>"] for seg in flat]
    try:
        with _model_lock:
            results = translator.translate_batch(
                batch, target_prefix=[[tgt]] * len(batch), beam_size=BEAM_SIZE,
                max_decoding_length=MAX_DECODING_LENGTH)
        outputs = iter([sp.decode(strip_target_token(r.hypotheses[0], tgt)) for r in results])
    except Exception as exc:
        log.exception("Çevrimdışı çeviri başarısız")
        raise OfflineTranslateError(t("offline.translate_failed", error=exc)) from exc
    translated = [[next(outputs) for _ in segs] for segs in lines]
    return join_segments(translated, target).strip()
