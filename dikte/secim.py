"""Seçili metni yerinde çevirir: kopyala → çevir → seçimin üstüne yapıştır.

Her dış bağımlılık (pano, tuş gönderme, uyku, saat, çeviri) enjekte edilir. Panonun önceki
metni yedeklenir; yalnız yapıştırma başarılıysa geri yüklenir. Hata durumunda çeviri (ya da ham
seçim) panoda kalır. Yalnız metin yedeklenir: panodaki görsel/dosya geri gelmez.
"""
import logging
import threading
import time
import uuid

log = logging.getLogger(__name__)

PASTED = "pasted"
NO_SELECTION = "no_selection"
TRANSLATE_FAILED = "translate_failed"
FOCUS_CHANGED = "focus_changed"
PASTE_FAILED = "paste_failed"
BUSY = "busy"

_busy = threading.Lock()  # aynı anda tek seçim çevirisi


def _default_get() -> str:
    import pyperclip
    return pyperclip.paste()


def _default_set(text: str) -> None:
    import pyperclip
    pyperclip.copy(text)


def _default_send(keys: str) -> None:
    import keyboard
    keyboard.send(keys)


def capture_selection(get_clip=_default_get, set_clip=_default_set, send_fn=_default_send,
                      sleep=time.sleep, clock=time.monotonic, timeout: float = 0.5,
                      poll: float = 0.03) -> str | None:
    """Panoya benzersiz işaret yazar, Ctrl+C yollar, pano değişene dek (en çok timeout sn) bekler.
    Değiştiyse seçili metni, değişmediyse (seçim yok) None döndürür. Panoyu geri yüklemez."""
    marker = f"⁣dikte-secim-{uuid.uuid4().hex}"
    set_clip(marker)
    send_fn("ctrl+c")
    deadline = clock() + timeout
    while True:
        value = get_clip()
        if value != marker:
            return value if value and value.strip() else None
        if clock() >= deadline:
            return None
        sleep(poll)


def _restore(original: str | None, set_clip) -> None:
    if original is None:
        return
    try:
        set_clip(original)
    except Exception:
        log.exception("Eski pano içeriği geri yüklenemedi")


def translate_selection(translate_fn, paste_fn, window_fn, notify_fn,
                        get_clip=_default_get, set_clip=_default_set, send_fn=_default_send,
                        sleep=time.sleep, clock=time.monotonic, restore_delay: float = 0.4,
                        lock=_busy) -> str:
    """Durum döndürür: pasted | no_selection | translate_failed | focus_changed | paste_failed
    | busy. no_selection → çağıran çeviri penceresini açmalı. translate_fn(metin) -> çeviri,
    paste_fn(metin, hedef_pencere) -> "pasted" | "focus_changed" | "failed". Ağ çağrısı yapar:
    kanca thread'inde değil, worker thread'de çağrılmalı."""
    if not lock.acquire(blocking=False):
        return BUSY
    try:
        target = window_fn()
        try:
            original = get_clip()
        except Exception:
            original = None
        try:
            selection = capture_selection(get_clip, set_clip, send_fn, sleep, clock)
        except Exception:
            log.exception("Seçim yakalanamadı")
            _restore(original, set_clip)
            return NO_SELECTION
        if selection is None:
            _restore(original, set_clip)
            return NO_SELECTION
        try:
            translated = translate_fn(selection)
        except Exception as exc:
            log.exception("Seçim çevirisi başarısız")
            notify_fn(f"Çeviri başarısız, seçili metin panoda: {str(exc)[:120]}")
            return TRANSLATE_FAILED
        outcome = paste_fn(translated, target)
        if outcome == "pasted":
            sleep(restore_delay)  # hedef uygulama panoyu okumayı bitirsin
            _restore(original, set_clip)
            return PASTED
        if outcome == "focus_changed":
            notify_fn("Pencere değişti, çeviri panoda")
            return FOCUS_CHANGED
        notify_fn("Yapıştırılamadı, çeviri panoda")
        return PASTE_FAILED
    finally:
        lock.release()
