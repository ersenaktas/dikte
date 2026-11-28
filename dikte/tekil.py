"""Tek örnek koruması: Windows adlandırılmış mutex (kullanıcı oturumuna özel).

Mutex tanıtıcısı modül düzeyinde tutulur; süreç bitene (ya da `release()`) dek yaşar.
Windows dışında ya da ctypes hatasında kilitleme yapılamaz: `acquire()` True döner
(engelleme yok).
"""
import logging

log = logging.getLogger(__name__)

MUTEX_NAME = r"Local\Dikte-SingleInstance-7c1e4f52"
ERROR_ALREADY_EXISTS = 183

_handles: dict[str, int] = {}


def acquire(name: str = MUTEX_NAME) -> bool:
    """True: ilk örnek (mutex tutulur); False: başka bir örnek zaten çalışıyor."""
    try:
        import ctypes
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateMutexW.restype = ctypes.c_void_p
        kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
        handle = kernel32.CreateMutexW(None, False, name)
        already = ctypes.get_last_error()
    except Exception:
        log.exception("Tek örnek kilidi alınamadı; engellenmiyor")
        return True
    if not handle:
        return True
    if already == ERROR_ALREADY_EXISTS:
        try:
            kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
            kernel32.CloseHandle(handle)
        except Exception:
            pass
        return False
    _handles[name] = handle
    return True


def release(name: str = MUTEX_NAME) -> None:
    handle = _handles.pop(name, None)
    if handle:
        try:
            import ctypes
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
            kernel32.CloseHandle(handle)
        except Exception:
            log.exception("Tek örnek kilidi bırakılamadı")


def message_box(text: str, title: str = "Dikte") -> None:
    """Tek düğmeli, odağı bozmayan kısa iletişim kutusu (Tk açmadan)."""
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, text, title, 0x40)  # MB_ICONINFORMATION
    except Exception:
        log.exception("İleti kutusu gösterilemedi")
