"""Metin çeviri penceresi: yapıştır, hedef dili seç, çevir, kopyala. Ayrı thread'de açılır."""
from typing import Callable
import logging
import queue
import threading

from dikte import tema
from dikte.ayarlar import choice_to_code, code_to_choice, language_choices
from dikte.config import AUTO, LANGUAGES, language_name
from dikte.i18n import t
from dikte.translate import TranslateError

log = logging.getLogger(__name__)

DEFAULT_TARGET = "tr"  # pencere açılırken seçili hedef dil
_window_open = threading.Lock()  # aynı anda tek pencere
_inbox: "queue.Queue[str | None] | None" = None  # açık pencerenin kuyruğu; pencere yokken None
_inbox_lock = threading.Lock()


def deliver_to_open_window(text: str | None) -> bool:
    """Açık pencerenin kuyruğuna metin bırakır (None: yalnız öne getir). Pencere açık değilse
    False. Tk'ye dokunmaz; pencere kendi thread'inde kuyruğu okur."""
    with _inbox_lock:
        if _inbox is None:
            return False
        _inbox.put(text)
        return True


def bring_to_front(root) -> None:
    """Pencereyi gerçekten öne getirir (Windows ön plan kısıtını aşmak için geçici topmost);
    simge durumundaysa geri getirir. Topmost ~300 ms sonra kaldırılır."""
    root.deiconify()
    root.attributes("-topmost", True)
    root.lift()
    root.focus_force()
    root.after(300, lambda: root.attributes("-topmost", False))


def drain_inbox(q: "queue.Queue[str | None]") -> tuple[bool, str | None]:
    """Kuyruğu boşaltır: (mesaj geldi mi, son boş olmayan metin ya da None). Boş/None
    mesajlar yalnız 'öne getir' demektir ve kutuya dokunmaz."""
    got, latest = False, None
    while True:
        try:
            item = q.get_nowait()
        except queue.Empty:
            return got, latest
        got = True
        if item and item.strip():
            latest = item


def auto_label(settings) -> str:
    """Hedef listesinin ilk seçeneği: 'Otomatik (Türkçe ↔ İngilizce)' (selection_languages'tan)."""
    a, b = settings.selection_languages
    return t("translator.auto", a=language_name(a), b=language_name(b))


def run_translation(text: str, target: str, settings, translate_fn: Callable,
                    between_fn: Callable | None = None) -> tuple[bool, str]:
    """(başarılı mı, çeviri ya da kısa hata metni). target AUTO ise between_fn(text, a, b,
    settings) ile iki dilli çeviri; aksi halde translate_fn(text, settings, target)."""
    text = (text or "").strip()
    if not text:
        return False, t("translator.empty")
    if target == AUTO and between_fn is not None:
        a, b = settings.selection_languages
        call = lambda: between_fn(text, a, b, settings)  # noqa: E731
    elif target in LANGUAGES:
        call = lambda: translate_fn(text, settings, target)  # noqa: E731
    else:
        return False, t("translator.pick_target")
    try:
        return True, call()
    except TranslateError as exc:
        return False, str(exc)
    except Exception as exc:
        log.exception("Çeviri penceresinde beklenmeyen hata")
        return False, t("translator.unexpected", error=exc)


def open_translate_window(settings_fn: Callable, translate_fn: Callable,
                          initial_text: str | None = None,
                          between_fn: Callable | None = None, reader=None) -> None:
    """initial_text verilirse kaynak kutusuna konur ve pencere açılır açılmaz çevrilir. Pencere
    zaten açıksa yenisi açılmaz: metin açık pencereye iletilir (kutuyu değiştirir, yeniden
    çevirir, pencere öne gelir); metin yoksa pencere yalnız öne gelir."""
    global _inbox
    if not _window_open.acquire(blocking=False):
        deliver_to_open_window(initial_text)
        return
    with _inbox_lock:
        _inbox = queue.Queue()
    threading.Thread(target=_window, args=(settings_fn, translate_fn, initial_text, between_fn, reader),
                     daemon=True).start()


