"""tkinter ayarlar penceresi. Ayrı thread'de açılır, tepsi döngüsünü bloklamaz."""
from pathlib import Path
from typing import Callable
import logging
import os
import threading

from dikte import offline_mt
from dikte.config import AUTO, LANGUAGES, language_name, load_settings, save_settings
from dikte.i18n import available_languages, t

log = logging.getLogger(__name__)

_window_open = threading.Lock()  # aynı anda tek pencere
_downloading = threading.Event()  # çevrimdışı model indirmesi sürüyor (pencere kapansa da)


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
    choices = [f"{code} – {language_name(code)}" for code in LANGUAGES]
    return [f"{AUTO} – {language_name(AUTO)}"] + choices if with_auto else choices


def choice_to_code(choice: str) -> str:
    """'tr – Türkçe' → 'tr' (kod olarak yazılmışsa olduğu gibi)."""
    return choice.split("–")[0].strip().lower()


def code_to_choice(code: str) -> str:
    if code == AUTO or code in LANGUAGES:
        return f"{code} – {language_name(code)}"
    return code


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
        return t("settings.error.pick_language", label=label)
    if source == target:
        return t("settings.error.same_language", label=label)
    return None


def validate_selection_pair(a: str, b: str) -> str | None:
    """Seçim çevirisi çifti hata iletisi (auto yok, iki dil farklı); geçerliyse None."""
    if a not in LANGUAGES or b not in LANGUAGES:
        return t("settings.error.selection_pick")
    if a == b:
        return t("settings.error.selection_same")
    return None


def ui_language_choices() -> dict[str, str]:
    """Arayüz dili listesi: kod → gösterilen ad ("auto" başta, diller kendi dillerindeki adla)."""
    return {AUTO: language_name(AUTO), **available_languages()}


def offline_state_text(available: bool) -> str:
    return t("offline.state_ready") if available else t("offline.state_missing")


