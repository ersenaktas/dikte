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

from dikte.config import DEFAULT_HOTKEYS, normalize_window_mode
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
MESSAGE_MAX_WIDTH = 460  # uzun mesajda pencerenin büyüyebileceği genişlik (ölçek 1.0)
MESSAGE_MAX_LINES = 3  # daha uzun mesaj "…" ile kısaltılır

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
    message: bool = False  # geçici mesaj: uzunsa satırlara sarılır, pencere büyür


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
            return View(MESSAGE_COLOR, self._message, False, 0.0, tema.TEXT, message=True)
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

    auto: nokta yalnız `idle` + aktif mesaj yok + `after_s` sessizlikten sonra; başka her
    durumda pencere hemen genişler. box: asla nokta. dot: hep nokta; yalnız aktif mesaj
    sürerken (kayıt dışında) kutuya genişler.
    """

    def __init__(self, after_s: float = IDLE_DOT_AFTER_S, auto_dot: bool = True,
                 mode: str | None = None):
        self.after_s = after_s
        self.mode = normalize_window_mode(mode) if mode else ("auto" if auto_dot else "box")
        self._quiet_since: float | None = None

    @property
    def auto_dot(self) -> bool:
        return self.mode == "auto"

    def set_mode(self, mode: str, now: float) -> None:
        mode = normalize_window_mode(mode)
        if mode == "auto" and self.mode != "auto":
            self._quiet_since = None  # açılınca süre baştan başlasın
        self.mode = mode

    def set_auto_dot(self, value: bool, now: float) -> None:
        self.set_mode("auto" if value else "box", now)

    def update(self, state: str, message_active: bool, now: float) -> bool:
        """True ise pencere nokta olmalı."""
        if self.mode == "dot":
            return state == "recording" or not message_active
        if state != "idle" or message_active:
            self._quiet_since = None
            return False
        if self._quiet_since is None:
            self._quiet_since = now
        return self.mode == "auto" and now - self._quiet_since >= self.after_s


def next_mode_on_double_click(mode: str) -> str:
    """Çift tık: auto <-> box; dot iken auto."""
    return "box" if mode == "auto" else "auto"


# durum -> (dolgu, ortadaki nokta, halka); tepsi simgesiyle aynı dil
_DOT_COLORS = {
    "idle": (tema.BG_BOTTOM, tema.ACCENT, tema.BORDER),
    "recording": (tema.DANGER, "#ffffff", tema.lerp_color(tema.DANGER, "#ffffff", 0.35)),
    "loading": (tema.ACCENT, tema.BG_TOP, tema.lerp_color(tema.ACCENT, "#ffffff", 0.35)),
    "processing": (tema.CHIP, tema.ACCENT, tema.CHIP_BORDER),
}


def dot_colors(state: str) -> tuple[str, str, str]:
    """Nokta modunda duruma göre (dolgu, merkez nokta, halka) renkleri; bilinmeyen -> idle."""
    return _DOT_COLORS.get(state, _DOT_COLORS["idle"])


def _split_word(word: str, measure, max_width: int) -> list[str]:
    """Tek başına sığmayan sözcüğü (ör. adres) karakterlerden böler."""
    parts, cur = [], ""
    for ch in word:
        if cur and measure(cur + ch) > max_width:
            parts.append(cur)
            cur = ch
        else:
            cur += ch
    return parts + ([cur] if cur else [])


def wrap_text(text: str, measure, max_width: int) -> list[str]:
    """Sözcük sınırından satırlara böler; measure(metin) -> piksel genişliği."""
    lines, cur = [], ""
    for word in text.split():
        pieces = _split_word(word, measure, max_width) if measure(word) > max_width else [word]
        for piece in pieces:
            cand = f"{cur} {piece}" if cur else piece
            if cur and measure(cand) > max_width:
                lines.append(cur)
                cur = piece
            else:
                cur = cand
    return lines + ([cur] if cur else [])


def truncate_lines(lines: list[str], measure, max_width: int, max_lines: int) -> list[str]:
    """En çok max_lines satır; fazlası atılır, son satır "…" ile biter."""
    if len(lines) <= max_lines:
        return lines
    last = lines[max_lines - 1]
    while last and measure(last + "…") > max_width:
        last = last[:-1]
    return lines[:max_lines - 1] + [last.rstrip() + "…"]


def message_layout(text: str, measure, line_height: int,
                   scale: float = 1.0) -> tuple[list[str], int, int]:
    """Mesajın satırları ve pencere boyutu (w, h). Önce normal genişlikte iki-üç satıra
    sarılır (yükseklik büyür); sığmazsa genişlik MESSAGE_MAX_WIDTH'e kadar büyür; o da
    yetmezse son satır "…" ile kısalır. Kısa mesajda boyut normal kalır."""
    base_w, base_h = int(WIDTH * scale), int(HEIGHT * scale)
    pad, vpad = int(12 * scale), int(8 * scale)
    for width in (base_w, max(base_w, int(MESSAGE_MAX_WIDTH * scale))):
        lines = wrap_text(text, measure, width - 2 * pad)
        if len(lines) <= MESSAGE_MAX_LINES:
            break
    lines = truncate_lines(lines, measure, width - 2 * pad, MESSAGE_MAX_LINES) or [""]
    if width > base_w:
        width = max(base_w, min(width, max(measure(line) for line in lines) + 2 * pad))
    return lines, width, max(base_h, len(lines) * line_height + 2 * vpad)


def grow_geometry(x: int, y: int, w: int, h: int, new_w: int, new_h: int,
                  screen_w: int, screen_h: int) -> tuple[int, int]:
    """Normal pencerenin (x, y, w, h) merkezi sabit kalacak şekilde büyümüş pencerenin
    sol-üst köşesi (ekrana sığar)."""
    cx, cy = x + w // 2, y + h // 2
    return clamp_position(cx - new_w // 2, cy - new_h // 2, screen_w, screen_h, new_w, new_h)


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


def save_position(path: Path | None, x: int, y: int, scale: float = 1.0) -> None:
    """x, y her zaman GENİŞLEMİŞ pencerenin sol-üst köşesidir (nokta modunda da)."""
    if path is None:
        return
    try:
        Path(path).write_text(json.dumps({"x": x, "y": y, "scale": scale}),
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


def _window_pid(hwnd: int) -> int:
    try:
        import ctypes
        import ctypes.wintypes
        pid = ctypes.wintypes.DWORD()
        ctypes.windll.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        return int(pid.value)
    except Exception:
        return 0


def should_give_back(prev: int, current: int, prev_pid: int, current_pid: int, my_pid: int) -> bool:
    """Odak bizim sürecimizdeki bir pencereye geçtiyse ve önceki pencere başka bir sürece
    aitse geri verilmeli (Tk ilk açılışta odağı kendi gizli/sarmalayıcı penceresine alabilir)."""
    return bool(prev) and prev != current and current_pid == my_pid and prev_pid != my_pid


def _give_back_focus(widget, prev: int) -> None:
    """Pencerenin göstermesi sırasında odak bize geçtiyse önceki pencereye geri ver."""
    try:
        import ctypes
        import os
        user32 = ctypes.windll.user32
        current = int(user32.GetForegroundWindow())
        if should_give_back(prev, current, _window_pid(prev), _window_pid(current), os.getpid()):
            user32.SetForegroundWindow(prev)
    except Exception:
        log.exception("Odak geri verilemedi")


def _set_window_visible(widget, visible: bool, prev: int | None = None) -> None:
    """Pencereyi etkinleştirmeden göster/gizle (Tk deiconify odağı çalıyor). prev: odağın
    geri verileceği pencere (verilmezse şu anki ön plan penceresi)."""
    prev = _foreground() if prev is None else prev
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
                 on_settings=None, idle_dot_after_s: float = IDLE_DOT_AFTER_S,
                 mode: str = "auto", on_mode_changed=None):
        self._pos_path = pos_path  # sürüklenen pencerenin konumu burada saklanır
        self._on_settings = on_settings  # sağ tıklayınca çağrılır
        self._on_mode_changed = on_mode_changed  # çift tıkla değişince: ayarı kalıcılaştır, menüyü yenile
        self._q: queue.Queue = queue.Queue()
        self._vm = ViewModel()
        self._visible = visible
        self._thread: threading.Thread | None = None
        self._root = None
        self._canvas = None
        self._scale = 1.0
        self._change_scale = None
        self._mode_lock = threading.Lock()
        self._mode = normalize_window_mode(mode)  # tepsi menüsü Tk açılmadan da okuyabilsin
        self._dots = DotController(idle_dot_after_s, mode=self._mode)
        self._dot_mode = False  # pencere şu an nokta mı
        self._set_dot_mode = None  # Tk thread'inde tanımlanır
        self._set_size = None  # Tk thread'inde tanımlanır: mesaj için büyümüş boyut
        self._save = None
        self._fonts: dict = {}
        self._layout_cache: tuple | None = None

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

    @property
    def mode(self) -> str:
        """Görünüm modu: auto / box / dot (tepsi menüsündeki işaret için)."""
        return self._mode

    def set_mode(self, mode: str) -> None:
        """Görünüm modunu değiştirir (Ayarlar/tepsi). Değer hemen güncellenir, pencere Tk
        thread'inde kuyruktan uygulanır. Kalıcılık çağırana aittir."""
        mode = normalize_window_mode(mode)
        with self._mode_lock:
            self._mode = mode
        self._q.put(("mode", mode))

    def stop(self) -> None:
        self._q.put(("stop", None))

    # --- Tk thread'i ---
    def _run(self) -> None:
        # Ön plan penceresi Tk oluşturulmadan ÖNCE alınır: tk.Tk() odağı hemen kendine
        # çekebiliyor; sonradan alınırsa geri verilecek pencere bizimki olurdu.
        prev_foreground = _foreground()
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
            extra = {"size": None}  # uzun mesajda büyümüş (w, h); pos'a/kayda hiç girmez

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
                    cw, ch = extra["size"] or (nw, nh)
                    x, y = (grow_geometry(pos[0], pos[1], nw, nh, cw, ch, sw, sh)
                            if (cw, ch) != (nw, nh) else pos)
                    root.geometry(f"{cw}x{ch}+{x}+{y}")
                    canvas.configure(width=cw, height=ch)

            def set_size(size):
                """Mesaj için geçici boyut (None: normal); merkez sabit kalır."""
                if size == extra["size"]:
                    return
                extra["size"] = size
                if not self._dot_mode:
                    apply_geometry()

            def set_dot_mode(dot: bool):
                if dot == self._dot_mode:
                    return
                if not dot:  # genişlerken merkez sabit: pos'u noktanın bugünkü yerinden türet
                    nw, nh = dims()
                    pos[0], pos[1] = expand_geometry(root.winfo_x(), root.winfo_y(), nw, nh,
                                                     dot_size(), sw, sh)
                else:
                    extra["size"] = None  # noktaya inerken mesaj boyutu unutulur
                self._dot_mode = dot
                apply_geometry()

            def save():
                save_position(self._pos_path, pos[0], pos[1], self._scale)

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
                    nw, nh = dims()
                    cw, ch = extra["size"] or (nw, nh)
                    nx, ny = clamp_position(e.x_root - drag["dx"], e.y_root - drag["dy"],
                                            sw, sh, cw, ch)
                    root.geometry(f"+{nx}+{ny}")
                    # kalıcı konum hep normal boyutlu pencereninki (merkezden geri hesap)
                    pos[0], pos[1] = clamp_position(nx + cw // 2 - nw // 2, ny + ch // 2 - nh // 2,
                                                    sw, sh, nw, nh)

            def on_release(_e):
                save()

            def on_double(_e):  # çift tık: auto <-> box (dot iken auto)
                with self._mode_lock:
                    self._mode = next_mode_on_double_click(self._mode)
                    value = self._mode
                self._dots.set_mode(value, time.monotonic())
                if self._on_mode_changed:
                    try:
                        self._on_mode_changed(value)
                    except Exception:
                        log.exception("Pencere modu değişikliği bildirilemedi")

            def change_scale(direction: int):  # +1 büyüt, -1 küçült
                self._scale = clamp_scale(self._scale + direction * SCALE_STEP)
                pos[0], pos[1] = clamp_position(pos[0], pos[1], sw, sh, *dims())
                apply_geometry()
                save()

            self._change_scale = change_scale
            self._set_dot_mode = set_dot_mode
            self._set_size = set_size
            self._save = save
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
                _set_window_visible(root, True, prev_foreground)
            else:
                for delay in (50, 200, 600):  # gizli açılışta da Tk odağı almış olabilir
                    root.after(delay, lambda: _give_back_focus(root, prev_foreground))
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
                elif kind == "mode":
                    self._dots.set_mode(val, now)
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
            self._draw_dot(c, max(16, int(DOT_SIZE * k)), self._vm.state)
            return
        w, h = int(WIDTH * k), int(HEIGHT * k)
        pad, size = int(12 * k), max(7, int(10 * k))
        text = v.text
        if v.message:
            lines, w, h = self._message_layout(v.text, size, k)
            text = "\n".join(lines)
        if self._set_size:
            self._set_size((w, h) if (w, h) != (int(WIDTH * k), int(HEIGHT * k)) else None)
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
            c.create_text(w // 2, h // 2, text=text, fill=v.fg, justify="center",
                          font=(tema.FONT_FAMILY, size))
            if v.dot:
                d = max(3, int(4 * k))
                cx, cy = pad + d, h // 2
                c.create_oval(cx - d, cy - d, cx + d, cy + d, fill=tema.ACCENT, outline="")

    def _message_layout(self, text: str, size: int, k: float):
        """message_layout + yazı tipi ölçümü; her tick'te yeniden ölçmemek için önbellekli."""
        key = (text, size, k)
        if self._layout_cache and self._layout_cache[0] == key:
            return self._layout_cache[1]
        font = self._fonts.get(size)
        if font is None:
            from tkinter import font as tkfont
            font = self._fonts[size] = tkfont.Font(root=self._root, family=tema.FONT_FAMILY,
                                                   size=size)
        result = message_layout(text, font.measure, font.metrics("linespace"), k)
        self._layout_cache = (key, result)
        return result

    @staticmethod
    def _draw_dot(c, d: int, state: str = "idle") -> None:
        """Tepsi simgesine benzer nokta: duruma göre renkli daire, ortada küçük nokta."""
        fill, mark, ring = dot_colors(state)
        c.delete("all")
        c.create_oval(1, 1, d - 2, d - 2, fill=fill, outline=ring, width=2)
        r = max(3, d // 5)
        m = d // 2
        c.create_oval(m - r, m - r, m + r, m + r, fill=mark, outline="")
