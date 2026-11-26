"""Akış: kısayol → kayıt → ASR → (çeviri) → yapıştır. Aynı anda tek oturum."""
from dataclasses import dataclass
from pathlib import Path
from typing import Callable
import logging
import threading
import time

from dikte.config import AUTO, Settings, normalize_dictate_languages, normalize_translate_modes
from dikte.i18n import t

log = logging.getLogger(__name__)

# mod → (ASR giriş dili, çeviri hedef dili)
# Kaydın tepe değeri bunun altındaysa sessizlik sayılır; ASR'a gönderilmez
# (Whisper sessizlikte "İzlediğiniz için teşekkürler" gibi cümleler uydurur).
SILENCE_PEAK = 0.02

MODES = ("dictate", "tr_to_en", "en_to_tr")


def resolve_languages(settings: Settings, mode: str) -> tuple[str | None, str | None]:
    """mod → (ASR giriş dili, çeviri hedef dili); dil ayarlardan okunur.

    Dikte: ASR dili None ise Whisper `dictate_languages` adayları arasından seçer.
    ASR dili "auto" (config.AUTO) ise kısıtsız: Whisper tüm dillerle algılar
    (`transcribe_fn` bunu language=None + boş adaylara çevirir).
    """
    if mode == "dictate":
        langs = normalize_dictate_languages(settings.dictate_languages)
        if langs == [AUTO]:
            return AUTO, None
        if not settings.language_auto or len(langs) == 1:
            return langs[0], None
        return None, None
    source, target = normalize_translate_modes(settings.translate_modes)[mode]
    return source, target


@dataclass
class Result:
    status: str  # ok|ignored|too_short|empty|asr_failed|translate_failed|focus_changed|paste_failed
    text: str = ""
    pasted: bool = False


def _preview(text: str, n: int = 60) -> str:
    return text if len(text) <= n else text[: n - 1] + "…"


class Pipeline:
    def __init__(self, settings_provider: Callable[[], Settings], recorder_factory,
                 transcribe_fn, translate_fn, paste_fn, copy_fn, window_fn, notify_fn,
                 state_fn=None):
        self._settings_provider = settings_provider
        self._recorder_factory = recorder_factory
        self._transcribe_fn = transcribe_fn
        self._translate_fn = translate_fn
        self._paste_fn = paste_fn
        self._copy_fn = copy_fn
        self._window_fn = window_fn
        self._notify_fn = notify_fn
        self._state_fn = state_fn or (lambda s: None)
        self._lock = threading.Lock()
        self._active_mode: str | None = None
        self._busy = False
        self._recorder = None

    def begin(self, mode: str) -> bool:
        with self._lock:
            if self._busy or mode not in MODES:
                return False
            self._busy = True
            self._active_mode = mode
            try:
                rec = self._recorder_factory()
                rec.on_limit = lambda: self.end_async(mode)  # süre sınırında kendiliğinden bitir
                rec.start()
            except Exception as exc:
                log.exception("Kayıt başlatılamadı")
                self._busy = False
                self._active_mode = None
                self._notify_fn(t("pipeline.record_failed", error=exc))
                return False
            self._recorder = rec
        self._state_fn("recording")
        return True

    def end(self, mode: str) -> Result:
        with self._lock:
            if self._active_mode != mode:
                return Result("ignored")
            self._active_mode = None  # kayıt bitti; _busy işlem bitene dek True
            rec = self._recorder
        try:
            rec.stop()
            target = self._window_fn()  # bırakma anındaki hedef pencere
            return self._process(mode, rec.result(), target)
        finally:
            try:
                rec.discard()
            finally:
                self._recorder = None
                self._busy = False
                self._state_fn("idle")

    def end_async(self, mode: str) -> threading.Thread:
        t = threading.Thread(target=self.end, args=(mode,), daemon=True)
        t.start()
        return t

    def _process(self, mode: str, wav: Path | None, target: int) -> Result:
        if wav is None:
            return Result("too_short")
        peak = getattr(self._recorder, "peak", None)
        if isinstance(peak, (int, float)) and peak < SILENCE_PEAK:
            self._notify_fn(t("pipeline.too_quiet"))
            return Result("empty")
        self._state_fn("processing")
        settings = self._settings_provider()
        language, target_lang = resolve_languages(settings, mode)
        try:
            text = self._transcribe_fn(wav, language=language).strip()
        except Exception as exc:
            log.exception("ASR başarısız")
            self._notify_fn(t("pipeline.asr_failed", error=exc))
            return Result("asr_failed")
        if not text:
            self._notify_fn(t("pipeline.no_speech"))
            return Result("empty")
        log.info("Transkript (%d karakter): %r", len(text), text[:300])
        if target_lang:
            started = time.monotonic()
            try:
                text_out = self._translate_fn(text, target_lang=target_lang)
                log.info("Çeviri %.1f sn", time.monotonic() - started)
            except Exception as exc:
                log.warning("Çeviri başarısız: %s", exc)
                self._copy_fn(text)
                self._notify_fn(t("pipeline.translate_failed", error=exc))
                return Result("translate_failed", text, False)
        else:
            text_out = text
        outcome = self._paste_fn(text_out, target)
        if outcome == "pasted":
            self._notify_fn(_preview(text_out))
            return Result("ok", text_out, True)
        if outcome == "focus_changed":
            self._notify_fn(t("pipeline.focus_changed"))
            return Result("focus_changed", text_out, False)
        self._notify_fn(t("pipeline.paste_failed"))
        return Result("paste_failed", text_out, False)
