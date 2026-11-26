"""Küçük durum/seviye penceresi (tkinter). Odağı çalmaz; Tk kendi thread'inde çalışır.

Saf mantık (`ViewModel`, `STYLES`) tk'den bağımsızdır ve ayrıca test edilir.
"""
from dataclasses import dataclass
import logging
import queue
import threading
import time

log = logging.getLogger(__name__)

MESSAGE_TTL_S = 4.0
LEVEL_DECAY = 0.85  # her tick'te seviye çubuğu bu oranda söner
TICK_MS = 50
WIDTH, HEIGHT = 300, 48

# durum → (arka plan rengi, metin)
STYLES = {
    "loading": ("#e6be1e", "Model yükleniyor…"),
    "idle": ("#2c3e5c", "Hazır – F8 basılı tut"),
    "recording": ("#c62828", "Kayıt"),
    "processing": ("#6a4fb3", "Yazıya çevriliyor…"),
}
MESSAGE_COLOR = "#37474f"


def format_elapsed(seconds: float) -> str:
    s = max(0, int(seconds))
    return f"{s // 60}:{s % 60:02d}"


@dataclass
class View:
    color: str
    text: str
    show_level: bool
    level: float


class ViewModel:
    """Durum, mesaj ve seviyeyi tutar; zamanı dışarıdan alır (test edilebilir)."""

    def __init__(self, ttl: float = MESSAGE_TTL_S):
        self.ttl = ttl
        self.state = "loading"
        self.level = 0.0
        self._message = ""
        self._message_until = 0.0
        self._rec_started = 0.0

    def set_state(self, state: str, now: float) -> None:
        if state == "recording" and self.state != "recording":
            self._rec_started = now
            self.level = 0.0
        self.state = state if state in STYLES else "idle"

    def set_level(self, level: float) -> None:
        self.level = max(self.level, min(1.0, max(0.0, level)))

    def show_message(self, text: str, now: float) -> None:
        self._message = text
        self._message_until = now + self.ttl

    def decay(self) -> None:
        self.level *= LEVEL_DECAY

    def view(self, now: float) -> View:
        if self.state == "recording":
            color, label = STYLES["recording"]
            text = f"{label} {format_elapsed(now - self._rec_started)}"
            return View(color, text, True, self.level)
        if self._message and now < self._message_until:
            return View(MESSAGE_COLOR, self._message, False, 0.0)
        color, text = STYLES[self.state]
        return View(color, text, False, 0.0)


# --- Windows: pencerenin odağı çalmasını engelle -----------------------------------

GWL_EXSTYLE = -20
WS_EX_NOACTIVATE = 0x08000000
WS_EX_TOOLWINDOW = 0x00000080
GA_ROOT = 2


def _make_noactivate(widget) -> None:
    try:
        import ctypes
        user32 = ctypes.windll.user32
        hwnd = user32.GetAncestor(widget.winfo_id(), GA_ROOT) or widget.winfo_id()
        style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW)
    except Exception:
        log.exception("NOACTIVATE stili verilemedi")


class Arayuz:
    def __init__(self, visible: bool = True):
        self._q: queue.Queue = queue.Queue()
        self._vm = ViewModel()
        self._visible = visible
        self._thread: threading.Thread | None = None
        self._root = None
        self._canvas = None

    # --- thread-safe API (her thread'den çağrılabilir) ---
    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="arayuz", daemon=True)
        self._thread.start()

    def set_state(self, state: str) -> None:
        self._q.put(("state", state))

    def set_level(self, level: float) -> None:
        self._q.put(("level", level))

    def show_message(self, text: str) -> None:
        self._q.put(("message", text))

    def show(self) -> None:
        self._q.put(("show", None))

    def hide(self) -> None:
        self._q.put(("hide", None))

    def toggle(self) -> None:
        self._q.put(("toggle", None))

    def stop(self) -> None:
        self._q.put(("stop", None))

    # --- Tk thread'i ---
    def _run(self) -> None:
        try:
            import tkinter as tk
            root = tk.Tk()
            root.overrideredirect(True)
            root.attributes("-topmost", True)
            root.attributes("-alpha", 0.9)
            x = (root.winfo_screenwidth() - WIDTH) // 2
            y = root.winfo_screenheight() - HEIGHT - 90
            root.geometry(f"{WIDTH}x{HEIGHT}+{x}+{y}")
            canvas = tk.Canvas(root, width=WIDTH, height=HEIGHT, highlightthickness=0, bd=0)
            canvas.pack(fill="both", expand=True)
            root.update_idletasks()
            _make_noactivate(root)
            if not self._visible:
                root.withdraw()
            self._root, self._canvas = root, canvas
            root.after(TICK_MS, self._tick)
            root.mainloop()
        except Exception:
            log.exception("Arayüz penceresi açılamadı; pencere olmadan devam")
        finally:
            self._root = None

    def _tick(self) -> None:
        root = self._root
        if root is None:
            return
        now = time.monotonic()
        try:
            while True:
                kind, val = self._q.get_nowait()
                if kind == "state":
                    self._vm.set_state(val, now)
                elif kind == "level":
                    self._vm.set_level(val)
                elif kind == "message":
                    self._vm.show_message(val, now)
                elif kind == "show":
                    self._set_visible(True)
                elif kind == "hide":
                    self._set_visible(False)
                elif kind == "toggle":
                    self._set_visible(not self._visible)
                elif kind == "stop":
                    root.destroy()
                    return
        except queue.Empty:
            pass
        self._draw(self._vm.view(now))
        self._vm.decay()
        root.after(TICK_MS, self._tick)

    def _set_visible(self, visible: bool) -> None:
        self._visible = visible
        if visible:
            self._root.deiconify()
            _make_noactivate(self._root)
        else:
            self._root.withdraw()

    def _draw(self, v: View) -> None:
        c = self._canvas
        c.delete("all")
        c.configure(bg=v.color)
        if v.show_level:
            c.create_text(12, 14, text=v.text, anchor="w", fill="white", font=("Segoe UI", 10, "bold"))
            c.create_rectangle(12, 30, WIDTH - 12, 40, fill="#7f1d1d", outline="")
            c.create_rectangle(12, 30, 12 + (WIDTH - 24) * v.level, 40, fill="#ffffff", outline="")
        else:
            c.create_text(WIDTH // 2, HEIGHT // 2, text=v.text, fill="white", font=("Segoe UI", 10))
