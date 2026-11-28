"""Ortak görsel kimlik: tanıtım görselindeki lacivert + sarı palet.

Renk sabitleri tk'siz saf veridir. Pencereler için üç yardımcı vardır:

* `style_root(root)`: ana pencere zeminini boyar.
* `apply_ttk(root)`: ttk bileşenlerine koyu temayı uygular (pencere başına bir kez çağır).
* `style_text_widget(widget)`: klasik `tk.Text` (ve `tk.Listbox`) için renkleri ayarlar.

Metin/zemin çiftleri WCAG AA (>= 4.5:1) sağlar; bkz. tests/test_tema.py.
"""

import logging
from pathlib import Path

log = logging.getLogger(__name__)

FONT_FAMILY = "Segoe UI"

BG_TOP = "#101c34"        # zemin gradyanı üstü
BG_BOTTOM = "#1e3a6e"     # zemin gradyanı altı
BG = "#16284e"            # pencere zemini (düz): gradyanın orta tonu
ACCENT = "#ffc43d"        # vurgu sarısı
ACCENT_HOVER = "#ffd366"
ACCENT_PRESSED = "#e6ab1f"
ON_ACCENT = "#16284e"     # sarı zeminde metin
TEXT = "#ffffff"
TEXT_SOFT = "#becde8"     # ikincil metin
CARD = "#2f3f60"          # kart / mesaj zemini
CHIP = "#3a5488"          # etiket ve ikincil düğme dolgusu
CHIP_HOVER = "#4a66a0"
CHIP_BORDER = "#7892c4"
FIELD_BG = "#0e1a33"      # giriş alanı zemini
FIELD_FG = "#ffffff"
BORDER = "#7892c4"        # ince açık çerçeve
KEY_SHADOW = "#081228"
DANGER = "#d92d33"        # kayıt kırmızısı (beyaz metinle >= 4.5:1)
DANGER_TEXT = "#ff9ea2"   # koyu zeminde okunur hata metni
OK = "#4cc38a"            # koyu zeminde okunur başarı rengi
DISABLED_FG = "#a9b8d6"


def hex_to_rgb(color: str) -> tuple[int, int, int]:
    c = color.lstrip("#")
    return int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)


def rgb_to_hex(rgb) -> str:
    r, g, b = (max(0, min(255, int(v))) for v in rgb)
    return f"#{r:02x}{g:02x}{b:02x}"


def lerp_color(a: str, b: str, t: float) -> str:
    """a'dan b'ye t (0..1) oranında geçiş rengi."""
    ra, rb = hex_to_rgb(a), hex_to_rgb(b)
    return rgb_to_hex(tuple(x + (y - x) * t for x, y in zip(ra, rb)))


def _lin(v: int) -> float:
    s = v / 255
    return s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4


def luminance(color: str) -> float:
    r, g, b = (_lin(v) for v in hex_to_rgb(color))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast_ratio(fg: str, bg: str) -> float:
    """WCAG kontrast oranı (1..21)."""
    a, b = luminance(fg), luminance(bg)
    hi, lo = max(a, b), min(a, b)
    return (hi + 0.05) / (lo + 0.05)


def asset_path(name: str) -> Path:
    """`dikte/assets/<name>` yolu; çalışma dizininden bağımsızdır."""
    return Path(__file__).resolve().parent / "assets" / name


def set_window_icon(root) -> None:
    """Pencere (ve sonradan açılan Toplevel'ler) için dikte.ico'yu ayarlar; sorun olursa sessiz geçer."""
    try:
        icon = asset_path("dikte.ico")
        if icon.is_file():
            root.iconbitmap(default=str(icon))
    except Exception as exc:  # tk.TclError ya da Windows dışı platform
        log.debug("pencere ikonu ayarlanamadı: %s", exc)


def style_root(root) -> None:
    """Ana/üst düzey pencere zeminini temaya boyar (`Tk` ya da `Toplevel`)."""
    root.configure(bg=BG)


def style_text_widget(widget, **extra) -> None:
    """`tk.Text`/`tk.Listbox` gibi ttk olmayan alanları temaya boyar (koyu alan, sarı odak)."""
    opts = dict(bg=FIELD_BG, fg=FIELD_FG, insertbackground=ACCENT,
                selectbackground=CHIP, selectforeground=TEXT, relief="flat", bd=0,
                highlightthickness=1, highlightbackground=CHIP_BORDER,
                highlightcolor=ACCENT, font=(FONT_FAMILY, 10))
    opts.update(extra)
    widget.configure(**opts)


