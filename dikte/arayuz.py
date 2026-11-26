"""Küçük durum/seviye penceresi (tkinter). Odağı çalmaz; Tk kendi thread'inde çalışır.

Saf mantık (`ViewModel`, `STYLES`) tk'den bağımsızdır ve ayrıca test edilir.
"""
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
import json
import logging
import queue
import threading
import time

from dikte.config import DEFAULT_HOTKEYS
from dikte import tema
from dikte.i18n import t

log = logging.getLogger(__name__)

MESSAGE_TTL_S = 4.0
LEVEL_DECAY = 0.85  # her tick'te seviye çubuğu bu oranda söner
TICK_MS = 50
WIDTH, HEIGHT = 300, 48  # ölçek 1.0'daki boyut
SCALE_MIN, SCALE_MAX, SCALE_STEP = 0.6, 2.5, 0.1  # fare tekerleği ile büyütme/küçültme
DOT_SIZE = 28  # nokta modunun çapı (ölçek 1.0)
IDLE_DOT_AFTER_S = 6.0  # boşta + mesajsız bu kadar süre sonra pencere noktaya iner

_STYLE_COLORS = {"loading": tema.ACCENT, "idle": tema.BG_BOTTOM, "recording": tema.DANGER,
                 "processing": tema.CHIP}
# durum → yazı rengi (sarı zeminde koyu lacivert, diğerlerinde beyaz)
_STYLE_FG = {"loading": tema.BG_TOP, "idle": tema.TEXT, "recording": tema.TEXT,
             "processing": tema.TEXT}
KEY_COLOR = "#010203"  # -transparentcolor anahtarı: yuvarlak köşelerin dışı saydam olur
CORNER_RADIUS = 14  # ölçek 1.0'daki köşe yarıçapı


class _Styles(Mapping):
    """durum → (arka plan rengi, metin); metin her okumada etkin arayüz dilinden gelir."""

    def __getitem__(self, state: str) -> tuple[str, str]:
        color = _STYLE_COLORS[state]
        return color, t(f"status.{state}", key=DEFAULT_HOTKEYS["dictate"].upper())

    def __iter__(self):
        return iter(_STYLE_COLORS)

    def __len__(self) -> int:
        return len(_STYLE_COLORS)


STYLES = _Styles()
MESSAGE_COLOR = tema.CARD


def format_elapsed(seconds: float) -> str:
    s = max(0, int(seconds))
    return f"{s // 60}:{s % 60:02d}"


@dataclass
class View:
    color: str
    text: str
    show_level: bool
    level: float
    fg: str = tema.TEXT
    dot: bool = False  # boştayken sol başta küçük sarı nokta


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

    def message_active(self, now: float) -> bool:
        return bool(self._message) and now < self._message_until

    def view(self, now: float) -> View:
        if self.state == "recording":
            color, label = STYLES["recording"]
            text = f"{label} {format_elapsed(now - self._rec_started)}"
            return View(color, text, True, self.level, _STYLE_FG["recording"])
        if self._message and now < self._message_until:
            return View(MESSAGE_COLOR, self._message, False, 0.0, tema.TEXT)
        color, text = STYLES[self.state]
        return View(color, text, False, 0.0, _STYLE_FG[self.state], self.state == "idle")


