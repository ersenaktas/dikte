"""Tepsi simgesi: lacivert + sarı nokta (boşta), kırmızı (kayıt), sarı (model yükleniyor)."""
from typing import Callable
import logging

import pystray
from PIL import Image, ImageDraw

from dikte import tema
from dikte.config import DEFAULT_HOTKEYS, WINDOW_MODES, Settings, language_name, normalize_translate_modes
from dikte.i18n import t

log = logging.getLogger(__name__)

COLORS = {"idle": tema.hex_to_rgb(tema.BG_BOTTOM), "recording": tema.hex_to_rgb(tema.DANGER),
          "loading": tema.hex_to_rgb(tema.ACCENT)}
# durum → ortadaki nokta/halka rengi (yok = düz daire)
_MARKS = {"idle": tema.hex_to_rgb(tema.ACCENT), "recording": (255, 255, 255)}


def mode_label(mode: str, settings: Settings | None = None) -> str:
    """Menü satırı adı: dikte sabit, çeviri modları ayardaki dillerden türer."""
    if mode == "dictate":
        return t("tray.dictate")
    if mode == "translate_window":
        return t("tray.translate_window")
    pair = normalize_translate_modes(settings.translate_modes if settings else None)[mode]
    return "→".join(language_name(c) for c in pair)


def _circle(color, mark=None) -> Image.Image:
    """64x64 daire; `mark` verilirse ortaya dolu nokta, boştayken ince sarı halka eklenir."""
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse((4, 4, 60, 60), fill=color,
              outline=tema.hex_to_rgb(tema.CHIP_BORDER) if mark == _MARKS['idle'] else None, width=3)
    if mark is not None:
        d.ellipse((20, 20, 44, 44), fill=mark)
    return img


def _state_icon(state: str) -> Image.Image:
    state = state if state in COLORS else "idle"
    return _circle(COLORS[state], _MARKS.get(state))


class TrayHandle:
    def __init__(self, icon: pystray.Icon):
        self.icon = icon

    def set_state(self, state: str) -> None:
        self.icon.icon = _state_icon(state)

    def notify(self, msg: str) -> None:
        try:
            self.icon.notify(msg, "Dikte")
        except Exception:
            log.exception("Bildirim gösterilemedi: %s", msg)


def build_icon(on_open_settings: Callable[[], None], on_quit: Callable[[], None],
               hotkeys_fn: Callable[[], dict] | None = None,
               settings_fn: Callable[[], Settings] | None = None,
               on_toggle_window: Callable[[], None] | None = None,
               on_resize: Callable[[int], None] | None = None,
               on_translate_window: Callable[[], None] | None = None,
               on_set_mode: Callable[[str], None] | None = None,
               mode_fn: Callable[[], str] | None = None) -> TrayHandle:
    hotkeys_fn = hotkeys_fn or (lambda: DEFAULT_HOTKEYS)

    def set_mode(mode):
        def action(icon, item):
            on_set_mode(mode)
            icon.update_menu()  # işaret yeni değeri göstersin
        return action

    def mode_item(mode):
        return pystray.MenuItem(t(f"tray.mode_{mode}"), set_mode(mode), radio=True,
                                checked=lambda item: mode_fn() == mode if mode_fn else False)

    def info(mode):
        # Yalnız bilgi satırı; metin güncel kısayolu gösterir.
        return pystray.MenuItem(
            lambda item: f"{mode_label(mode, settings_fn() if settings_fn else None)} ({hotkeys_fn().get(mode, '?').upper()})",
            None, enabled=False)

    menu = pystray.Menu(
        info("dictate"), info("tr_to_en"), info("en_to_tr"), info("translate_window"),
        pystray.Menu.SEPARATOR,
        *([pystray.MenuItem(t("tray.toggle_window"), lambda icon, item: on_toggle_window())]
          if on_toggle_window else []),
        *([pystray.MenuItem(t("tray.grow"), lambda icon, item: on_resize(1)),
           pystray.MenuItem(t("tray.shrink"), lambda icon, item: on_resize(-1))]
          if on_resize else []),
        *([pystray.MenuItem(t("tray.window_mode"),
                            pystray.Menu(*(mode_item(m) for m in WINDOW_MODES)))]
          if on_set_mode else []),
        *([pystray.MenuItem(t("tray.open_translate"), lambda icon, item: on_translate_window())]
          if on_translate_window else []),
        pystray.MenuItem(t("tray.settings"), lambda icon, item: on_open_settings()),
        pystray.MenuItem(t("tray.quit"), lambda icon, item: on_quit()),
    )
    icon = pystray.Icon("dikte", _state_icon("idle"), "Dikte", menu)
    return TrayHandle(icon)