def apply_ttk(root) -> None:
    """ttk bileşenlerine koyu temayı uygular; pencere oluşturulduktan sonra bir kez çağır.

    Stiller: TFrame, TLabel (+ `Title.TLabel`, `Section.TLabel`, `Muted.TLabel`, `Error.TLabel`),
    TButton (sarı, varsayılan) ve `Secondary.TButton` (mavi), TEntry, TCombobox,
    TSpinbox, TCheckbutton, TRadiobutton, TProgressbar, TNotebook, TSeparator.
    Combobox açılır listesi için `option_add` de ayarlanır.
    """
    from tkinter import ttk
    s = ttk.Style(root)
    s.theme_use("clam")
    base = (FONT_FAMILY, 10)
    s.configure(".", background=BG, foreground=TEXT, font=base, bordercolor=CHIP_BORDER,
                lightcolor=BG, darkcolor=BG, troughcolor=FIELD_BG,
                focuscolor=ACCENT, insertcolor=ACCENT)
    s.configure("TFrame", background=BG)
    s.configure("TLabelframe", background=BG, bordercolor=CHIP_BORDER)
    s.configure("TLabelframe.Label", background=BG, foreground=ACCENT)
    s.configure("TLabel", background=BG, foreground=TEXT)
    s.configure("Title.TLabel", font=(FONT_FAMILY, 14, "bold"), foreground=ACCENT)
    s.configure("Section.TLabel", font=(FONT_FAMILY, 11, "bold"), foreground=ACCENT)
    s.configure("Muted.TLabel", foreground=TEXT_SOFT)
    s.configure("Error.TLabel", foreground=DANGER_TEXT)
    s.configure("TSeparator", background=CHIP_BORDER)

    s.configure("TButton", background=ACCENT, foreground=ON_ACCENT, bordercolor=ACCENT,
                lightcolor=ACCENT, darkcolor=ACCENT, focuscolor=ON_ACCENT,
                padding=(14, 6), font=(FONT_FAMILY, 10, "bold"), relief="flat")
    s.map("TButton", background=[("disabled", CARD), ("pressed", ACCENT_PRESSED),
                                 ("active", ACCENT_HOVER)],
          foreground=[("disabled", DISABLED_FG)],
          bordercolor=[("pressed", ACCENT_PRESSED), ("active", ACCENT_HOVER)],
          lightcolor=[("pressed", ACCENT_PRESSED), ("active", ACCENT_HOVER)],
          darkcolor=[("pressed", ACCENT_PRESSED), ("active", ACCENT_HOVER)])
    s.configure("Secondary.TButton", background=CHIP, foreground=TEXT, bordercolor=CHIP_BORDER,
                lightcolor=CHIP, darkcolor=CHIP, focuscolor=TEXT)
    s.map("Secondary.TButton", background=[("disabled", CARD), ("pressed", BG_BOTTOM),
                                           ("active", CHIP_HOVER)],
          foreground=[("disabled", DISABLED_FG)],
          bordercolor=[("active", ACCENT)],
          lightcolor=[("pressed", BG_BOTTOM), ("active", CHIP_HOVER)],
          darkcolor=[("pressed", BG_BOTTOM), ("active", CHIP_HOVER)])

    field = dict(fieldbackground=FIELD_BG, background=FIELD_BG, foreground=FIELD_FG,
                 bordercolor=CHIP_BORDER, lightcolor=FIELD_BG, darkcolor=FIELD_BG,
                 insertcolor=ACCENT, padding=4, arrowcolor=ACCENT)
    for name in ("TEntry", "TCombobox", "TSpinbox"):
        s.configure(name, **field)
        s.map(name, bordercolor=[("focus", ACCENT)], lightcolor=[("focus", ACCENT)],
              darkcolor=[("focus", ACCENT)],
              fieldbackground=[("disabled", CARD), ("readonly", FIELD_BG)],
              foreground=[("disabled", DISABLED_FG)],
              selectbackground=[("focus", CHIP)], selectforeground=[("focus", TEXT)])
    s.map("TCombobox", background=[("active", CHIP), ("pressed", CHIP)])
    s.map("TSpinbox", background=[("active", CHIP), ("pressed", CHIP)])
    # Combobox açılır listesi (klasik Listbox) koyu kalsın
    root.option_add("*TCombobox*Listbox.background", FIELD_BG)
    root.option_add("*TCombobox*Listbox.foreground", FIELD_FG)
    root.option_add("*TCombobox*Listbox.selectBackground", CHIP)
    root.option_add("*TCombobox*Listbox.selectForeground", TEXT)

    for name in ("TCheckbutton", "TRadiobutton"):
        s.configure(name, background=BG, foreground=TEXT, indicatorcolor=FIELD_BG,
                    indicatorbackground=FIELD_BG, indicatorforeground=ON_ACCENT,
                    upperbordercolor=CHIP_BORDER, lowerbordercolor=CHIP_BORDER, focuscolor=BG)
        # clam işareti indicatorbackground/indicatorforeground ile çizer: seçiliyken sarı kutu
        s.map(name, background=[("active", BG)], foreground=[("disabled", DISABLED_FG)],
              indicatorcolor=[("selected", ACCENT), ("pressed", ACCENT_PRESSED)],
              indicatorbackground=[("selected", ACCENT), ("pressed", ACCENT_PRESSED)])

    s.configure("TProgressbar", background=ACCENT, troughcolor=FIELD_BG,
                bordercolor=CHIP_BORDER, lightcolor=ACCENT, darkcolor=ACCENT)
    s.configure("TNotebook", background=BG, bordercolor=CHIP_BORDER)
    s.configure("TNotebook.Tab", background=CARD, foreground=TEXT_SOFT, padding=(12, 5))
    s.map("TNotebook.Tab", background=[("selected", CHIP)], foreground=[("selected", TEXT)])
    s.configure("TScrollbar", background=CHIP, troughcolor=FIELD_BG, bordercolor=BG,
                arrowcolor=TEXT, lightcolor=CHIP, darkcolor=CHIP)
    s.map("TScrollbar", background=[("active", CHIP_HOVER)])