def download_percent(fraction: float) -> int:
    """0..1 → 0..100 (sınır dışı değerler kırpılır)."""
    return int(round(max(0.0, min(1.0, fraction)) * 100))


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
        root.title(t("settings.title"))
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
        for mode in ("dictate", "tr_to_en", "en_to_tr", "translate_window"):
            label = t(f"settings.hotkey.{mode}")
            var, w = entry(s.hotkeys.get(mode, ""))
            hk_vars[mode] = var
            w.bind("<KeyPress>", lambda e, v=var: _capture_key(e, v))  # kutuya tıkla, tuşa bas
            add(t("settings.hotkey", label=label), w)

        dl_var, w = entry(", ".join(s.dictate_languages))
        add(t("settings.dictate_languages"), w)

        pair_vars = {}
        for mode in ("tr_to_en", "en_to_tr"):
            label = t(f"settings.pair.{mode}")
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
            add(t("settings.pair", label=label), box)

        sel_a, sel_b = s.selection_languages
        sel_a_var = tk.StringVar(root, value=code_to_choice(sel_a))
        sel_b_var = tk.StringVar(root, value=code_to_choice(sel_b))
        sel_box = ttk.Frame(frm)
        ttk.Combobox(sel_box, textvariable=sel_a_var, state="readonly", width=16,
                     values=language_choices()).pack(side="left")
        ttk.Label(sel_box, text=" ⇄ ").pack(side="left")
        ttk.Combobox(sel_box, textvariable=sel_b_var, state="readonly", width=16,
                     values=language_choices()).pack(side="left")
        add(t("settings.selection_languages"), sel_box)

        msg_var = tk.StringVar(root, value="")
        ttk.Label(frm, textvariable=msg_var, foreground="#c00").grid(
            row=row, column=0, columnspan=2, sticky="w")
        row += 1

        model_var = tk.StringVar(root, value=s.asr_model)
        add(t("settings.asr_model"), ttk.Combobox(frm, textvariable=model_var, state="readonly",
                                      values=("small", "medium", "large-v3")))

        provider_var = tk.StringVar(root, value=s.translate_provider)
        radios = ttk.Frame(frm)
        ttk.Radiobutton(radios, text="API", value="api", variable=provider_var).pack(side="left")
        ttk.Radiobutton(radios, text=t("settings.provider.local"), value="local", variable=provider_var).pack(side="left")
        ttk.Radiobutton(radios, text=t("settings.provider.offline"), value="offline",
                        variable=provider_var).pack(side="left")
        add(t("settings.provider"), radios)

        base_var, w = entry(s.translate_base_url)
        add(t("settings.api_url"), w)
        key_var, w = entry(shown_key, show="*")
        add(t("settings.api_key"), w)
        tmodel_var, w = entry(s.translate_model)
        add(t("settings.api_model"), w)

        fallback_var = tk.BooleanVar(root, value=s.fallback_to_local)
        add("", ttk.Checkbutton(frm, text=t("settings.fallback"), variable=fallback_var))
        local_url_var, w = entry(s.local_base_url)
        add(t("settings.local_url"), w)
        local_model_var, w = entry(s.local_model)
        add(t("settings.local_model"), w)

        # --- Çevrimdışı çeviri: model kullanıcı onayıyla indirilir ---
        closed = threading.Event()
        ttk.Label(frm, text=t("offline.section"), font=("Segoe UI", 9, "bold")).grid(
            row=row, column=0, columnspan=2, sticky="w", pady=(8, 2))
        row += 1
        offline_ready = offline_mt.is_available()  # yalnız yerel önbelleğe bakar
        offline_state_var = tk.StringVar(root, value=offline_state_text(offline_ready))
        offline_box = ttk.Frame(frm)
        ttk.Label(offline_box, textvariable=offline_state_var).pack(side="left")
        dl_btn = ttk.Button(offline_box, text=t("offline.download"))
        confirm_box = ttk.Frame(offline_box)
        ttk.Label(confirm_box, text=t("offline.confirm", size=offline_mt.APPROX_SIZE_MB)).pack(side="left")
        yes_btn = ttk.Button(confirm_box, text=t("offline.yes"))
        yes_btn.pack(side="left", padx=(6, 0))
        no_btn = ttk.Button(confirm_box, text=t("offline.no"))
        no_btn.pack(side="left", padx=(4, 0))
        progress = ttk.Progressbar(offline_box, length=140, maximum=100)
        if _downloading.is_set():  # önceki pencerede başlayan indirme sürüyor
            offline_state_var.set(t("offline.downloading", percent="…"))
        elif not offline_ready:
            dl_btn.pack(side="left", padx=(8, 0))
        add("", offline_box)
        ttk.Label(frm, text=t("offline.info", size=offline_mt.APPROX_SIZE_MB,
                              license=offline_mt.LICENSE), foreground="#666").grid(
            row=row, column=1, sticky="w")
        row += 1
        offline_msg_var = tk.StringVar(root, value="")
        ttk.Label(frm, textvariable=offline_msg_var, wraplength=360).grid(
            row=row, column=1, sticky="w")
        row += 1
        offline_fallback_var = tk.BooleanVar(root, value=s.offline_fallback)
        add("", ttk.Checkbutton(frm, text=t("offline.use_fallback"), variable=offline_fallback_var))

        def post(fn):
            """Worker thread'den Tk thread'ine; pencere kapandıysa sonuç yok sayılır."""
            if closed.is_set():
                return
            try:
                root.after(0, lambda: None if closed.is_set() else fn())
            except Exception:  # pencere kapandı / mainloop bitti
                pass

        def ask_download():
            offline_msg_var.set("")
            dl_btn.pack_forget()
            confirm_box.pack(side="left", padx=(8, 0))

        def cancel_download():
            confirm_box.pack_forget()
            dl_btn.pack(side="left", padx=(8, 0))

        def on_progress(fraction: float):
            pct = download_percent(fraction)
            progress["value"] = pct
            offline_state_var.set(t("offline.downloading", percent=pct))

        def on_done(ok: bool, message: str):
            progress.pack_forget()
            offline_msg_var.set(message)
            offline_state_var.set(offline_state_text(ok))
            if not ok:
                dl_btn.pack(side="left", padx=(8, 0))

        def start_download():
            if _downloading.is_set():
                return
            _downloading.set()
            confirm_box.pack_forget()
            progress["value"] = 0
            progress.pack(side="left", padx=(8, 0))
            on_progress(0.0)

            def work():
                try:
                    offline_mt.download_model(lambda f: post(lambda: on_progress(f)))
                    result = (True, t("offline.download_done"))
                except offline_mt.OfflineTranslateError as exc:
                    result = (False, str(exc))
                except Exception as exc:
                    log.exception("Çevrimdışı model indirilemedi")
                    result = (False, t("offline.download_failed", error=exc))
                finally:
                    _downloading.clear()
                post(lambda: on_done(*result))

            threading.Thread(target=work, daemon=True).start()

        dl_btn.configure(command=ask_download)
        yes_btn.configure(command=start_download)
        no_btn.configure(command=cancel_download)

        ui_langs = ui_language_choices()
        ui_lang_var = tk.StringVar(root, value=ui_langs.get(s.ui_language, ui_langs[AUTO]))
        add(t("settings.ui_language"), ttk.Combobox(frm, textvariable=ui_lang_var,
                                                    state="readonly", values=list(ui_langs.values())))
        ttk.Label(frm, text=t("settings.ui_language_note"), foreground="#666").grid(
            row=row, column=1, sticky="w")
        row += 1

        def save():
            dictate_langs = parse_language_list(dl_var.get())
            if dictate_langs is None:
                msg_var.set(t("settings.error.dictate_languages"))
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
            new.offline_fallback = bool(offline_fallback_var.get())
            new.ui_language = next((c for c, n in ui_langs.items() if n == ui_lang_var.get()), AUTO)
            save_settings(new, settings_path)
            closed.set()
            root.destroy()
            on_saved()

        def on_close():
            closed.set()
            root.destroy()

        ttk.Button(frm, text=t("settings.save"), command=save).grid(row=row, column=1, sticky="e", pady=(8, 0))
        root.protocol("WM_DELETE_WINDOW", on_close)
        root.mainloop()
        closed.set()
    finally:
        _window_open.release()
