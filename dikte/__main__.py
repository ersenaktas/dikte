"""Giriş noktası: `py -3 -m dikte` (konsolsuz: dikte_baslat.cmd → pythonw)."""
from pathlib import Path
import argparse
import logging
import os
import sys
import threading

from dikte import tekil
from dikte.config import (AUTO, DEFAULT_SETTINGS_PATH, Settings, load_settings, save_settings,
                          save_window_mode)
from dikte.i18n import resolve_language, set_language, system_locale, t

log = logging.getLogger("dikte")


def validate_hotkeys(hk: dict) -> str | None:
    seen: dict[str, str] = {}
    for mode, key in hk.items():
        k = (key or "").strip().lower()
        if not k:
            return t("app.hotkey_empty", mode=mode)
        if k in seen:
            return t("app.hotkey_duplicate", key=k, first=seen[k], second=mode)
        seen[k] = mode
    return None


TRANSLATE_WINDOW = "translate_window"  # basılı tutulmaz: tek basış pencereyi açar
READ_ALOUD = "read_aloud"  # basılı tutulmaz: tek basış seçili metni okur, okurken basış durdurur


def _spawn(fn) -> None:
    threading.Thread(target=fn, daemon=True).start()


def route_start(mode: str, ready, begin, open_window, notify, selection_fn=None,
                spawn=_spawn, reader=None) -> None:
    """Kısayol basışını yönlendirir: pencere modu kayıt hattına girmez, model yüklenmesini beklemez.

    selection_fn verilmişse (capture_and_restore_selection: seçili metin ya da None) seçim
    kanca thread'i bloklanmasın diye worker thread'de yakalanır; open_window(seçim) çeviri
    penceresini seçimle açar (seçim yoksa open_window(None): boş pencere). Metne dokunulmaz.
    selection_fn yoksa doğrudan boş pencere açılır.

    READ_ALOUD: reader (busy/stop/read_text) okuyorsa durdurur; değilse seçim worker thread'de
    yakalanır ve okunur (seçim boşsa durum mesajı). Model yüklenmesini beklemez."""
    if mode == READ_ALOUD:
        if reader is None or selection_fn is None:
            return
        if reader.busy():
            reader.stop()
            return

        def read():
            try:
                selection = selection_fn()
            except Exception:
                log.exception("Seçim yakalanamadı")
                notify(t("app.selection_failed"))
                return
            if not selection or not selection.strip():
                notify(t("read.no_selection"))
                return
            notify(t("read.reading"))
            error = reader.read_text(selection)
            if error:
                notify(error)

        spawn(read)
        return
    if mode == TRANSLATE_WINDOW:
        if selection_fn is None:
            open_window(None)
            return

        def work():
            try:
                selection = selection_fn()
            except Exception:
                log.exception("Seçim yakalanamadı")
                notify(t("app.selection_failed"))
                return
            open_window(selection)

        spawn(work)
        return
    if not ready.is_set():
        notify(t("app.model_loading_wait"))
        return
    begin(mode)


def route_end(mode: str, end) -> None:
    if mode not in (TRANSLATE_WINDOW, READ_ALOUD):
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


def short_translate_error(exc: Exception) -> Exception:
    """Çevrimdışı model yokken çeviri hatası: dar durum penceresinde önce kısa ipucu görünsün
    ("Çevrimdışı model yok: …"), ardından asıl hata. Diğer hatalar olduğu gibi döner."""
    if not getattr(exc, "offline_missing", False):
        return exc
    detail = getattr(exc, "detail", None) or str(exc)
    return type(exc)(t("offline.status_message", hint=t("offline.status_hint"), error=detail),
                     offline_missing=True, detail=detail)


