"""Seçili metni sesli okur: önce edge-tts (internet, mp3), olmazsa Windows SAPI (kurulu ses).

Saf mantık (ses/motor seçimi, durdurma) donanımdan ayrıdır: ağ sentezi, mp3 çalma ve SAPI
süreci enjekte edilir; gerçekleri bu modülün altındadır ve yalnız çalışma anında kullanılır.
"""
import asyncio
import ctypes
import logging
import os
import subprocess
import tempfile
import threading

from dikte.config import language_name, normalize_read_speed
from dikte.i18n import t

log = logging.getLogger(__name__)

EDGE_RATE = {"slow": "-25%", "normal": "+0%", "fast": "+30%"}
SAPI_RATE = {"slow": -3, "normal": 0, "fast": 3}
EDGE_VOICES = {
    "tr": "tr-TR-EmelNeural", "en": "en-US-AriaNeural", "de": "de-DE-KatjaNeural",
    "fr": "fr-FR-DeniseNeural", "es": "es-ES-ElviraNeural", "it": "it-IT-ElsaNeural",
    "pt": "pt-BR-FranciscaNeural", "ru": "ru-RU-SvetlanaNeural", "ar": "ar-SA-ZariyahNeural",
    "fa": "fa-IR-DilaraNeural", "nl": "nl-NL-ColetteNeural", "ja": "ja-JP-NanamiNeural",
    "zh": "zh-CN-XiaoxiaoNeural", "ko": "ko-KR-SunHiNeural", "az": "az-AZ-BanuNeural",
}


def pick_edge_voice(lang: str | None) -> str | None:
    return EDGE_VOICES.get(lang or "")


def pick_sapi_voice(installed: list[tuple[str, str]], lang: str | None) -> str | None:
    """installed: [(ses adı, kültür kodu "en-US")]. Dile uyan ilk sesin adı, yoksa None."""
    for name, culture in installed:
        if lang and culture.lower().split("-")[0] == lang:
            return name
    return None


class Reader:
    """Tek okuma işi. synth(text, voice, rate) -> mp3 yolu; player.play(path) bitene/durdurulana
    dek bloklar, player.stop(); sapi_voices() -> [(ad, kültür)]; sapi_speak(text, voice, rate) ->
    süreç benzeri (wait/kill). detect(text) -> dil kodu ya da None. Hepsi enjekte edilir."""

    def __init__(self, synth, player, sapi_voices, sapi_speak, detect, speed_fn=lambda: "normal"):
        self._synth, self._player = synth, player
        self._sapi_voices, self._sapi_speak = sapi_voices, sapi_speak
        self._detect, self._speed_fn = detect, speed_fn
        self._lock = threading.Lock()
        self._active = False
        self._stopped = threading.Event()
        self._proc = None

    def busy(self) -> bool:
        return self._active

    def stop(self) -> None:
        with self._lock:
            self._stopped.set()
            proc = self._proc
        self._player.stop()
        if proc is not None:
            try:
                proc.kill()
            except Exception:
                log.exception("SAPI süreci kapatılamadı")

    def read_text(self, text: str, lang: str | None = None) -> str | None:
        """Okur (bitene ya da durdurulana dek bloklar). Okuma zaten sürüyorsa onu durdurur.
        Dönüş: kullanıcıya gösterilecek hata metni ya da None."""
        with self._lock:
            if self._active:
                busy = True
            else:
                busy = False
                self._active = True
                self._stopped.clear()
        if busy:
            self.stop()
            return None
        try:
            text = (text or "").strip()
            if not text:
                return t("read.no_selection")
            lang = lang or self._detect(text)
            if lang is None:
                return t("read.detect_failed")
            speed = normalize_read_speed(self._speed_fn())
            edge_error = self._try_edge(text, lang, speed)
            if edge_error is None or self._stopped.is_set():
                return None
            return self._try_sapi(text, lang, speed, edge_error)
        finally:
            with self._lock:
                self._active = False
                self._proc = None

    def _try_edge(self, text, lang, speed) -> Exception | None:
        voice = pick_edge_voice(lang)
        if voice is None:
            return RuntimeError(f"no edge voice: {lang}")
        path = None
        try:
            path = self._synth(text, voice, EDGE_RATE[speed])
            if not self._stopped.is_set():
                self._player.play(path)
            return None
        except Exception as exc:
            log.warning("edge-tts okuma başarısız: %s", exc)
            return exc
        finally:
            if path:
                try:
                    os.remove(path)
                except OSError:
                    pass

    def _try_sapi(self, text, lang, speed, edge_error) -> str | None:
        try:
            voice = pick_sapi_voice(self._sapi_voices(), lang)
        except Exception:
            log.exception("SAPI sesleri okunamadı")
            voice = None
        if voice is None:
            return t("read.no_voice", lang=language_name(lang), error=edge_error)
        try:
            with self._lock:
                if self._stopped.is_set():
                    return None
                self._proc = self._sapi_speak(text, voice, SAPI_RATE[speed])
            self._proc.wait()
            return None
        except Exception as exc:
            log.exception("SAPI okuma başarısız")
            return t("read.failed", error=exc)