def _window(settings_fn: Callable, translate_fn: Callable, initial_text: str | None,
            between_fn: Callable | None, reader=None) -> None:
    global _inbox
    import tkinter as tk
    from tkinter import ttk

    try:
        root = tk.Tk()
        root.title(t("translator.title"))
        root.geometry("900x380")
        root.minsize(640, 260)
        tema.style_root(root)
        tema.set_window_icon(root)
        tema.apply_ttk(root)
        closed = threading.Event()
        rerun = threading.Event()
        inbox = _inbox
        frm = ttk.Frame(root, padding=14)
        frm.pack(fill="both", expand=True)
        # Metin solda, çeviri sağda (yan yana); iki sütun eşit genişlikte büyür.
        frm.columnconfigure(0, weight=1, uniform="yan")
        frm.columnconfigure(1, weight=1, uniform="yan")
        frm.rowconfigure(1, weight=1)

        ttk.Label(frm, text=t("translator.source"), style="Section.TLabel").grid(
            row=0, column=0, sticky="w", pady=(0, 4))
        src = tk.Text(frm, height=8, width=30, wrap="word", undo=True)
        tema.style_text_widget(src, padx=8, pady=6)
        src.grid(row=1, column=0, sticky="nsew", padx=(0, 6), pady=(0, 8))

        bar = ttk.Frame(frm)
        bar.grid(row=2, column=0, sticky="we")
        ttk.Label(bar, text=t("translator.target")).pack(side="left")
        auto = auto_label(settings_fn())
        # master şart. Varsayılan hedef Türkçe; "Otomatik" (iki dilli) listede seçenek olarak kalır.
        target_var = tk.StringVar(master=root, value=code_to_choice(DEFAULT_TARGET))
        ttk.Combobox(bar, textvariable=target_var, state="readonly", width=28,
                     values=[auto] + language_choices()).pack(side="left", padx=6)
        btn = ttk.Button(bar, text=t("translator.translate"))
        btn.pack(side="left")

        err_var = tk.StringVar(master=root, value="")
        ttk.Label(frm, textvariable=err_var, style="Error.TLabel", wraplength=820).grid(
            row=3, column=0, columnspan=2, sticky="w", pady=4)

        ttk.Label(frm, text=t("translator.result"), style="Section.TLabel").grid(
            row=0, column=1, sticky="w", padx=(6, 0), pady=(0, 4))
        out = tk.Text(frm, height=8, width=30, wrap="word", state="disabled")
        tema.style_text_widget(out, padx=8, pady=6)
        out.grid(row=1, column=1, sticky="nsew", padx=(6, 0), pady=(0, 8))
        out_bar = ttk.Frame(frm)
        out_bar.grid(row=2, column=1, sticky="e")
        read_btn = ttk.Button(out_bar, text=t("translator.read"), style="Secondary.TButton")
        if reader is not None:
            read_btn.pack(side="left", padx=(0, 6))
        copy_btn = ttk.Button(out_bar, text=t("translator.copy"), style="Secondary.TButton")
        copy_btn.pack(side="left")

        def set_out(text: str) -> None:
            out.configure(state="normal")
            out.delete("1.0", "end")
            out.insert("1.0", text)
            out.configure(state="disabled")

        def finish(ok: bool, value: str) -> None:
            if closed.is_set():
                return
            btn.configure(state="normal", text=t("translator.translate"))
            if rerun.is_set():
                rerun.clear()
                translate()  # eski sonuç gösterilmez; son metinle yeniden
                return
            if ok:
                err_var.set("")
                set_out(value)
            else:
                err_var.set(value)

        def translate(event=None):
            text = src.get("1.0", "end").strip()
            if not text:
                err_var.set(t("translator.empty"))
                return "break"
            if str(btn["state"]) == "disabled":
                rerun.set()  # çeviri sürüyor: bitince kutudaki son metinle yeniden çevrilir
                return "break"
            chosen = target_var.get()
            target = AUTO if chosen == auto else choice_to_code(chosen)
            settings = settings_fn()
            err_var.set("")
            btn.configure(state="disabled", text=t("translator.translating"))

            def work():
                result = run_translation(text, target, settings, translate_fn, between_fn)
                try:
                    root.after(0, lambda: finish(*result))
                except Exception:  # pencere kapandı / mainloop bitti
                    pass

            threading.Thread(target=work, daemon=True).start()
            return "break"

        def copy():
            import pyperclip
            value = out.get("1.0", "end").strip()
            if not value:
                return
            try:
                pyperclip.copy(value)
            except Exception as exc:
                err_var.set(t("translator.copy_failed", error=exc))
                return
            copy_btn.configure(text=t("translator.copied"))
            root.after(1500, lambda: None if closed.is_set() else copy_btn.configure(text=t("translator.copy")))

        def read_result():
            """Çeviriyi hedef dilinde okur; okuma sürerken basış durdurur."""
            if reader.busy():
                reader.stop()
                return
            value = out.get("1.0", "end").strip()
            if not value:
                return
            chosen = target_var.get()
            lang = None if chosen == auto else choice_to_code(chosen)  # Otomatik: metinden algıla

            def work():
                error = reader.read_text(value, lang)
                try:
                    root.after(0, lambda: None if closed.is_set() else
                               (read_btn.configure(text=t("translator.read")),
                                err_var.set(error or "")))
                except Exception:  # pencere kapandı / mainloop bitti
                    pass

            read_btn.configure(text=t("translator.read_stop"))
            threading.Thread(target=work, daemon=True).start()

        def on_close():
            if reader is not None:
                reader.stop()
            closed.set()
            root.destroy()

        btn.configure(command=translate)
        copy_btn.configure(command=copy)
        read_btn.configure(command=read_result)
        root.bind("<Control-Return>", translate)
        src.bind("<Control-Return>", translate)
        def poll():
            if closed.is_set():
                return
            got, text = drain_inbox(inbox)
            if got:
                if text is not None:
                    src.delete("1.0", "end")
                    src.insert("1.0", text)
                    translate()
                bring_to_front(root)
            root.after(100, poll)

        root.protocol("WM_DELETE_WINDOW", on_close)
        src.focus_set()
        root.after(100, poll)
        if initial_text and initial_text.strip():
            src.insert("1.0", initial_text)
            root.after(0, translate)
        root.after(0, lambda: None if closed.is_set() else bring_to_front(root))
        root.mainloop()
        closed.set()
    finally:
        with _inbox_lock:
            _inbox = None
        _window_open.release()
