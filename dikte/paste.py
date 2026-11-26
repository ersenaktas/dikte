"""Pano + Ctrl+V. Önce panoya yazılır; hedef pencere değiştiyse yapıştırılmaz.

Panonun önceki içeriği bilinçli olarak geri yüklenmez: hata durumunda metin panoda kalmalı.
"""
import logging
import time

log = logging.getLogger(__name__)


def foreground_window() -> int:
    try:
        import ctypes
        return int(ctypes.windll.user32.GetForegroundWindow() or 0)
    except Exception:
        return 0


def _default_copy(text: str) -> None:
    import pyperclip
    pyperclip.copy(text)


def _default_send(keys: str) -> None:
    import keyboard
    keyboard.send(keys)


def copy_only(text: str, copy_fn=None) -> bool:
    try:
        (copy_fn or _default_copy)(text)
        return True
    except Exception:
        log.exception("Panoya yazılamadı")
        return False


def paste_text(text: str, target_window: int | None = None, copy_fn=None, send_fn=None,
               window_fn=None) -> str:
    window_fn = window_fn or foreground_window
    try:
        (copy_fn or _default_copy)(text)
        if target_window is not None and window_fn() != target_window:
            return "focus_changed"
        time.sleep(0.15)  # odak ve pano otursun
        (send_fn or _default_send)("ctrl+v")
        return "pasted"
    except Exception:
        log.exception("Yapıştırma başarısız")
        return "failed"
