"""tkinter ayarlar penceresi. Ayrı thread'de açılır, tepsi döngüsünü bloklamaz.

Saf yardımcılar (servis seçimi, görünürlük, kaydedilecek değerler, algılama sonucu) tk'siz
ve ayrıca test edilir; pencere `build_settings_window` ile kurulur.
"""
from pathlib import Path
from types import SimpleNamespace
from typing import Callable
import logging
import os
import threading
import webbrowser

from dikte import offline_mt, tema
from dikte.config import AUTO, LANGUAGES, READ_SPEEDS, WINDOW_MODES, language_name, load_settings, save_settings
from dikte.i18n import available_languages, t
from dikte.saglayici import (PRESET_ORDER, PRESETS, DetectedServer, _norm_url,
                             detect_local_servers, match_preset, pick_default_model,
                             preset_settings)

log = logging.getLogger(__name__)

_window_open = threading.Lock()  # aynı anda tek pencere
_downloading = threading.Event()  # çevrimdışı model indirmesi sürüyor (pencere kapansa da)
MAX_SCREEN_FRACTION = 0.85  # pencere ekran yüksekliğinin bu oranını aşmaz; fazlası kaydırılır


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


def window_mode_choices() -> dict[str, str]:
    """Durum penceresi modları: kod → arayüz dilindeki ad."""
    return {m: t(f"settings.window_mode.{m}") for m in WINDOW_MODES}


def read_speed_choices() -> dict[str, str]:
    """Okuma hızları: kod → arayüz dilindeki ad."""
    return {m: t(f"settings.read_speed.{m}") for m in READ_SPEEDS}


def offline_state_text(available: bool) -> str:
    return t("offline.state_ready") if available else t("offline.state_missing")


def download_percent(fraction: float) -> int:
    """0..1 → 0..100 (sınır dışı değerler kırpılır)."""
    return int(round(max(0.0, min(1.0, fraction)) * 100))


# --- Servis seçimi: saf mantık --------------------------------------------------------

# Servis seçimiyle dolan/korunan ayar alanları (API anahtarı bilerek yok: ona dokunulmaz).
TRANSLATE_FIELDS = ("translate_base_url", "translate_model", "local_base_url", "local_model",
                    "fallback_to_local")
LOCAL_NAMES = {"ollama": "Ollama", "lmstudio": "LM Studio"}


def preset_label(key: str) -> str:
    return t(PRESETS[key].i18n_key)


def preset_labels() -> dict[str, str]:
    """Servis listesi: anahtar → görünen ad (PRESET_ORDER sırasıyla)."""
    return {key: preset_label(key) for key in PRESET_ORDER}


def initial_preset(settings) -> str:
    """Ayar dosyasına denk gelen servis. Yerel sağlayıcı yerel adresle eşleştirilir; API
    sağlayıcısı yerel bir adrese bakıyorsa ya da adres tanınmıyorsa "custom" (değerler korunur)."""
    provider = settings.translate_provider
    if provider == "offline":
        return "offline"
    if provider == "local":
        key = match_preset(settings.local_base_url, "local")
        return key if PRESETS[key].kind == "local" else "custom"
    key = match_preset(settings.translate_base_url, provider)
    return key if PRESETS[key].kind == "api" else "custom"


def custom_provider_for(settings, initial_key: str) -> str:
    """"Özel" seçiliyken kaydedilecek sağlayıcı: dosyada özel yerel adres varsa "local" kalır."""
    if initial_key == "custom" and settings.translate_provider in ("api", "local"):
        return settings.translate_provider
    return "api"


def original_fields(settings) -> dict:
    return {name: getattr(settings, name) for name in TRANSLATE_FIELDS}