def with_short_errors(translate_fn):
    """Kayıt hattının çeviri çağrısını sarar: hata akışı aynı, yalnız metin kısalır."""
    def call(text, target_lang):
        try:
            return translate_fn(text, target_lang)
        except Exception as exc:
            short = short_translate_error(exc)
            if short is exc:
                raise
            raise short from exc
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
    from dikte.oku import make_reader
    from dikte.pipeline import Pipeline
    from dikte.recorder import Recorder
    from dikte.translate import translate_between, translate_with_fallback
    from dikte.tray import build_icon

    if not settings_path.exists():
        save_settings(Settings(), settings_path)  # bozuk dosyanın üzerine asla yazılmaz
    initial = load_settings(settings_path)
    # Arayüz dili pencere/tepsi kurulmadan seçilir; değişiklik yeniden başlatınca geçerli.
    set_language(resolve_language(initial.ui_language, system_locale()))
    if initial.load_error:
        initial = load_settings(settings_path)  # hata metni seçilen dilde olsun
    box = {"s": initial}

    def current() -> Settings:
        return box["s"]

    ready = threading.Event()
    def persist_mode(mode: str) -> None:
        # yalnız window_mode alanı yazılır (API anahtarı ve diğer alanlar olduğu gibi kalır)
        save_window_mode(mode, settings_path)
        tray.icon.update_menu()  # çift tık / seçim → menü işareti

    arayuz = Arayuz(pos_path=settings_path.parent / "pencere.json", mode=initial.window_mode,
                    on_settings=lambda: open_settings(),  # open_settings aşağıda tanımlı
                    on_mode_changed=persist_mode)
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
            notify(t("app.settings_not_applied", error=err))
            return
        box["s"] = new
        arayuz.set_mode(new.window_mode)  # yeniden başlatma gerekmez
        listener.update_hotkeys(new.hotkeys)
        tray.icon.update_menu()
        notify(t("app.settings_applied"))

    def open_settings():
        open_settings_window(settings_path, on_saved)

    def quit_app():
        listener.stop()
        arayuz.stop()
        tray.icon.stop()

    reader = make_reader(lambda: current().read_speed)
    tray = build_icon(open_settings, quit_app, hotkeys_fn=lambda: current().hotkeys,
                      settings_fn=current,
                       on_toggle_window=arayuz.toggle, on_resize=arayuz.resize,
                       on_set_mode=lambda m: (arayuz.set_mode(m), persist_mode(m)),
                       mode_fn=lambda: arayuz.mode,
                       on_translate_window=lambda: open_translate_window(
                           current, translate_with_fallback, between_fn=translate_between,
                           reader=reader))
    pipeline = Pipeline(
        settings_provider=current,
        recorder_factory=lambda: Recorder(current().output_dir, current().min_record_ms,
                                          current().max_record_s,
                                          on_level=arayuz.set_level),
        transcribe_fn=lambda wav, language: _transcribe(asr, wav, language, current()),
        translate_fn=with_short_errors(lambda text, target_lang: translate_with_fallback(
            text, current(), target_lang)),
        paste_fn=paste.paste_text,
        copy_fn=paste.copy_only,
        window_fn=paste.foreground_window,
        notify_fn=notify,
        state_fn=set_state,
    )

    def on_start(mode: str) -> None:
        route_start(mode, ready, pipeline.begin,
                    lambda text: open_translate_window(
                        current, translate_with_fallback, initial_text=text,
                        between_fn=translate_between, reader=reader),
                    notify, selection_fn=secim.capture_and_restore_selection, reader=reader)

    def on_end(mode: str) -> None:
        route_end(mode, pipeline.end_async)

    listener = HotkeyListener(current().hotkeys, on_start=on_start, on_end=on_end)

    def warm_up():
        s = current()
        notify(t("status.loading"))
        asr.preload(s.asr_model, s.asr_device)
        ready.set()
        set_state("idle")
        notify(t("app.ready"))

    def setup(icon):
        icon.visible = True
        s = current()
        if s.load_error:
            notify(t("app.settings_defaults", error=s.load_error))
        err = validate_hotkeys(s.hotkeys)
        if err:
            notify(t("app.hotkey_error", error=err))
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
    if not tekil.acquire():  # Tk/tepsi/kanca kurulmadan önce: ikinci örnek hemen çıkar
        set_language(resolve_language(load_settings(args.settings).ui_language, system_locale()))
        tekil.message_box(t("app.already_running"))
        return 0
    return _run(args.settings)


if __name__ == "__main__":
    raise SystemExit(main())
