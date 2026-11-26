"""tkinter ayarlar penceresi. Ayrı thread'de açılır, tepsi döngüsünü bloklamaz."""
from pathlib import Path
from typing import Callable
import logging
import os
import threading

from dikte.config import load_settings, save_settings

log = logging.getLogger(__name__)

_window_open = threading.Lock()  # aynı anda tek pencere


_SKIP_KEYSYMS = {"Tab", "ISO_Left_Tab", "Shift_L", "Shift_R", "Control_L", "Control_R",
                 "Alt_L", "Alt_R", "Caps_Lock", "Num_Lock", "Scroll_Lock", "Meta_L", "Meta_R"}
_KEYSYM_TO_KEY = {"Prior": "page up", "Next": "page down", "Return": "enter",
                  "Escape": "esc", "Pause": "pause"}


def keysym_to_key(keysym: str) -> str | None:
    """tk keysym → `keyboard` kütüphanesinin tuş adı; yoksayılan tuşlar için None."""
    if keysym in _SKIP_KEYSYMS:
        return None
    return _KEYSYM_TO_KEY.get(keysym, keysym.lower())


def _capture_key(event, var) -> str | None:
    key = keysym_to_key(event.keysym)
    log.info("Ayarlar kutusuna tuş geldi: keysym=%s -> %s", event.keysym, key)
    if key is None:
        return None  # Tab ile alanlar arası gezinme sürsün
    var.set(key)
    return "break"  # tuş kutuya yazılmasın


def open_settings_window(settings_path: Path, on_saved: Callable[[], None]) -> None:
    if not _window_open.acquire(blocking=False):
        return
    threading.Thread(target=_window, args=(Path(settings_path), on_saved), daemon=True).start()


def _window(settings_path: Path, on_saved: Callable[[], None]) -> None:
    import tkinter as tk
    from tkinter import ttk

    try:
        s = load_settings(settings_path)
        env_key = os.environ.get("DIKTE_API_KEY", "")
        # Anahtar ortam değişkeninden geldiyse dosyaya yazılmasın diye boş gösterilir.
        shown_key = "" if env_key and s.translate_api_key == env_key else s.translate_api_key

        root = tk.Tk()
        root.title("Dikte — Ayarlar")
        root.resizable(False, False)
        root.bind_all("<KeyPress>", lambda e: log.info(
            "Ayarlar penceresinde tuş: keysym=%s widget=%s", e.keysym, e.widget), add="+")
        frm = ttk.Frame(root, padding=12)
        frm.grid()
        row = 0

        def add(label, widget):
            nonlocal row
            ttk.Label(frm, text=label).grid(row=row, column=0, sticky="w", pady=2)
            widget.grid(row=row, column=1, sticky="we", pady=2)
            row += 1

        def entry(value, **kw):
            var = tk.StringVar(root, value=value)  # master şart: başka Tk penceresine (durum penceresi) bağlanmasın
            add_widget = ttk.Entry(frm, textvariable=var, width=40, **kw)
            return var, add_widget

        hk_vars = {}
        for mode, label in (("dictate", "Dikte"), ("tr_to_en", "Türkçe → İngilizce"),
                            ("en_to_tr", "İngilizce → Türkçe")):
            var, w = entry(s.hotkeys.get(mode, ""))
            hk_vars[mode] = var
            w.bind("<KeyPress>", lambda e, v=var: _capture_key(e, v))  # kutuya tıkla, tuşa bas
            add(f"Kısayol: {label}", w)

        model_var = tk.StringVar(root, value=s.asr_model)
        add("ASR modeli", ttk.Combobox(frm, textvariable=model_var, state="readonly",
                                      values=("small", "medium", "large-v3")))

        provider_var = tk.StringVar(root, value=s.translate_provider)
        radios = ttk.Frame(frm)
        ttk.Radiobutton(radios, text="API", value="api", variable=provider_var).pack(side="left")
        ttk.Radiobutton(radios, text="Yerel", value="local", variable=provider_var).pack(side="left")
        add("Çeviri sağlayıcı", radios)

        base_var, w = entry(s.translate_base_url)
        add("API base URL", w)
        key_var, w = entry(shown_key, show="*")
        add("API anahtarı", w)
        tmodel_var, w = entry(s.translate_model)
        add("API modeli", w)

        fallback_var = tk.BooleanVar(root, value=s.fallback_to_local)
        add("", ttk.Checkbutton(frm, text="API başarısızsa yerele düş", variable=fallback_var))
        local_url_var, w = entry(s.local_base_url)
        add("Yerel base URL", w)
        local_model_var, w = entry(s.local_model)
        add("Yerel model", w)

        def save():
            new = load_settings(settings_path)
            new.hotkeys = {m: v.get().strip().lower() for m, v in hk_vars.items()}
            new.asr_model = model_var.get()
            new.translate_provider = provider_var.get()
            new.translate_base_url = base_var.get().strip()
            new.translate_api_key = key_var.get().strip()
            new.translate_model = tmodel_var.get().strip()
            new.fallback_to_local = bool(fallback_var.get())
            new.local_base_url = local_url_var.get().strip()
            new.local_model = local_model_var.get().strip()
            save_settings(new, settings_path)
            root.destroy()
            on_saved()

        ttk.Button(frm, text="Kaydet", command=save).grid(row=row, column=1, sticky="e", pady=(8, 0))
        root.mainloop()
    finally:
        _window_open.release()
