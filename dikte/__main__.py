"""Giriş noktası: `py -3 -m dikte` (konsolsuz: dikte_baslat.cmd → pythonw)."""
from pathlib import Path
import argparse
import logging
import os
import sys
import threading

from dikte.config import AUTO, DEFAULT_SETTINGS_PATH, Settings, load_settings, save_settings

log = logging.getLogger("dikte")


def validate_hotkeys(hk: dict) -> str | None:
    seen: dict[str, str] = {}
    for mode, key in hk.items():
        k = (key or "").strip().lower()
        if not k:
            return f"'{mode}' için kısayol boş"
        if k in seen:
            return f"'{k}' tuşu hem '{seen[k]}' hem '{mode}' için atanmış"
        seen[k] = mode
    return None


TRANSLATE_WINDOW = "translate_window"  # basılı tutulmaz: tek basış pencereyi açar


def _spawn(fn) -> None:
    threading.Thread(target=fn, daemon=True).start()


def route_start(mode: str, ready, begin, open_window, notify, selection_fn=None,
                spawn=_spawn) -> None:
    """Kısayol basışını yönlendirir: pencere modu kayıt hattına girmez, model yüklenmesini beklemez.

    selection_fn verilmişse (translate_selection: durum döndürür) önce seçili metin yerinde
    çevrilmeye çalışılır; kanca thread'i bloklanmasın diye worker thread'de koşar. Seçim yoksa
    ("no_selection") pencere açılır. selection_fn yoksa doğrudan pencere açılır."""
    if mode == TRANSLATE_WINDOW:
        if selection_fn is None:
            open_window()
            return

        def work():
            try:
                status = selection_fn()
            except Exception:
                log.exception("Seçim çevirisi beklenmedik hatayla bitti")
                notify("Seçim çevirisi başarısız")
                return
            if status == "no_selection":
                open_window()

        spawn(work)
        return
    if not ready.is_set():
        notify("Model yükleniyor, birazdan deneyin")
        return
    begin(mode)


def route_end(mode: str, end) -> None:
    if mode != TRANSLATE_WINDOW:
        end(mode)


def _both(*fns):
    """Aynı çağrıyı birden çok hedefe iletir; biri patlarsa diğerleri etkilenmez."""
    def call(arg):
        for fn in fns:
            try:
                fn(arg)
            except Exception:
                log.exception("Güncelleme iletilemedi")
    return call


def _transcribe(asr, wav, language, s: Settings) -> str:
    """language "auto" → kısıtsız algılama (language=None, boş aday); None → dikte adayları."""
    if language == AUTO:
        return asr.transcribe(wav, s.asr_model, s.asr_device, None, candidates=())
    return asr.transcribe(wav, s.asr_model, s.asr_device, language,
                          candidates=s.dictate_languages)


def _run(settings_path: Path) -> int:
    # pythonw altında stdout/stderr None olur; model indirme ilerleme çubukları çökmesin.
    if sys.stdout is None or sys.stderr is None:
        devnull = open(os.devnull, "w", encoding="utf-8")
        sys.stdout = sys.stdout or devnull
        sys.stderr = sys.stderr or devnull
    logging.basicConfig(filename=settings_path.parent / "dikte.log", encoding="utf-8",
                        level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    # Donanım/arayüz modülleri yalnız gerçek çalıştırmada yüklenir.
    from dikte import asr, paste, secim
    from dikte.arayuz import Arayuz
    from dikte.ayarlar import open_settings_window
    from dikte.cevir import open_translate_window
    from dikte.hotkeys import HotkeyListener
    from dikte.pipeline import Pipeline
    from dikte.recorder import Recorder
    from dikte.translate import translate_between, translate_with_fallback
    from dikte.tray import build_icon

    if not settings_path.exists():
        save_settings(Settings(), settings_path)  # bozuk dosyanın üzerine asla yazılmaz
    box = {"s": load_settings(settings_path)}

    def current() -> Settings:
        return box["s"]

    ready = threading.Event()
    arayuz = Arayuz(pos_path=settings_path.parent / "pencere.json",
                    on_settings=lambda: open_settings())  # open_settings aşağıda tanımlı
    arayuz.start()
    # Mesajlar yalnız durum penceresinde görünür; sağdaki Windows bildirimleri dikkat dağıtıyordu.
    # Tepsi simgesinin rengi (state) yine güncellenir.
    notify = arayuz.show_message
    set_state = _both(lambda st: tray.set_state(st), arayuz.set_state)

    def on_saved():
        new = load_settings(settings_path)
        if new.load_error:
            notify(new.load_error)
            return
        err = validate_hotkeys(new.hotkeys)
        if err:
            notify(f"Ayarlar uygulanmadı: {err}")
            return
        box["s"] = new
        listener.update_hotkeys(new.hotkeys)
        tray.icon.update_menu()
        notify("Ayarlar uygulandı")

    def open_settings():
        open_settings_window(settings_path, on_saved)

    def quit_app():
        listener.stop()
        arayuz.stop()
        tray.icon.stop()

    tray = build_icon(open_settings, quit_app, hotkeys_fn=lambda: current().hotkeys,
                      settings_fn=current,
                       on_toggle_window=arayuz.toggle, on_resize=arayuz.resize,
                       on_translate_window=lambda: open_translate_window(
                           current, translate_with_fallback))
    pipeline = Pipeline(
        settings_provider=current,
        recorder_factory=lambda: Recorder(current().output_dir, current().min_record_ms,
                                          current().max_record_s,
                                          on_level=arayuz.set_level),
        transcribe_fn=lambda wav, language: _transcribe(asr, wav, language, current()),
        translate_fn=lambda text, target_lang: translate_with_fallback(
            text, current(), target_lang),
        paste_fn=paste.paste_text,
        copy_fn=paste.copy_only,
        window_fn=paste.foreground_window,
        notify_fn=notify,
        state_fn=set_state,
    )

    def selection_fn() -> str:
        a, b = current().selection_languages
        return secim.translate_selection(
            translate_fn=lambda text: translate_between(text, a, b, current()),
            paste_fn=paste.paste_text, window_fn=paste.foreground_window, notify_fn=notify)

    def on_start(mode: str) -> None:
        route_start(mode, ready, pipeline.begin,
                    lambda: open_translate_window(current, translate_with_fallback), notify,
                    selection_fn=selection_fn)

    def on_end(mode: str) -> None:
        route_end(mode, pipeline.end_async)

    listener = HotkeyListener(current().hotkeys, on_start=on_start, on_end=on_end)

    def warm_up():
        s = current()
        notify("Model yükleniyor…")
        asr.preload(s.asr_model, s.asr_device)
        ready.set()
        set_state("idle")
        notify("Hazır")

    def setup(icon):
        icon.visible = True
        s = current()
        if s.load_error:
            notify(f"{s.load_error} — varsayılan ayarlar kullanılıyor")
        err = validate_hotkeys(s.hotkeys)
        if err:
            notify(f"Kısayol hatası: {err}")
        listener.start()
        threading.Thread(target=warm_up, daemon=True).start()

    set_state("loading")
    try:
        tray.icon.run(setup=setup)
    except KeyboardInterrupt:
        pass
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="dikte")
    parser.add_argument("--settings", type=Path, default=DEFAULT_SETTINGS_PATH,
                        help="settings.json yolu (varsayılan: paket dizini)")
    args = parser.parse_args(argv)
    return _run(args.settings)


if __name__ == "__main__":
    raise SystemExit(main())