def rounded_points(w: int, h: int, r: int, inset: int = 0) -> list[int]:
    """Yuvarlatılmış dikdörtgenin köşe noktaları (`create_polygon(..., smooth=True)` için)."""
    x0, y0, x1, y1 = inset, inset, w - 1 - inset, h - 1 - inset
    r = max(0, min(r, (x1 - x0) // 2, (y1 - y0) // 2))
    return [x0 + r, y0, x1 - r, y0, x1, y0, x1, y0 + r, x1, y1 - r, x1, y1, x1 - r, y1,
            x0 + r, y1, x0, y1, x0, y1 - r, x0, y0 + r, x0, y0]


def clamp_position(x: int, y: int, screen_w: int, screen_h: int,
                   w: int = WIDTH, h: int = HEIGHT) -> tuple[int, int]:
    """Pencereyi ekran içinde tutar (ekran değişmişse kaybolmasın)."""
    return (max(0, min(x, screen_w - w)), max(0, min(y, screen_h - h)))


def dot_geometry(expanded_x: int, expanded_y: int, w: int, h: int, dot_size: int,
                 screen_w: int, screen_h: int) -> tuple[int, int]:
    """Genişlemiş pencerenin merkezi sabit kalacak şekilde noktanın sol-üst köşesi (ekrana sığar)."""
    cx, cy = expanded_x + w // 2, expanded_y + h // 2
    return clamp_position(cx - dot_size // 2, cy - dot_size // 2, screen_w, screen_h,
                          dot_size, dot_size)


def expand_geometry(dot_x: int, dot_y: int, w: int, h: int, dot_size: int,
                    screen_w: int, screen_h: int) -> tuple[int, int]:
    """`dot_geometry`'nin tersi: nokta merkezi sabit, genişlemiş pencerenin sol-üst köşesi (ekrana sığar)."""
    cx, cy = dot_x + dot_size // 2, dot_y + dot_size // 2
    return clamp_position(cx - w // 2, cy - h // 2, screen_w, screen_h, w, h)


class DotController:
    """Pencerenin ne zaman noktaya ineceğini belirler; zamanı dışarıdan alır (test edilebilir).

    Nokta yalnız `idle` + aktif mesaj yok + `auto_dot` açıkken ve bu sessizlik `after_s`
    sürdüyse olur. Başka her durumda pencere hemen genişler.
    """

    def __init__(self, after_s: float = IDLE_DOT_AFTER_S, auto_dot: bool = True):
        self.after_s = after_s
        self.auto_dot = auto_dot
        self._quiet_since: float | None = None

    def set_auto_dot(self, value: bool, now: float) -> None:
        if value and not self.auto_dot:
            self._quiet_since = None  # açılınca süre baştan başlasın
        self.auto_dot = value

    def update(self, state: str, message_active: bool, now: float) -> bool:
        """True ise pencere nokta olmalı."""
        if state != "idle" or message_active:
            self._quiet_since = None
            return False
        if self._quiet_since is None:
            self._quiet_since = now
        return self.auto_dot and now - self._quiet_since >= self.after_s


def clamp_scale(scale: float) -> float:
    return round(max(SCALE_MIN, min(SCALE_MAX, scale)), 2)


def load_position(path: Path | None) -> tuple[int, int] | None:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return int(data["x"]), int(data["y"])
    except Exception:
        return None


def load_scale(path: Path | None) -> float:
    try:
        return clamp_scale(float(json.loads(Path(path).read_text(encoding="utf-8"))["scale"]))
    except Exception:
        return 1.0


def load_auto_dot(path: Path | None) -> bool:
    """Eski dosyalarda alan yoksa (ya da dosya yoksa) varsayılan açık."""
    try:
        v = json.loads(Path(path).read_text(encoding="utf-8"))["auto_dot"]
        return v if isinstance(v, bool) else True
    except Exception:
        return True


def save_position(path: Path | None, x: int, y: int, scale: float = 1.0,
                  auto_dot: bool = True) -> None:
    """x, y her zaman GENİŞLEMİŞ pencerenin sol-üst köşesidir (nokta modunda da)."""
    if path is None:
        return
    try:
        Path(path).write_text(json.dumps({"x": x, "y": y, "scale": scale, "auto_dot": auto_dot}),
                              encoding="utf-8")
    except OSError:
        log.exception("Pencere konumu kaydedilemedi")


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


SW_HIDE = 0
SW_SHOWNOACTIVATE = 4


def _foreground() -> int:
    try:
        import ctypes
        return int(ctypes.windll.user32.GetForegroundWindow())
    except Exception:
        return 0


def _give_back_focus(widget, prev: int) -> None:
    """Pencerenin göstermesi sırasında odak bize geçtiyse önceki pencereye geri ver."""
    try:
        import ctypes
        user32 = ctypes.windll.user32
        hwnd = user32.GetAncestor(widget.winfo_id(), GA_ROOT) or widget.winfo_id()
        if prev and prev != hwnd and user32.GetForegroundWindow() == hwnd:
            user32.SetForegroundWindow(prev)
    except Exception:
        log.exception("Odak geri verilemedi")


def _set_window_visible(widget, visible: bool) -> None:
    """Pencereyi etkinleştirmeden göster/gizle (Tk deiconify odağı çalıyor)."""
    prev = _foreground()
    try:
        import ctypes
        user32 = ctypes.windll.user32
        hwnd = user32.GetAncestor(widget.winfo_id(), GA_ROOT) or widget.winfo_id()
        user32.ShowWindow(hwnd, SW_SHOWNOACTIVATE if visible else SW_HIDE)
    except Exception:
        log.exception("Pencere gösterilemedi/gizlenemedi")
        return
    # Tk, pencere haritalanınca odağı sonradan isteyebilir; olay döngüsü işledikten sonra kontrol et.
    for delay in (50, 200, 600):
        widget.after(delay, lambda: _give_back_focus(widget, prev))


class Arayuz:
    def __init__(self, visible: bool = True, pos_path: Path | None = None,
                 on_settings=None, idle_dot_after_s: float = IDLE_DOT_AFTER_S):
        self._pos_path = pos_path  # sürüklenen pencerenin konumu burada saklanır
        self._on_settings = on_settings  # sağ tıklayınca çağrılır
        self._q: queue.Queue = queue.Queue()
        self._vm = ViewModel()
        self._visible = visible
        self._thread: threading.Thread | None = None
        self._root = None
        self._canvas = None
        self._scale = 1.0
        self._change_scale = None
        self._dots = DotController(idle_dot_after_s)
        self._dot_mode = False  # pencere şu an nokta mı
        self._set_dot_mode = None  # Tk thread'inde tanımlanır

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

    def resize(self, direction: int) -> None:
        """+1 büyüt, -1 küçült."""
        self._q.put(("scale", direction))

    def stop(self) -> None:
        self._q.put(("stop", None))

    # --- Tk thread'i ---
    def _run(self) -> None:
        try:
            import tkinter as tk
            root = tk.Tk()
            root.withdraw()  # NOACTIVATE stili verilmeden görünürse odağı çalar
            root.overrideredirect(True)
            root.attributes("-topmost", True)
            root.attributes("-alpha", 0.9)
            sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
            saved = load_position(self._pos_path)
            self._scale = load_scale(self._pos_path)
            self._dots.set_auto_dot(load_auto_dot(self._pos_path), 0.0)
            w, h = int(WIDTH * self._scale), int(HEIGHT * self._scale)
            pos = list(clamp_position(*saved, sw, sh, w, h) if saved else (
                (sw - w) // 2, sh - h - 90))  # GENİŞLEMİŞ pencerenin sol-üst köşesi (kalıcı olan)
            root.geometry(f"{w}x{h}+{pos[0]}+{pos[1]}")
            root.configure(bg=KEY_COLOR)
            root.attributes("-transparentcolor", KEY_COLOR)
            canvas = tk.Canvas(root, width=w, height=h, highlightthickness=0, bd=0,
                               bg=KEY_COLOR, cursor="fleur")
            canvas.pack(fill="both", expand=True)
            drag = {"dx": 0, "dy": 0}

            def dims():
                return int(WIDTH * self._scale), int(HEIGHT * self._scale)

            def dot_size():
                return max(16, int(DOT_SIZE * self._scale))

            def apply_geometry():
                """pos (genişlemiş) ve kipten pencere geometrisini kurar."""
                nw, nh = dims()
                if self._dot_mode:
                    d = dot_size()
                    dx, dy = dot_geometry(pos[0], pos[1], nw, nh, d, sw, sh)
                    root.geometry(f"{d}x{d}+{dx}+{dy}")
                    canvas.configure(width=d, height=d)
                else:
                    root.geometry(f"{nw}x{nh}+{pos[0]}+{pos[1]}")
                    canvas.configure(width=nw, height=nh)

            def set_dot_mode(dot: bool):
                if dot == self._dot_mode:
                    return
                if not dot:  # genişlerken merkez sabit: pos'u noktanın bugünkü yerinden türet
                    nw, nh = dims()
                    pos[0], pos[1] = expand_geometry(root.winfo_x(), root.winfo_y(), nw, nh,
                                                     dot_size(), sw, sh)
                self._dot_mode = dot
                apply_geometry()

            def save():
                save_position(self._pos_path, pos[0], pos[1], self._scale, self._dots.auto_dot)

            def on_press(e):
                drag["dx"], drag["dy"] = e.x_root - root.winfo_x(), e.y_root - root.winfo_y()

            def on_motion(e):
                if self._dot_mode:
                    d = dot_size()
                    nx, ny = clamp_position(e.x_root - drag["dx"], e.y_root - drag["dy"],
                                            sw, sh, d, d)
                    root.geometry(f"+{nx}+{ny}")
                    nw, nh = dims()
                    pos[0], pos[1] = expand_geometry(nx, ny, nw, nh, d, sw, sh)
                else:
                    pos[0], pos[1] = clamp_position(e.x_root - drag["dx"], e.y_root - drag["dy"],
                                                    sw, sh, *dims())
                    root.geometry(f"+{pos[0]}+{pos[1]}")

            def on_release(_e):
                save()

            def on_double(_e):  # çift tık: otomatik nokta tercihini aç/kapat
                self._dots.set_auto_dot(not self._dots.auto_dot, time.monotonic())
                save()

            def change_scale(direction: int):  # +1 büyüt, -1 küçült
                self._scale = clamp_scale(self._scale + direction * SCALE_STEP)
                pos[0], pos[1] = clamp_position(pos[0], pos[1], sw, sh, *dims())
                apply_geometry()
                save()

            self._change_scale = change_scale
            self._set_dot_mode = set_dot_mode
            # fare tekerleği: yukarı büyüt, aşağı küçült
            canvas.bind("<MouseWheel>", lambda e: change_scale(1 if e.delta > 0 else -1))
            canvas.bind("<ButtonPress-1>", on_press)
            canvas.bind("<B1-Motion>", on_motion)
            canvas.bind("<ButtonRelease-1>", on_release)
            canvas.bind("<Double-Button-1>", on_double)
            if self._on_settings:
                canvas.bind("<Button-3>", lambda _e: self._on_settings())  # sağ tık → Ayarlar
            root.update_idletasks()
            _make_noactivate(root)
            if self._visible:
                _set_window_visible(root, True)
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
                elif kind == "scale" and self._change_scale:
                    self._change_scale(val)
                elif kind == "stop":
                    root.destroy()
                    return
        except queue.Empty:
            pass
        dot = self._dots.update(self._vm.state, self._vm.message_active(now), now)
        if self._set_dot_mode:
            self._set_dot_mode(dot)
        self._draw(self._vm.view(now))
        self._vm.decay()
        root.after(TICK_MS, self._tick)

    def _set_visible(self, visible: bool) -> None:
        self._visible = visible
        _set_window_visible(self._root, visible)

    def _draw(self, v: View) -> None:
        c, k = self._canvas, self._scale
        if self._dot_mode:
            self._draw_dot(c, max(16, int(DOT_SIZE * k)))
            return
        w, h = int(WIDTH * k), int(HEIGHT * k)
        pad, size = int(12 * k), max(7, int(10 * k))
        c.delete("all")
        r = max(4, int(CORNER_RADIUS * k))
        c.create_polygon(rounded_points(w, h, r), smooth=True, fill=v.color,
                         outline=tema.lerp_color(v.color, "#ffffff", 0.35))
        if v.show_level:
            c.create_text(pad, int(14 * k), text=v.text, anchor="w", fill=v.fg,
                          font=(tema.FONT_FAMILY, size, "bold"))
            top, bottom = int(30 * k), int(40 * k)
            c.create_rectangle(pad, top, w - pad, bottom,
                               fill=tema.lerp_color(v.color, "#000000", 0.45), outline="")
            c.create_rectangle(pad, top, pad + (w - 2 * pad) * v.level, bottom,
                               fill=tema.TEXT, outline="")
        else:
            c.create_text(w // 2, h // 2, text=v.text, fill=v.fg,
                          font=(tema.FONT_FAMILY, size))
            if v.dot:
                d = max(3, int(4 * k))
                cx, cy = pad + d, h // 2
                c.create_oval(cx - d, cy - d, cx + d, cy + d, fill=tema.ACCENT, outline="")

    @staticmethod
    def _draw_dot(c, d: int) -> None:
        """Tepsi simgesine benzer nokta: lacivert daire, açık mavi halka, ortada sarı nokta."""
        c.delete("all")
        c.create_oval(1, 1, d - 2, d - 2, fill=tema.BG_BOTTOM, outline=tema.BORDER, width=2)
        r = max(3, d // 5)
        m = d // 2
        c.create_oval(m - r, m - r, m + r, m + r, fill=tema.ACCENT, outline="")
