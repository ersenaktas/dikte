"""kur.bat'in çağırdığı kurulum mantığı: model seçimi, indirmeler, ilk ayar, masaüstü kısayolu.

Bağımsız kalır: dikte.i18n kullanmaz; yalnız burada iki dilli MESSAGES vardır.

Konsol metinleri aksanlı Türkçedir. Python 3.6+ Windows konsoluna WriteConsoleW (UTF-16)
ile yazdığı için kod sayfasından bağımsız doğru görünür; kur.bat ayrıca `chcp 65001`
ile konsolu UTF-8 yapar, böylece çıktı yönlendirilse/borulansa da bozulmaz.
"""
from pathlib import Path
import argparse
import subprocess
import sys

PROJECT_DIR = Path(__file__).resolve().parent.parent
SHORTCUT_NAME = "Dikte"

MESSAGES = {
    "tr": {
        "gpu_found": "NVIDIA ekran kartı bulundu: Whisper 'medium' modeli seçildi.",
        "gpu_missing": "NVIDIA ekran kartı yok: işlemcide hızlı olması için 'small' modeli seçildi.",
        "settings_written": "Ayarlar yazıldı: {path}",
        "settings_kept": "Mevcut ayarlar korundu: {path}",
        "whisper_start": "Whisper '{model}' modeli indiriliyor (1-3 GB sürebilir, bekleyin)...",
        "whisper_done": "Whisper modeli hazır.",
        "whisper_fail": "Whisper modeli indirilemedi ({error}). Uygulama ilk açılışta yeniden dener.",
        "whisper_skip": "Whisper indirmesi atlandı (uygulama ilk açılışta indirir).",
        "ask_offline": "Çevrimdışı çeviri modeli (~650 MB, internet/API anahtarı olmadan çeviri için) "
                       "indirilsin mi? [E/H] ",
        "offline_license": "Not: model CC-BY-NC-4.0 lisanslıdır (ticari kullanım yok).",
        "offline_start": "Çevrimdışı çeviri modeli indiriliyor...",
        "offline_done": "Çevrimdışı çeviri modeli hazır.",
        "offline_have": "Çevrimdışı çeviri modeli zaten kurulu.",
        "offline_declined": "Çevrimdışı model indirilmedi. Sonra Ayarlar'dan indirebilirsiniz.",
        "offline_fail": "Çevrimdışı model indirilemedi ({error}). Sonra Ayarlar'dan indirebilirsiniz.",
        "shortcut_done": "Masaüstü kısayolu oluşturuldu: {name}",
        "shortcut_fail": "Masaüstü kısayolu oluşturulamadı ({error}). dikte_baslat.cmd'ye çift tıklayabilirsiniz.",
        "step": "[{i}/{n}] {title}",
        "s_model": "Model seçimi",
        "s_settings": "İlk ayarlar",
        "s_whisper": "Konuşma tanıma modeli",
        "s_offline": "Çevrimdışı çeviri modeli",
        "s_shortcut": "Masaüstü kısayolu",
    },
    "en": {
        "gpu_found": "NVIDIA GPU found: Whisper 'medium' model selected.",
        "gpu_missing": "No NVIDIA GPU: 'small' model selected so it runs fast on the CPU.",
        "settings_written": "Settings written: {path}",
        "settings_kept": "Existing settings kept: {path}",
        "whisper_start": "Downloading Whisper '{model}' model (may take 1-3 GB, please wait)...",
        "whisper_done": "Whisper model ready.",
        "whisper_fail": "Could not download the Whisper model ({error}). The app will retry on first start.",
        "whisper_skip": "Whisper download skipped (the app downloads it on first start).",
        "ask_offline": "Download the offline translation model (~650 MB, translates without internet "
                       "or an API key)? [Y/N] ",
        "offline_license": "Note: the model is licensed CC-BY-NC-4.0 (no commercial use).",
        "offline_start": "Downloading the offline translation model...",
        "offline_done": "Offline translation model ready.",
        "offline_have": "Offline translation model already installed.",
        "offline_declined": "Offline model not downloaded. You can download it later in Settings.",
        "offline_fail": "Could not download the offline model ({error}). You can download it later in Settings.",
        "shortcut_done": "Desktop shortcut created: {name}",
        "shortcut_fail": "Could not create the desktop shortcut ({error}). You can double-click dikte_baslat.cmd.",
        "step": "[{i}/{n}] {title}",
        "s_model": "Model selection",
        "s_settings": "Initial settings",
        "s_whisper": "Speech recognition model",
        "s_offline": "Offline translation model",
        "s_shortcut": "Desktop shortcut",
    },
}


def detect_language() -> str:
    """Sistem arayüz dili Türkçe ise "tr", değilse "en"."""
    try:
        import ctypes
        return "tr" if (ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF) == 0x1F else "en"
    except Exception:
        import locale
        return "tr" if (locale.getlocale()[0] or "").lower().startswith(("tr", "turkish")) else "en"


def msg(lang: str, key: str, **kw) -> str:
    return MESSAGES.get(lang, MESSAGES["en"])[key].format(**kw)


def _run(cmd: list[str]):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=60)


def has_nvidia_gpu(run=_run) -> bool:
    """`nvidia-smi` çalışıp başarıyla dönerse True."""
    try:
        return run(["nvidia-smi"]).returncode == 0
    except Exception:
        return False


