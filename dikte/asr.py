"""faster-whisper sarmalayıcı: model önbelleği, CUDA hatasında CPU yedeği."""
from pathlib import Path
import logging
import threading

log = logging.getLogger(__name__)

_models: dict[tuple[str, str], object] = {}
_lock = threading.Lock()
_force_cpu: set[tuple[str, str]] = set()  # CUDA hatası alan (model, device) çiftleri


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
    if device == "cpu":
        return "int8"
    if device == "auto":
        import ctranslate2
        return "float16" if ctranslate2.get_cuda_device_count() > 0 else "int8"
    return "float16"


def _get_model(model: str, device: str):
    with _lock:
        key = (model, device)
        if key not in _models:
            _add_cuda_dll_dirs()
            from faster_whisper import WhisperModel
            _models[key] = WhisperModel(model, device=device, compute_type=_compute_type(device))
        return _models[key]


def _run(wav: Path, model: str, device: str, language: str | None) -> str:
    segments, _info = _get_model(model, device).transcribe(
        str(wav), language=language, vad_filter=True)
    # Segmentler tembel üretilir; CUDA DLL hataları burada da çıkabilir.
    return "".join(seg.text for seg in segments).strip()


def transcribe(wav: Path, model: str, device: str, language: str | None) -> str:
    if (model, device) in _force_cpu:
        return _run(wav, model, "cpu", language)
    try:
        return _run(wav, model, device, language)
    except Exception as exc:
        if device == "cpu":
            raise
        log.warning("ASR %s üzerinde başarısız (%s), CPU'ya düşülüyor", device, exc)
        _force_cpu.add((model, device))
        return _run(wav, model, "cpu", language)


def preload(model: str, device: str) -> None:
    try:
        _get_model(model, "cpu" if (model, device) in _force_cpu else device)
    except Exception:
        log.exception("Model ön yüklenemedi: %s (%s)", model, device)
