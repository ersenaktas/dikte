"""Global kısayol dinleyici: basma + bırakma, key-repeat yutma, sıcak güncelleme."""
from typing import Callable
import threading


class KeyboardBackend:
    """`keyboard` adaptörü. Tuş başına TEK kanca kurulur, olay türüne göre ayrılır.

    keyboard 0.13.5'te hook_key `_hooks[key]` yuvasını paylaşır; aynı tuşa
    on_press_key + on_release_key çifti kurulursa ikinci kaldırma KeyError verir
    ve bırakma kancası asılı kalır. Bu yüzden tek hook_key kullanılır.
    """

    def __init__(self):
        import keyboard
        self._kb = keyboard

    def hook_key(self, key: str, on_press: Callable[[], None], on_release: Callable[[], None]):
        kb = self._kb

        def cb(event):
            if event.event_type == kb.KEY_DOWN:
                on_press()
            else:
                on_release()

        return kb.hook_key(key, cb)

    def unhook(self, handle) -> None:
        self._kb.unhook(handle)


class HotkeyListener:
    def __init__(self, hotkeys: dict[str, str], on_start: Callable[[str], None],
                 on_end: Callable[[str], None], backend=None):
        self._hotkeys = dict(hotkeys)
        self._on_start = on_start
        self._on_end = on_end
        self._backend = backend
        self._handles: dict[str, object] = {}
        self._down: set[str] = set()
        self._lock = threading.RLock()

    def start(self) -> None:
        if self._backend is None:
            self._backend = KeyboardBackend()
        with self._lock:
            self._register()

    def _register(self) -> None:
        # Aynı tuş iki moda atanmışsa son atanan kazanır.
        by_key = {key: mode for mode, key in self._hotkeys.items()}
        for key, mode in by_key.items():
            self._handles[mode] = self._backend.hook_key(
                key, lambda m=mode: self._press(m), lambda m=mode: self._release(m))

    def _unregister(self) -> None:
        for handle in self._handles.values():
            self._backend.unhook(handle)
        self._handles.clear()
        pressed, self._down = self._down, set()
        for mode in pressed:  # basılı kalan mod takılı kalmasın
            self._on_end(mode)

    def _press(self, mode: str) -> None:
        with self._lock:
            if mode in self._down:
                return  # key-repeat
            self._down.add(mode)
        self._on_start(mode)

    def _release(self, mode: str) -> None:
        with self._lock:
            if mode not in self._down:
                return
            self._down.discard(mode)
        self._on_end(mode)

    def update_hotkeys(self, new_hotkeys: dict[str, str]) -> None:
        with self._lock:
            self._unregister()
            self._hotkeys = dict(new_hotkeys)
            self._register()

    def stop(self) -> None:
        with self._lock:
            self._unregister()
