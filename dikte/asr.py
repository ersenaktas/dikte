"""faster-whisper sarmalayıcı: model önbelleği, CUDA hatasında CPU yedeği."""
from pathlib import Path
import logging
import threading
import time

log = logging.getLogger(__name__)

DICTATE_LANGUAGES = ("tr", "en")  # aday verilmezse F8 algılaması yalnız bu diller arasında seçer
CPU_RETRY_S = 300  # GPU hatasından sonra bu kadar süre CPU kullan, sonra GPU'yu yeniden dene
_models: dict[tuple[str, str], object] = {}
_lock = threading.Lock()
# CUDA hatası alan (model, device) → CPU'ya sabitlemenin biteceği monotonic zaman
_force_cpu: dict[tuple[str, str], float] = {}


def _add_cuda_dll_dirs() -> None:
    """pip ile kurulan nvidia-* paketlerinin DLL klasörlerini yükleme yoluna ekler."""
    import os
    import site
    for base in site.getsitepackages() + [site.getusersitepackages()]:
        nvidia = Path(base) / "nvidia"
        for bin_dir in nvidia.glob("*/bin") if nvidia.is_dir() else []:
            os.environ["PATH"] = str(bin_dir) + os.pathsep + os.environ.get("PATH", "")
            if hasattr(os, "add_dll_directory"):
                os.add_dll_directory(str(bin_dir))


def _compute_type(device: str) -> str:
    # int8_float16: GPU belleğini float16'nın yaklaşık yarısına indirir (video üretimiyle paylaşım).
    if device == "cpu":
        return "int8"
    if device == "auto":
        import ctranslate2
        return "int8_float16" if ctranslate2.get_cuda_device_count() > 0 else "int8"
    return "int8_float16"


def _get_model(model: str, device: str):
    with _lock:
        key = (model, device)
        if key not in _models:
            _add_cuda_dll_dirs()
            from faster_whisper import WhisperModel
            _models[key] = WhisperModel(model, device=device, compute_type=_compute_type(device))
        return _models[key]


def _detect_probs(model_obj, wav: Path) -> list[tuple[str, float]]:
    from faster_whisper.audio import decode_audio
    audio = decode_audio(str(wav), sampling_rate=16000)
    return model_obj.detect_language(audio, vad_filter=True)[2]


def _pick_language(model_obj, wav: Path, candidates=None) -> str | None:
    """Otomatik dil algılamayı adaylarla sınırlar (kısa konuşmada 'ru' gibi sapmalar olmasın)."""
    candidates = tuple(candidates) if candidates else DICTATE_LANGUAGES
    try:
        probs = {lang: p for lang, p in _detect_probs(model_obj, wav) if lang in candidates}
    except Exception:
        log.warning("Dil algılama başarısız, Whisper'ın kendi tahmini kullanılacak", exc_info=True)
        return None
    if not probs:
        return None
    chosen = max(probs, key=probs.get)
    log.info("Dil seçildi: %s (adaylar: %s)", chosen, {k: round(v, 2) for k, v in probs.items()})
    return chosen


def _run(wav: Path, model: str, device: str, language: str | None, candidates=None) -> str:
    model_obj = _get_model(model, device)
    if language is None and (candidates is None or len(candidates) > 0):
        language = _pick_language(model_obj, wav, candidates)
    segments, _info = model_obj.transcribe(
        str(wav), language=language, vad_filter=True)
    # Segmentler tembel üretilir; CUDA DLL hataları burada da çıkabilir.
    return "".join(seg.text for seg in segments).strip()


def _cpu_pinned(key: tuple[str, str]) -> bool:
    """CPU'ya sabitleme süresi dolduysa kaydı siler (GPU yeniden denensin)."""
    until = _force_cpu.get(key)
    if until is None:
        return False
    if time.monotonic() < until:
        return True
    del _force_cpu[key]
    return False


def transcribe(wav: Path, model: str, device: str, language: str | None,
               candidates=None) -> str:
    """candidates: None → ("tr","en"); boş demet → kısıtsız (Whisper tüm dillerle algılar)."""
    key = (model, device)
    if _cpu_pinned(key):
        return _run(wav, model, "cpu", language, candidates)
    try:
        return _run(wav, model, device, language, candidates)
    except Exception as exc:
        if device == "cpu":
            raise
        log.warning("ASR %s üzerinde başarısız (%s), %d sn CPU'ya düşülüyor",
                    device, exc, CPU_RETRY_S)
        _force_cpu[key] = time.monotonic() + CPU_RETRY_S
        return _run(wav, model, "cpu", language, candidates)


def preload(model: str, device: str) -> None:
    try:
        _get_model(model, "cpu" if _cpu_pinned((model, device)) else device)
    except Exception:
        log.exception("Model ön yüklenemedi: %s (%s)", model, device)