def preset_view(key: str) -> dict:
    """Seçili servise göre hangi alanların görüneceği."""
    p = PRESETS[key]
    api = p.kind == "api"
    return {
        "key_box": p.needs_key or key == "custom",  # özel API'ler de çoğunlukla anahtar ister
        "key_help": p.key_help_url,
        "free_note": key == "groq",
        "custom_hint": key == "custom",
        "local": p.kind == "local",
        "offline_focus": p.kind == "offline",
        "has_advanced": p.kind != "offline",
        "advanced_open": key == "custom",
        "adv_api": key == "custom",  # API adresi/modeli yalnız özel serviste elle girilir
        "adv_fallback": api,  # "API başarısızsa yerele düş" yalnız API servislerinde anlamlı
        "adv_local_hint": api,
    }


def pick_server(key: str, servers: list[DetectedServer], current_url: str = "") -> DetectedServer | None:
    """Algılananlardan bu servise ait olan; birden çoksa mevcut adrese denk gelen öncelikli."""
    matches = [s for s in servers if s.preset_key == key]
    for s in matches:
        if _norm_url(s.base_url) == _norm_url(current_url):
            return s
    return matches[0] if matches else None


def model_choices(models: list[str], current: str) -> list[str]:
    """Açılır listedeki modeller; dosyadaki model algılananlarda yoksa da listede kalır."""
    out = list(models)
    if current and current not in out:
        out.append(current)
    return out


def default_local_model(key: str, models: list[str], current: str) -> str:
    """Mevcut model varsa korunur; yoksa çeviri için makul varsayılan."""
    return current or pick_default_model(key, models)


def fields_for_preset(key: str, initial_key: str, original: dict,
                      server: DetectedServer | None = None) -> dict:
    """Servis seçilince alanların yeni değerleri (yalnız değişenler). Dosyadaki servise geri
    dönülürse dosyadaki değerler geri gelir; "Özel" ve "Çevrimdışı" alanlara dokunmaz."""
    if key == initial_key:
        return dict(original)
    p = PRESETS[key]
    if key == "custom" or p.kind == "offline":
        return {}
    if p.kind == "api":
        values = preset_settings(key)
        return {"translate_base_url": values["translate_base_url"],
                "translate_model": values["translate_model"]}
    models = server.models if server else []
    values = preset_settings(key, default_local_model(key, models, ""),
                             base_url=server.base_url if server else None)
    return {"local_base_url": values["local_base_url"], "local_model": values["local_model"]}


def save_values(key: str, fields: dict, custom_provider: str = "api") -> dict:
    """Kaydedilecek çeviri alanları + sağlayıcı. API anahtarı burada yok (ayrı korunur)."""
    out = {name: fields[name] for name in TRANSLATE_FIELDS if name in fields}
    kind = PRESETS[key].kind
    if key == "custom":
        out["translate_provider"] = custom_provider
    else:
        out["translate_provider"] = {"api": "api", "local": "local", "offline": "offline"}[kind]
    return out


def key_to_save(entered: str, original: str) -> str:
    """Kutu boş bırakılsa da mevcut anahtar silinmez; yeni değer yazıldıysa o kaydedilir."""
    return (entered or "").strip() or original


def shown_api_key(file_key: str, env_key: str) -> str:
    """Anahtar ortam değişkeninden geldiyse kutuda boş görünür (dosyaya yazılmasın)."""
    return "" if env_key and file_key == env_key else file_key


def detect_message(key: str, server: DetectedServer | None, done: bool) -> str:
    if not done:
        return t("settings.detecting")
    name = LOCAL_NAMES.get(key, key)
    if server is None:
        return t("settings.detect_missing", name=name)
    if not server.models:
        return t("settings.detect_no_models", name=name)
    return t("settings.detect_found", count=len(server.models))


# --- Pencere ---------------------------------------------------------------------------

def open_settings_window(settings_path: Path, on_saved: Callable[[], None]) -> None:
    if not _window_open.acquire(blocking=False):
        return
    threading.Thread(target=_window, args=(Path(settings_path), on_saved), daemon=True).start()


def _window(settings_path: Path, on_saved: Callable[[], None]) -> None:
    import tkinter as tk

    try:
        root = tk.Tk()
        ui = build_settings_window(root, settings_path, on_saved)
        root.mainloop()
        ui.closed.set()
    finally:
        _window_open.release()