# --- Gerçek bileşenler (testlerde kullanılmaz) -----------------------------------------

def edge_synth(text: str, voice: str, rate: str) -> str:
    """edge-tts ile mp3 üretir (internet ister); geçici dosyanın yolunu döndürür."""
    import edge_tts
    fd, path = tempfile.mkstemp(suffix=".mp3", prefix="dikte-oku-")
    os.close(fd)
    try:
        asyncio.run(edge_tts.Communicate(text, voice, rate=rate).save(path))
    except BaseException:
        os.remove(path)
        raise
    return path


class MciPlayer:
    """winmm MCI ile mp3 çalar. play() oynatan thread'de bloklar ve cihazı aynı thread'de
    açıp kapatır; stop() yalnız bayrak koyar (MCI thread'ler arası çağrılmaz)."""

    ALIAS = "dikte_oku"

    def __init__(self):
        self._stop = threading.Event()

    @staticmethod
    def _mci(command: str) -> str:
        winmm = ctypes.windll.winmm
        buf = ctypes.create_unicode_buffer(256)
        code = winmm.mciSendStringW(command, buf, 255, 0)
        if code:
            err = ctypes.create_unicode_buffer(256)
            winmm.mciGetErrorStringW(code, err, 255)
            raise OSError(f"MCI: {err.value} ({command})")
        return buf.value

    def stop(self) -> None:
        self._stop.set()

    def play(self, path: str) -> None:
        self._stop.clear()
        self._mci(f'open "{path}" type mpegvideo alias {self.ALIAS}')
        try:
            self._mci(f"play {self.ALIAS}")
            while not self._stop.wait(0.1):
                if self._mci(f"status {self.ALIAS} mode") != "playing":
                    break
        finally:
            try:
                self._mci(f"stop {self.ALIAS}")
            except OSError:
                pass
            self._mci(f"close {self.ALIAS}")


_PS = ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command"]
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def sapi_voices() -> list[tuple[str, str]]:
    script = ("Add-Type -AssemblyName System.Speech; "
              "[Console]::OutputEncoding=[Text.Encoding]::UTF8; "
              "(New-Object System.Speech.Synthesis.SpeechSynthesizer).GetInstalledVoices() | "
              "ForEach-Object { $_.VoiceInfo.Name + '|' + $_.VoiceInfo.Culture.Name }")
    out = subprocess.run(_PS + [script], capture_output=True, timeout=20, creationflags=_NO_WINDOW)
    voices = []
    for line in out.stdout.decode("utf-8", "replace").splitlines():
        name, _, culture = line.strip().partition("|")
        if name and culture:
            voices.append((name, culture))
    return voices


def sapi_speak(text: str, voice: str, rate: int) -> subprocess.Popen:
    """PowerShell alt sürecinde okur; metin stdin'den (UTF-8) gider. Durdurmak için kill()."""
    script = ("Add-Type -AssemblyName System.Speech; "
              "[Console]::InputEncoding=(New-Object System.Text.UTF8Encoding $false); "
              "$s=New-Object System.Speech.Synthesis.SpeechSynthesizer; "
              f"$s.SelectVoice('{voice.replace(chr(39), chr(39) * 2)}'); $s.Rate={int(rate)}; "
              "$s.Speak([Console]::In.ReadToEnd())")
    proc = subprocess.Popen(_PS + [script], stdin=subprocess.PIPE, creationflags=_NO_WINDOW)
    proc.stdin.write(text.encode("utf-8"))
    proc.stdin.close()
    return proc


def default_detect(text: str) -> str | None:
    from dikte import offline_mt
    return offline_mt.detect_language(text, list(EDGE_VOICES))


def make_reader(speed_fn) -> Reader:
    return Reader(edge_synth, MciPlayer(), sapi_voices, sapi_speak, default_detect, speed_fn)
