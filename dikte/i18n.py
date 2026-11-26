"""Arayüz dil paketi: dikte/lang/<kod>.json ({"anahtar": "metin"}), `t()` ile çeviri.

Yeni dil eklemek için yalnız bir JSON dosyası yeter (`_name`: dilin kendi dilindeki adı).
Eksik anahtar önce referans dil `tr`'den, o da yoksa anahtarın kendisiyle döner; asla çökmez.
Bu modül dikte içinden hiçbir şey içe aktarmaz (config buradan içe aktarır).
"""
from pathlib import Path
import json
import logging
import re

log = logging.getLogger(__name__)

LANG_DIR = Path(__file__).resolve().parent / "lang"
REFERENCE = "tr"  # referans dil: tüm anahtarlar burada; eksik çeviriler buradan gelir
FALLBACK = "en"  # desteklenmeyen dil seçilirse
AUTO = "auto"

_cache: dict[str, dict[str, str]] = {}
_current = REFERENCE


def _load(code: str) -> dict[str, str]:
    if code not in _cache:
        try:
            data = json.loads((LANG_DIR / f"{code}.json").read_text(encoding="utf-8-sig"))
            _cache[code] = {k: v for k, v in data.items() if isinstance(v, str)}
        except (OSError, ValueError, AttributeError):
            log.exception("Dil dosyası okunamadı: %s", code)
            _cache[code] = {}
    return _cache[code]


def available_languages() -> dict[str, str]:
    """lang/ klasöründeki diller: kod → kendi dilindeki ad (`_name`)."""
    return {p.stem: _load(p.stem).get("_name", p.stem) for p in sorted(LANG_DIR.glob("*.json"))}


def set_language(code: str) -> None:
    """Etkin arayüz dilini değiştirir; bilinmeyen kod `en`'e düşer."""
    global _current
    _current = code if code in available_languages() else FALLBACK


def current_language() -> str:
    return _current


def t(key: str, /, **fmt) -> str:
    """Anahtarın etkin dildeki metni; yer tutucular str.format ile doldurulur."""
    text = _load(_current).get(key)
    if text is None:
        text = _load(REFERENCE).get(key, key)
    if not fmt:
        return text
    try:
        return text.format(**fmt)
    except (KeyError, IndexError, ValueError):
        log.warning("Çeviri biçimlenemedi: %s", key)
        return text


def resolve_language(setting: str | None, system_locale: str | None) -> str:
    """Ayardaki dil ("auto" ya da kod) + sistem yerel ayarı ("tr-TR", "tr_TR", "en") → dil kodu.
    "auto" sistem diline bakar; desteklenmeyen dil `en`'e düşer."""
    available = available_languages()
    code = (setting or AUTO).strip().lower()
    if code != AUTO:
        return code if code in available else FALLBACK
    prefix = re.split(r"[-_.@]", (system_locale or "").strip().lower())[0]
    return prefix if prefix in available else FALLBACK


def system_locale() -> str | None:
    """Windows kullanıcı yerel ayarı (örn. "tr-TR"); alınamazsa None."""
    try:
        import ctypes
        buf = ctypes.create_unicode_buffer(85)
        if ctypes.windll.kernel32.GetUserDefaultLocaleName(buf, 85):
            return buf.value
    except Exception:
        pass
    try:
        import locale
        return locale.getlocale()[0]
    except Exception:
        return None