def _scroll_area(root, reserve: Callable[[], int]):
    """Dikey kaydırılabilir alan: (dış çerçeve, iç çerçeve, sığdır). İçerik ekranın
    MAX_SCREEN_FRACTION'ını aşarsa kaydırma çubuğu çıkar; reserve(): alt çubuk + başlık payı."""
    import tkinter as tk
    from tkinter import ttk

    outer = ttk.Frame(root)
    canvas = tk.Canvas(outer, bg=tema.BG, highlightthickness=0, bd=0)
    bar = ttk.Scrollbar(outer, orient="vertical", command=canvas.yview)
    canvas.configure(yscrollcommand=bar.set)
    inner = ttk.Frame(canvas, padding=(18, 14, 18, 8))
    canvas.create_window(0, 0, window=inner, anchor="nw")
    canvas.pack(side="left", fill="both", expand=True)
    state = {"scroll": False}

    def fit(_event=None):
        w, h = inner.winfo_reqwidth(), inner.winfo_reqheight()
        max_h = max(200, int(root.winfo_screenheight() * MAX_SCREEN_FRACTION) - reserve())
        canvas.configure(width=w, height=min(h, max_h), scrollregion=(0, 0, w, h))
        need = h > max_h
        if need and not state["scroll"]:
            bar.pack(side="right", fill="y")
        elif not need and state["scroll"]:
            bar.pack_forget()
            canvas.yview_moveto(0)
        state["scroll"] = need

    def on_wheel(event):
        if not state["scroll"]:
            return
        try:
            if event.widget.winfo_class() in ("TCombobox", "Text", "Listbox"):
                return  # açılır liste/metin kutusu kendi tekerleğini kullansın
        except Exception:
            return
        canvas.yview_scroll(int(-event.delta / 120) or (-1 if event.delta > 0 else 1), "units")

    inner.bind("<Configure>", fit)
    root.bind_all("<MouseWheel>", on_wheel, add="+")
    return outer, inner, fit