def choose_asr_model(has_gpu: bool) -> str:
    return "medium" if has_gpu else "small"  # işlemcide medium çok yavaş


def write_initial_settings(settings_path, asr_model: str) -> bool:
    """settings.json yoksa varsayılanlarla yazar; varsa dokunmaz. Yazdıysa True."""
    from dikte import config
    path = Path(settings_path)
    if path.exists():
        return False
    s = config.Settings()
    s.asr_model = asr_model
    config.save_settings(s, path)
    return True


def download_whisper(model: str, progress=print, downloader=None, lang: str | None = None) -> bool:
    """Whisper modelini önbelleğe indirir. Hata yakalanır; başarıyı döndürür."""
    lang = lang or detect_language()
    progress(msg(lang, "whisper_start", model=model))
    try:
        if downloader is None:
            from faster_whisper.utils import download_model as downloader
        downloader(model)
    except Exception as exc:
        progress(msg(lang, "whisper_fail", error=exc))
        return False
    progress(msg(lang, "whisper_done"))
    return True


def maybe_download_offline_model(ask, progress=print, lang: str | None = None) -> bool:
    """Kullanıcıya sorar; evet ise offline_mt.download_model çağrılır. Hata kurulumu çökertmez."""
    lang = lang or detect_language()
    try:
        from dikte import offline_mt
        if offline_mt.is_available():
            progress(msg(lang, "offline_have"))
            return True
    except Exception:
        offline_mt = None  # modül yok/bozuk: indirme denemesinde hata olarak yakalanır
    progress(msg(lang, "offline_license"))
    if not ask(msg(lang, "ask_offline")):
        progress(msg(lang, "offline_declined"))
        return False
    progress(msg(lang, "offline_start"))
    try:
        if offline_mt is None:
            from dikte import offline_mt
        offline_mt.download_model(progress_cb=None)
    except Exception as exc:
        progress(msg(lang, "offline_fail", error=exc))
        return False
    progress(msg(lang, "offline_done"))
    return True


ICON_PATH = Path(__file__).resolve().parent / "assets" / "dikte.ico"


def _ps_quote(value) -> str:
    return "'" + str(value).replace("'", "''") + "'"


def build_shortcut_command(target_cmd, shortcut_name: str = SHORTCUT_NAME) -> list[str]:
    """Masaüstüne .lnk yazan PowerShell komutu (WScript.Shell). Çalıştırmaz."""
    target = Path(target_cmd)
    script = (
        "$d=[Environment]::GetFolderPath('Desktop');"
        "$s=(New-Object -ComObject WScript.Shell).CreateShortcut("
        f"(Join-Path $d {_ps_quote(shortcut_name + '.lnk')}));"
        f"$s.TargetPath={_ps_quote(target)};"
        f"$s.WorkingDirectory={_ps_quote(target.parent)};"
        f"$s.IconLocation={_ps_quote(str(ICON_PATH) + ',0')};"
        "$s.WindowStyle=7;"
        "$s.Save()"
    )
    return ["powershell", "-NoProfile", "-NonInteractive", "-Command", script]


def create_desktop_shortcut(target_cmd, shortcut_name: str = SHORTCUT_NAME, run=_run,
                            progress=print, lang: str | None = None) -> bool:
    lang = lang or detect_language()
    try:
        result = run(build_shortcut_command(target_cmd, shortcut_name))
        if result.returncode != 0:
            raise RuntimeError((result.stderr or "").strip() or f"kod {result.returncode}")
    except Exception as exc:
        progress(msg(lang, "shortcut_fail", error=exc))
        return False
    progress(msg(lang, "shortcut_done", name=shortcut_name + ".lnk"))
    return True


def _ask_console(prompt: str) -> bool:
    try:
        return input(prompt).strip().lower() in ("e", "evet", "y", "yes")
    except EOFError:
        return False


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="dikte.kurulum", description="Dikte kurulum adımları")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--yes-offline", action="store_true", help="çevrimdışı modeli sormadan indir")
    group.add_argument("--no-offline", action="store_true", help="çevrimdışı modeli sormadan atla")
    parser.add_argument("--skip-model-download", action="store_true", help="Whisper indirmesini atla")
    args = parser.parse_args(argv)

    lang = detect_language()
    total = 5
    counter = iter(range(1, total + 1))

    def step(key):
        print()
        print(msg(lang, "step", i=next(counter), n=total, title=msg(lang, key)))

    step("s_model")
    gpu = has_nvidia_gpu()
    model = choose_asr_model(gpu)
    print(msg(lang, "gpu_found" if gpu else "gpu_missing"))

    step("s_settings")
    path = PROJECT_DIR / "dikte" / "settings.json"
    written = write_initial_settings(path, model)
    print(msg(lang, "settings_written" if written else "settings_kept", path=path))

    step("s_whisper")
    if args.skip_model_download:
        print(msg(lang, "whisper_skip"))
    else:
        download_whisper(model, lang=lang)

    step("s_offline")
    if args.no_offline:
        print(msg(lang, "offline_declined"))
    else:
        maybe_download_offline_model(lambda prompt: True if args.yes_offline else _ask_console(prompt),
                                     lang=lang)

    step("s_shortcut")
    create_desktop_shortcut(PROJECT_DIR / "dikte_baslat.cmd", lang=lang)
    return 0


if __name__ == "__main__":
    sys.exit(main())
