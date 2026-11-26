"""tkinter ayarlar penceresi. Ayrı thread'de açılır, tepsi döngüsünü bloklamaz."""
from pathlib import Path
from typing import Callable
import logging
import os
import threading

from dikte.config import AUTO, AUTO_NAME, LANGUAGES, load_settings, save_settings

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


def language_choices(with_auto: bool = False) -> list[str]:
    """Açılır liste değerleri: 'tr – Türkçe'; with_auto ile başa 'auto – Otomatik' (yalnız kaynak dil)."""
    choices = [f"{code} – {name}" for code, name in LANGUAGES.items()]
    return [f"{AUTO} – {AUTO_NAME}"] + choices if with_auto else choices


def choice_to_code(choice: str) -> str:
    """'tr – Türkçe' → 'tr' (kod olarak yazılmışsa olduğu gibi)."""
    return choice.split("–")[0].strip().lower()


def code_to_choice(code: str) -> str:
    if code == AUTO:
        return f"{AUTO} – {AUTO_NAME}"
    return f"{code} – {LANGUAGES[code]}" if code in LANGUAGES else code


def parse_language_list(text: str) -> list[str] | None:
    """'tr, en' → ['tr','en']; 'auto' tek başına → ['auto']; boş, bilinmeyen kod ya da
    auto'nun diğer kodlarla karışımı → None."""
    codes = []
    for part in text.replace(";", ",").replace(" ", ",").split(","):
        code = part.strip().lower()
        if not code:
            continue
        if code != AUTO and code not in LANGUAGES:
            return None
        if code not in codes:
            codes.append(code)
    if AUTO in codes and codes != [AUTO]:
        return None
    return codes or None


def validate_pair(source: str, target: str, label: str) -> str | None:
    """Çeviri çifti hata iletisi; geçerliyse None."""
    if (source != AUTO and source not in LANGUAGES) or target not in LANGUAGES:
        return f"{label}: dil seçin"
    if source == target:
        return f"{label}: konuşulan ve çevrilecek dil aynı olamaz"
    return None


def validate_selection_pair(a: str, b: str) -> str | None:
    """Seçim çevirisi çifti hata iletisi (auto yok, iki dil farklı); geçerliyse None."""
    if a not in LANGUAGES or b not in LANGUAGES:
        return "Seçim çevirisi: iki dil seçin"
    if a == b:
        return "Seçim çevirisi: iki dil aynı olamaz"
    return None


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
                            ("en_to_tr", "İngilizce → Türkçe"),
                            ("translate_window", "Metin çevir")):
            var, w = entry(s.hotkeys.get(mode, ""))
            hk_vars[mode] = var
            w.bind("<KeyPress>", lambda e, v=var: _capture_key(e, v))  # kutuya tıkla, tuşa bas
            add(f"Kısayol: {label}", w)

        dl_var, w = entry(", ".join(s.dictate_languages))
        add("Dikte dilleri (örn. tr,en ya da auto)", w)

        pair_vars = {}
        for mode, label in (("tr_to_en", "F9 çeviri"), ("en_to_tr", "F10 çeviri")):
            src, dst = s.translate_modes[mode]
            sv = tk.StringVar(root, value=code_to_choice(src))
            dv = tk.StringVar(root, value=code_to_choice(dst))
            pair_vars[mode] = (sv, dv, label)
            box = ttk.Frame(frm)
            ttk.Combobox(box, textvariable=sv, state="readonly", width=16,
                         values=language_choices(with_auto=True)).pack(side="left")
            ttk.Label(box, text=" → ").pack(side="left")
            ttk.Combobox(box, textvariable=dv, state="readonly", width=16,
                         values=language_choices()).pack(side="left")
            add(f"{label} (konuşulan → çevrilecek)", box)

        sel_a, sel_b = s.selection_languages
        sel_a_var = tk.StringVar(root, value=code_to_choice(sel_a))
        sel_b_var = tk.StringVar(root, value=code_to_choice(sel_b))
        sel_box = ttk.Frame(frm)
        ttk.Combobox(sel_box, textvariable=sel_a_var, state="readonly", width=16,
                     values=language_choices()).pack(side="left")
        ttk.Label(sel_box, text=" ⇄ ").pack(side="left")
        ttk.Combobox(sel_box, textvariable=sel_b_var, state="readonly", width=16,
                     values=language_choices()).pack(side="left")
        add("Seçim çevirisi dilleri (Metin çevir tuşu)", sel_box)

        msg_var = tk.StringVar(root, value="")
        ttk.Label(frm, textvariable=msg_var, foreground="#c00").grid(
            row=row, column=0, columnspan=2, sticky="w")
        row += 1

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
            dictate_langs = parse_language_list(dl_var.get())
            if dictate_langs is None:
                msg_var.set("Dikte dilleri: geçerli kodlar girin (örn. tr,en ya da yalnız auto)")
                return
            modes = {}
            for mode, (sv, dv, label) in pair_vars.items():
                pair = [choice_to_code(sv.get()), choice_to_code(dv.get())]
                err = validate_pair(pair[0], pair[1], label)
                if err:
                    msg_var.set(err)
                    return
                modes[mode] = pair
            sel_pair = [choice_to_code(sel_a_var.get()), choice_to_code(sel_b_var.get())]
            err = validate_selection_pair(*sel_pair)
            if err:
                msg_var.set(err)
                return
            new = load_settings(settings_path)
            new.selection_languages = sel_pair
            new.dictate_languages = dictate_langs
            new.translate_modes = modes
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