def build_settings_window(root, settings_path: Path, on_saved: Callable[[], None],
                          detect_fn: Callable = detect_local_servers,
                          auto_detect: bool = True) -> SimpleNamespace:
    """Ayarlar penceresini `root` üzerine kurar (mainloop'u çağıran başlatır)."""
    import tkinter as tk
    from tkinter import ttk

    s = load_settings(settings_path)
    env_key = os.environ.get("DIKTE_API_KEY", "")
    shown_key = shown_api_key(s.translate_api_key, env_key)
    start_key = initial_preset(s)
    custom_provider = custom_provider_for(s, start_key)
    original = original_fields(s)
    closed = threading.Event()

    def post(fn):
        """Worker thread'den Tk thread'ine; pencere kapandıysa sonuç yok sayılır."""
        if closed.is_set():
            return
        try:
            root.after(0, lambda: None if closed.is_set() else fn())
        except Exception:  # pencere kapandı / mainloop bitti
            pass

    def svar(value=""):
        return tk.StringVar(master=root, value=value)  # master şart: aynı süreçte başka Tk var

    root.title(t("settings.title"))
    root.resizable(False, False)
    tema.style_root(root)
    tema.set_window_icon(root)
    tema.apply_ttk(root)
    root.bind_all("<KeyPress>", lambda e: log.info(
        "Ayarlar penceresinde tuş: keysym=%s widget=%s", e.keysym, e.widget), add="+")

    bottom = ttk.Frame(root, padding=(18, 8, 18, 14))
    outer, inner, fit = _scroll_area(root, lambda: bottom.winfo_reqheight() + 60)
    outer.pack(side="top", fill="both", expand=True)
    bottom.pack(side="bottom", fill="x")
    inner.columnconfigure(0, weight=1)

    ttk.Label(inner, text=t("settings.header"), style="Title.TLabel").grid(
        row=0, column=0, sticky="w", pady=(0, 4))
    sections = {"row": 1}

    def section(title_key: str | None = None):
        frame = ttk.Frame(inner)
        frame.grid(row=sections["row"], column=0, sticky="we", pady=(12, 0))
        sections["row"] += 1
        frame.columnconfigure(0, minsize=250)
        frame.columnconfigure(1, weight=1)
        frame.rows = 0
        if title_key:
            ttk.Label(frame, text=t(title_key), style="Section.TLabel").grid(
                row=0, column=0, columnspan=2, sticky="w", pady=(0, 4))
            frame.rows = 1
        return frame

    def add(frame, label, widget):
        lbl = ttk.Label(frame, text=label)
        lbl.grid(row=frame.rows, column=0, sticky="w", pady=3, padx=(0, 10))
        widget.grid(row=frame.rows, column=1, sticky="w", pady=3)
        frame.rows += 1
        return lbl, widget

    def add_wide(frame, widget, pady=(0, 3)):
        widget.grid(row=frame.rows, column=0, columnspan=2, sticky="w", pady=pady)
        frame.rows += 1
        return widget

    def entry(frame, value, width=40, **kw):
        var = svar(value)
        return var, ttk.Entry(frame, textvariable=var, width=width, **kw)

    # --- Kısayollar ---
    sec = section("settings.section.hotkeys")
    hk_vars = {}
    for mode in ("dictate", "tr_to_en", "en_to_tr", "translate_window", "read_aloud"):
        var, w = entry(sec, s.hotkeys.get(mode, ""), width=16)
        hk_vars[mode] = var
        w.bind("<KeyPress>", lambda e, v=var: _capture_key(e, v))  # kutuya tıkla, tuşa bas
        add(sec, t("settings.hotkey", label=t(f"settings.hotkey.{mode}")), w)

    # --- Diller ---
    sec = section("settings.section.languages")
    dl_var, w = entry(sec, ", ".join(s.dictate_languages), width=24)
    add(sec, t("settings.dictate_languages"), w)
    pair_vars = {}
    for mode in ("tr_to_en", "en_to_tr"):
        label = t(f"settings.pair.{mode}")
        src, dst = s.translate_modes[mode]
        sv, dv = svar(code_to_choice(src)), svar(code_to_choice(dst))
        pair_vars[mode] = (sv, dv, label)
        box = ttk.Frame(sec)
        ttk.Combobox(box, textvariable=sv, state="readonly", width=16,
                     values=language_choices(with_auto=True)).pack(side="left")
        ttk.Label(box, text=" → ").pack(side="left")
        ttk.Combobox(box, textvariable=dv, state="readonly", width=16,
                     values=language_choices()).pack(side="left")
        add(sec, t("settings.pair", label=label), box)
    sel_a, sel_b = s.selection_languages
    sel_a_var, sel_b_var = svar(code_to_choice(sel_a)), svar(code_to_choice(sel_b))
    box = ttk.Frame(sec)
    ttk.Combobox(box, textvariable=sel_a_var, state="readonly", width=16,
                 values=language_choices()).pack(side="left")
    ttk.Label(box, text=" ⇄ ").pack(side="left")
    ttk.Combobox(box, textvariable=sel_b_var, state="readonly", width=16,
                 values=language_choices()).pack(side="left")
    add(sec, t("settings.selection_languages"), box)

    # --- Çeviri servisi ---
    sec = section("settings.section.translation")
    labels = preset_labels()
    preset_var = svar(labels[start_key])
    preset_box = ttk.Combobox(sec, textvariable=preset_var, state="readonly", width=30,
                              values=list(labels.values()))
    add(sec, t("settings.service"), preset_box)

    key_var = svar(shown_key)
    key_row = ttk.Frame(sec)
    ttk.Entry(key_row, textvariable=key_var, width=34, show="*").pack(side="left")
    help_btn = ttk.Button(key_row, text=t("settings.key_help"), style="Secondary.TButton")
    help_btn.pack(side="left", padx=(8, 0))
    key_widgets = add(sec, t("settings.api_key"), key_row)
    free_note = add_wide(sec, ttk.Label(sec, text=t("settings.key_free_groq"), style="Muted.TLabel"))
    custom_hint = add_wide(sec, ttk.Label(sec, text=t("settings.custom_hint"), style="Muted.TLabel",
                                          wraplength=520))

    local_url_var = svar(s.local_base_url)
    local_model_var = svar(s.local_model)
    detect_row = ttk.Frame(sec)
    detect_var = svar("")
    ttk.Label(detect_row, textvariable=detect_var, wraplength=330).pack(side="left")
    redetect_btn = ttk.Button(detect_row, text=t("settings.redetect"), style="Secondary.TButton")
    redetect_btn.pack(side="left", padx=(8, 0))
    detect_widgets = (add_wide(sec, detect_row, pady=(2, 3)),)
    model_box = ttk.Combobox(sec, textvariable=local_model_var, state="readonly", width=30)
    model_widgets = add(sec, t("settings.local_model_pick"), model_box)

    # --- Çevrimdışı çeviri: model kullanıcı onayıyla indirilir ---
    sec = section()
    offline_title = add_wide(sec, ttk.Label(sec, text=t("offline.section"), style="Section.TLabel"),
                             pady=(0, 4))
    offline_hint = add_wide(sec, ttk.Label(sec, text=t("offline.selected_hint"),
                                           wraplength=520))
    offline_ready = offline_mt.is_available()  # yalnız yerel önbelleğe bakar
    offline_state_var = svar(offline_state_text(offline_ready))
    offline_box = ttk.Frame(sec)
    ttk.Label(offline_box, textvariable=offline_state_var).pack(side="left")
    dl_btn = ttk.Button(offline_box, text=t("offline.download"), style="Secondary.TButton")
    confirm_box = ttk.Frame(offline_box)
    ttk.Label(confirm_box, text=t("offline.confirm", size=offline_mt.APPROX_SIZE_MB)).pack(side="left")
    yes_btn = ttk.Button(confirm_box, text=t("offline.yes"))
    yes_btn.pack(side="left", padx=(6, 0))
    no_btn = ttk.Button(confirm_box, text=t("offline.no"), style="Secondary.TButton")
    no_btn.pack(side="left", padx=(4, 0))
    progress = ttk.Progressbar(offline_box, length=140, maximum=100)
    if _downloading.is_set():  # önceki pencerede başlayan indirme sürüyor
        offline_state_var.set(t("offline.downloading", percent="…"))
    elif not offline_ready:
        dl_btn.pack(side="left", padx=(8, 0))
    add_wide(sec, offline_box)
    add_wide(sec, ttk.Label(sec, text=t("offline.info", size=offline_mt.APPROX_SIZE_MB,
                                        license=offline_mt.LICENSE), style="Muted.TLabel",
                            wraplength=520))
    offline_msg_var = svar("")
    offline_msg = add_wide(sec, ttk.Label(sec, textvariable=offline_msg_var, wraplength=520))
    offline_msg.grid_remove()  # boşken yer kaplamasın
    offline_msg_var.trace_add("write", lambda *_: offline_msg.grid() if offline_msg_var.get()
                              else offline_msg.grid_remove())
    offline_fallback_var = tk.BooleanVar(master=root, value=s.offline_fallback)
    offline_fallback = add_wide(sec, ttk.Checkbutton(sec, text=t("offline.use_fallback"),
                                                     variable=offline_fallback_var))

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

    # --- Gelişmiş (katlanır) ---
    adv_sec = section()
    adv_btn = ttk.Button(adv_sec, style="Secondary.TButton")
    add_wide(adv_sec, adv_btn)
    adv = ttk.Frame(adv_sec)
    adv.columnconfigure(0, minsize=250)
    adv.rows = 0
    adv.grid(row=adv_sec.rows, column=0, columnspan=2, sticky="we", pady=(6, 0))
    base_var, w = entry(adv, s.translate_base_url)
    adv_api = [add(adv, t("settings.api_url"), w)]
    tmodel_var, w = entry(adv, s.translate_model)
    adv_api.append(add(adv, t("settings.api_model"), w))
    fallback_var = tk.BooleanVar(master=root, value=s.fallback_to_local)
    adv_fallback = add_wide(adv, ttk.Checkbutton(adv, text=t("settings.fallback"),
                                                 variable=fallback_var), pady=(6, 3))
    adv_local_hint = add_wide(adv, ttk.Label(adv, text=t("settings.local_hint"), style="Muted.TLabel",
                                             wraplength=520))
    add(adv, t("settings.local_url"), ttk.Entry(adv, textvariable=local_url_var, width=40))
    add(adv, t("settings.local_model"), ttk.Entry(adv, textvariable=local_model_var, width=40))

    # --- Genel ---
    sec = section("settings.section.general")
    model_var = svar(s.asr_model)
    add(sec, t("settings.asr_model"), ttk.Combobox(sec, textvariable=model_var, state="readonly",
                                                   width=16, values=("small", "medium", "large-v3")))
    mode_choices = window_mode_choices()
    mode_var = svar(mode_choices[s.window_mode])
    add(sec, t("settings.window_mode"), ttk.Combobox(sec, textvariable=mode_var, width=30,
                                                     state="readonly",
                                                     values=list(mode_choices.values())))
    add_wide(sec, ttk.Label(sec, text=t("settings.window_mode_note"), style="Muted.TLabel",
                            wraplength=520))
    speed_choices = read_speed_choices()
    speed_var = svar(speed_choices[s.read_speed])
    add(sec, t("settings.read_speed"), ttk.Combobox(sec, textvariable=speed_var, width=16,
                                                    state="readonly",
                                                    values=list(speed_choices.values())))
    ui_langs = ui_language_choices()
    ui_lang_var = svar(ui_langs.get(s.ui_language, ui_langs[AUTO]))
    add(sec, t("settings.ui_language"), ttk.Combobox(sec, textvariable=ui_lang_var, width=16,
                                                     state="readonly", values=list(ui_langs.values())))
    add_wide(sec, ttk.Label(sec, text=t("settings.ui_language_note"), style="Muted.TLabel"))

    # --- Alt çubuk: hata + Kaydet (kaydırılan alanın dışında, hep görünür) ---
    msg_var = svar("")
    ttk.Label(bottom, textvariable=msg_var, style="Error.TLabel", wraplength=460).pack(
        side="left", fill="x", expand=True)
    save_btn = ttk.Button(bottom, text=t("settings.save"))
    save_btn.pack(side="right")

    # --- Servis mantığı ---
    vars_by_field = {"translate_base_url": base_var, "translate_model": tmodel_var,
                     "local_base_url": local_url_var, "local_model": local_model_var,
                     "fallback_to_local": fallback_var}
    state = {"key": start_key, "advanced": False, "servers": None, "detecting": False}

    def show(widgets, visible: bool):
        for wdg in widgets if isinstance(widgets, (list, tuple)) else (widgets,):
            if isinstance(wdg, tuple):
                show(wdg, visible)
            elif visible:
                wdg.grid()
            else:
                wdg.grid_remove()

    def set_advanced(open_: bool):
        state["advanced"] = open_
        adv_btn.configure(text=("▾ " if open_ else "▸ ") + t("settings.advanced"))
        show(adv, open_)

    def refresh_local():
        key = state["key"]
        if PRESETS[key].kind != "local":
            return
        servers = state["servers"]
        server = pick_server(key, servers or [], local_url_var.get())
        detect_var.set(detect_message(key, server, servers is not None and not state["detecting"]))
        models = server.models if server else []
        model_box.configure(values=model_choices(models, local_model_var.get()))

    def apply_detection(servers: list[DetectedServer]):
        """Algılama sonucu; seçili servis yerel değilse yalnız saklanır (alanlara dokunulmaz)."""
        state["servers"], state["detecting"] = list(servers), False
        redetect_btn.configure(state="normal")
        key = state["key"]
        if PRESETS[key].kind == "local":
            server = pick_server(key, servers, local_url_var.get())
            if server is not None:
                local_url_var.set(server.base_url)  # ör. LM Studio 1235 portunda
                local_model_var.set(default_local_model(key, server.models, local_model_var.get()))
        refresh_local()

    def run_detection():
        if state["detecting"]:
            return
        state["detecting"] = True
        redetect_btn.configure(state="disabled")
        refresh_local()

        def work():
            try:
                servers = detect_fn()
            except Exception:
                log.exception("Yerel sunucu algılanamadı")
                servers = []
            post(lambda: apply_detection(servers))

        threading.Thread(target=work, daemon=True).start()

    def select_preset(key: str):
        prev, state["key"] = state["key"], key
        preset_var.set(labels[key])
        if key != prev:
            server = pick_server(key, state["servers"] or [])
            for name, value in fields_for_preset(key, start_key, original, server).items():
                vars_by_field[name].set(value)
        view = preset_view(key)
        show(key_widgets, view["key_box"])
        if view["key_help"]:
            help_btn.pack(side="left", padx=(8, 0))
        else:
            help_btn.pack_forget()
        show(free_note, view["free_note"])
        show(custom_hint, view["custom_hint"])
        show(detect_widgets + model_widgets, view["local"])
        offline_title.configure(style="Title.TLabel" if view["offline_focus"] else "Section.TLabel")
        show(offline_hint, view["offline_focus"])
        show(offline_fallback, not view["offline_focus"])
        show(adv_sec, view["has_advanced"])
        show(adv_api, view["adv_api"])
        show(adv_fallback, view["adv_fallback"])
        show(adv_local_hint, view["adv_local_hint"])
        if view["advanced_open"]:
            set_advanced(True)
        if view["local"]:
            refresh_local()
            if state["servers"] is None or key != prev:
                run_detection()

    def on_preset_chosen(_event=None):
        key = next((k for k, v in labels.items() if v == preset_var.get()), state["key"])
        select_preset(key)

    def open_key_help():
        url = PRESETS[state["key"]].key_help_url
        if url:
            webbrowser.open(url)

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
        fields = {name: var.get() for name, var in vars_by_field.items()}
        for name in ("translate_base_url", "translate_model", "local_base_url", "local_model"):
            fields[name] = fields[name].strip()
        fields["fallback_to_local"] = bool(fields["fallback_to_local"])
        for name, value in save_values(state["key"], fields, custom_provider).items():
            setattr(new, name, value)
        new.translate_api_key = key_to_save(key_var.get(), shown_key)
        new.offline_fallback = bool(offline_fallback_var.get())
        chosen_mode = next((c for c, n in mode_choices.items() if n == mode_var.get()), s.window_mode)
        if chosen_mode != s.window_mode:  # dokunulmadıysa çift tıkla değişmiş güncel değer korunur
            new.window_mode = chosen_mode
        new.read_speed = next((c for c, n in speed_choices.items() if n == speed_var.get()),
                              s.read_speed)
        new.ui_language = next((c for c, n in ui_langs.items() if n == ui_lang_var.get()), AUTO)
        save_settings(new, settings_path)
        close()
        on_saved()

    def close():
        closed.set()
        root.destroy()

    preset_box.bind("<<ComboboxSelected>>", on_preset_chosen)
    help_btn.configure(command=open_key_help)
    redetect_btn.configure(command=run_detection)
    adv_btn.configure(command=lambda: set_advanced(not state["advanced"]))
    save_btn.configure(command=save)
    root.protocol("WM_DELETE_WINDOW", close)

    set_advanced(start_key == "custom")  # elle girilmiş adres: Gelişmiş açık gelsin
    select_preset(start_key)
    if auto_detect and state["servers"] is None and not state["detecting"]:
        run_detection()  # arka planda; sonuç yerel servis seçilince hazır olur
    root.update_idletasks()
    fit()
    w, h = root.winfo_reqwidth(), root.winfo_reqheight()
    x = max(0, (root.winfo_screenwidth() - w) // 2)
    y = max(0, (root.winfo_screenheight() - h) // 2 - 20)
    root.geometry(f"+{x}+{y}")
    return SimpleNamespace(root=root, closed=closed, select_preset=select_preset,
                           set_advanced=set_advanced, apply_detection=apply_detection,
                           run_detection=run_detection, save=save, close=close,
                           state=state, key_var=key_var)
