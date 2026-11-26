"""Tepsi simgesi: mavi (boşta), kırmızı (kayıt), sarı (model yükleniyor)."""
from typing import Callable
import logging

import pystray
from PIL import Image, ImageDraw

from dikte.config import DEFAULT_HOTKEYS, Settings, language_name, normalize_translate_modes
from dikte.i18n import t

log = logging.getLogger(__name__)

COLORS = {"idle": (40, 110, 220), "recording": (220, 40, 40), "loading": (230, 190, 30)}


def mode_label(mode: str, settings: Settings | None = None) -> str:
    """Menü satırı adı: dikte sabit, çeviri modları ayardaki dillerden türer."""
    if mode == "dictate":
        return t("tray.dictate")
    if mode == "translate_window":
        return t("tray.translate_window")
    pair = normalize_translate_modes(settings.translate_modes if settings else None)[mode]
    return "→".join(language_name(c) for c in pair)


def _circle(color) -> Image.Image:
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    ImageDraw.Draw(img).ellipse((6, 6, 58, 58), fill=color)
    return img


class TrayHandle:
    def __init__(self, icon: pystray.Icon):
        self.icon = icon

    def set_state(self, state: str) -> None:
        self.icon.icon = _circle(COLORS.get(state, COLORS["idle"]))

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
               on_translate_window: Callable[[], None] | None = None) -> TrayHandle:
    hotkeys_fn = hotkeys_fn or (lambda: DEFAULT_HOTKEYS)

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
        *([pystray.MenuItem(t("tray.open_translate"), lambda icon, item: on_translate_window())]
          if on_translate_window else []),
        pystray.MenuItem(t("tray.settings"), lambda icon, item: on_open_settings()),
        pystray.MenuItem(t("tray.quit"), lambda icon, item: on_quit()),
    )
    icon = pystray.Icon("dikte", _circle(COLORS["idle"]), "Dikte", menu)
    return TrayHandle(icon)
