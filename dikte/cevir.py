"""Metin çeviri penceresi: yapıştır, hedef dili seç, çevir, kopyala. Ayrı thread'de açılır."""
from typing import Callable
import logging
import threading

from dikte.ayarlar import choice_to_code, code_to_choice, language_choices
from dikte.config import LANGUAGES
from dikte.translate import TranslateError

log = logging.getLogger(__name__)

_window_open = threading.Lock()  # aynı anda tek pencere
DEFAULT_TARGET = "en"


def run_translation(text: str, target: str, settings, translate_fn: Callable) -> tuple[bool, str]:
    """(başarılı mı, çeviri ya da kısa hata metni). translate_fn(text, settings, target) çağrılır."""
    text = (text or "").strip()
    if not text:
        return False, "Çevrilecek metin boş"
    if target not in LANGUAGES:
        return False, "Hedef dili seçin"
    try:
        return True, translate_fn(text, settings, target)
    except TranslateError as exc:
        return False, str(exc)
    except Exception as exc:
        log.exception("Çeviri penceresinde beklenmeyen hata")
        return False, f"Beklenmeyen hata: {exc}"


def open_translate_window(settings_fn: Callable, translate_fn: Callable) -> None:
    if not _window_open.acquire(blocking=False):
        return
    threading.Thread(target=_window, args=(settings_fn, translate_fn), daemon=True).start()


def _window(settings_fn: Callable, translate_fn: Callable) -> None:
    import tkinter as tk
    from tkinter import ttk

    try:
        root = tk.Tk()
        root.title("Dikte — Metin çevir")
        root.geometry("520x480")
        closed = threading.Event()
        frm = ttk.Frame(root, padding=12)
        frm.pack(fill="both", expand=True)
        frm.columnconfigure(0, weight=1)
        frm.rowconfigure(1, weight=1)
        frm.rowconfigure(6, weight=1)

        ttk.Label(frm, text="Metin").grid(row=0, column=0, sticky="w")
        src = tk.Text(frm, height=8, wrap="word", undo=True)
        src.grid(row=1, column=0, sticky="nsew", pady=(0, 8))

        bar = ttk.Frame(frm)
        bar.grid(row=2, column=0, sticky="we")
        ttk.Label(bar, text="Hedef dil").pack(side="left")
        target_var = tk.StringVar(master=root, value=code_to_choice(DEFAULT_TARGET))  # master şart
        ttk.Combobox(bar, textvariable=target_var, state="readonly", width=18,
                     values=language_choices()).pack(side="left", padx=6)
        btn = ttk.Button(bar, text="Çevir")
        btn.pack(side="left")

        err_var = tk.StringVar(master=root, value="")
        ttk.Label(frm, textvariable=err_var, foreground="#c00", wraplength=480).grid(
            row=3, column=0, sticky="w", pady=4)

        ttk.Label(frm, text="Çeviri").grid(row=5, column=0, sticky="w")
        out = tk.Text(frm, height=8, wrap="word", state="disabled")
        out.grid(row=6, column=0, sticky="nsew", pady=(0, 8))
        copy_btn = ttk.Button(frm, text="Kopyala")
        copy_btn.grid(row=7, column=0, sticky="e")

        def set_out(text: str) -> None:
            out.configure(state="normal")
            out.delete("1.0", "end")
            out.insert("1.0", text)
            out.configure(state="disabled")

        def finish(ok: bool, value: str) -> None:
            if closed.is_set():
                return
            btn.configure(state="normal", text="Çevir")
            if ok:
                err_var.set("")
                set_out(value)
            else:
                err_var.set(value)

        def translate(event=None):
            text = src.get("1.0", "end").strip()
            if not text:
                err_var.set("Çevrilecek metin boş")
                return "break"
            if str(btn["state"]) == "disabled":
                return "break"
            target = choice_to_code(target_var.get())
            settings = settings_fn()
            err_var.set("")
            btn.configure(state="disabled", text="Çevriliyor…")

            def work():
                result = run_translation(text, target, settings, translate_fn)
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
                err_var.set(f"Kopyalanamadı: {exc}")
                return
            copy_btn.configure(text="Kopyalandı")
            root.after(1500, lambda: None if closed.is_set() else copy_btn.configure(text="Kopyala"))

        def on_close():
            closed.set()
            root.destroy()

        btn.configure(command=translate)
        copy_btn.configure(command=copy)
        root.bind("<Control-Return>", translate)
        src.bind("<Control-Return>", translate)
        root.protocol("WM_DELETE_WINDOW", on_close)
        src.focus_set()
        root.mainloop()
        closed.set()
    finally:
        _window_open.release()
