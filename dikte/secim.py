"""Seçili metni yakalar: Ctrl+C gönder, panodan oku, orijinal panoyu geri yükle.

Seçili metne dokunulmaz (yapıştırma/silme yok). Her dış bağımlılık (pano, tuş gönderme, uyku,
saat) enjekte edilir. Yalnız metin yedeklenir: panodaki görsel/dosya geri gelmez.
"""
import logging
import threading
import time
import uuid

log = logging.getLogger(__name__)

_busy = threading.Lock()  # pano işlemleri sırayla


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


def capture_and_restore_selection(get_clip=_default_get, set_clip=_default_set,
                                  send_fn=_default_send, sleep=time.sleep,
                                  clock=time.monotonic, lock=_busy) -> str | None:
    """Seçili metni döndürür (seçim yoksa ya da yakalama başarısızsa None); orijinal pano her
    durumda geri yüklenir. Eşzamanlı çağrılar sırayla çalışır (pano yarışı olmasın)."""
    with lock:
        try:
            original = get_clip()
        except Exception:
            original = None
        try:
            return capture_selection(get_clip, set_clip, send_fn, sleep, clock)
        except Exception:
            log.exception("Seçim yakalanamadı")
            return None
        finally:
            _restore(original, set_clip)
