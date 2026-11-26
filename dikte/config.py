from dataclasses import dataclass, field, asdict
from pathlib import Path
import json
import os

from dikte.i18n import available_languages, t

DEFAULT_HOTKEYS = {"dictate": "f8", "tr_to_en": "f9", "en_to_tr": "f10",
                   "translate_window": "f7"}
DEFAULT_DICTATE_LANGUAGES = ["tr", "en"]
DEFAULT_SELECTION_LANGUAGES = ["tr", "en"]
DEFAULT_TRANSLATE_MODES = {"tr_to_en": ["tr", "en"], "en_to_tr": ["en", "tr"]}
# Desteklenen diller: ISO kodu → Türkçe ad (kod kümesi + çeviri istemi). Arayüzde gösterilen ad
# dil paketinden gelir: language_name(kod) → lang.<kod>.
LANGUAGES = {
    "tr": "Türkçe", "en": "İngilizce", "de": "Almanca", "fr": "Fransızca",
    "es": "İspanyolca", "it": "İtalyanca", "pt": "Portekizce", "ru": "Rusça",
    "ar": "Arapça", "fa": "Farsça", "nl": "Felemenkçe", "ja": "Japonca",
    "zh": "Çince", "ko": "Korece", "az": "Azerbaycanca",
}
# "Otomatik": Whisper tüm dillerle kendisi algılar. Dikte dili ve çeviri kaynağı olabilir;
# hedef dil olamaz. Bilerek LANGUAGES'a eklenmedi (hedef seçeneklerinde çıkmasın).
AUTO = "auto"  # arayüzdeki adı: language_name(AUTO)
# Çeviri sağlayıcısı: api (birincil API), local (Ollama/LM Studio), offline (yalnız NLLB-200)
TRANSLATE_PROVIDERS = ("api", "local", "offline")
DEFAULT_SETTINGS_PATH = Path(__file__).resolve().parent / "settings.json"


@dataclass
class Settings:
    hotkeys: dict[str, str] = field(default_factory=lambda: dict(DEFAULT_HOTKEYS))
    asr_model: str = "medium"
    asr_device: str = "auto"
    min_record_ms: int = 400
    max_record_s: int = 600
    translate_provider: str = "api"
    translate_base_url: str = "https://api.openai.com/v1"
    translate_api_key: str = ""
    translate_model: str = "gpt-4o-mini"
    fallback_to_local: bool = True
    local_base_url: str = "http://127.0.0.1:1234/v1"
    local_model: str = ""
    offline_fallback: bool = True  # model yerelde varsa son çare; indirmeyi tetiklemez
    language_auto: bool = True
    dictate_languages: list[str] = field(default_factory=lambda: list(DEFAULT_DICTATE_LANGUAGES))
    translate_modes: dict[str, list[str]] = field(
        default_factory=lambda: {m: list(p) for m, p in DEFAULT_TRANSLATE_MODES.items()})
    selection_languages: list[str] = field(
        default_factory=lambda: list(DEFAULT_SELECTION_LANGUAGES))
    ui_language: str = AUTO  # "auto" (sistem dili) ya da dikte/lang/ içindeki bir kod
    output_dir: Path = Path("kayitlar")
    load_error: str | None = field(default=None, repr=False)


def language_name(code: str) -> str:
    """Dil kodunun arayüz dilindeki adı (lang.<kod>); "auto" → Otomatik/Auto."""
    name = t(f"lang.{code}")
    return name if name != f"lang.{code}" else LANGUAGES.get(code, code)


def normalize_translate_provider(value) -> str:
    """api / local / offline; bilinmeyen değer "api"."""
    code = value.strip().lower() if isinstance(value, str) else ""
    return code if code in TRANSLATE_PROVIDERS else TRANSLATE_PROVIDERS[0]


def normalize_ui_language(value) -> str:
    """Arayüz dili: "auto" ya da lang/ içindeki bir kod; aksi halde "auto"."""
    code = value.strip().lower() if isinstance(value, str) else ""
    return code if code == AUTO or code in available_languages() else AUTO


def normalize_dictate_languages(value) -> list[str]:
    """Geçerli, tekrarsız dil kodları; ["auto"] tek başına geçerli. Geçersiz/karışıksa varsayılan."""
    if not isinstance(value, (list, tuple)):
        return list(DEFAULT_DICTATE_LANGUAGES)
    codes = [c.strip().lower() for c in value if isinstance(c, str)]
    if AUTO in codes:
        return [AUTO] if codes == [AUTO] else list(DEFAULT_DICTATE_LANGUAGES)
    langs = []
    for code in codes:
        if code in LANGUAGES and code not in langs:
            langs.append(code)
    return langs or list(DEFAULT_DICTATE_LANGUAGES)


def normalize_selection_languages(value) -> list[str]:
    """Seçim çevirisi çifti [A, B]: iki farklı, desteklenen dil (auto olamaz). Aksi halde varsayılan."""
    if isinstance(value, (list, tuple)) and len(value) == 2 and all(isinstance(c, str) for c in value):
        a, b = value[0].strip().lower(), value[1].strip().lower()
        if a in LANGUAGES and b in LANGUAGES and a != b:
            return [a, b]
    return list(DEFAULT_SELECTION_LANGUAGES)


def normalize_translate_modes(value) -> dict[str, list[str]]:
    """Eksik/geçersiz modlar varsayılana düşer; [kaynak, hedef]: kaynak desteklenen dil ya da
    "auto", hedef desteklenen dil (asla auto); auto olmayan kaynak hedeften farklı olmalı."""
    value = value if isinstance(value, dict) else {}
    out = {}
    for mode, default in DEFAULT_TRANSLATE_MODES.items():
        pair = value.get(mode)
        if isinstance(pair, (list, tuple)) and len(pair) == 2 and all(isinstance(c, str) for c in pair):
            src, dst = pair[0].strip().lower(), pair[1].strip().lower()
            if (src == AUTO or src in LANGUAGES) and dst in LANGUAGES and src != dst:
                out[mode] = [src, dst]
                continue
        out[mode] = list(default)
    return out


def load_settings(path: Path | None = None) -> Settings:
    path = Path(path) if path else DEFAULT_SETTINGS_PATH
    data: dict = {}
    error = None
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            data, error = {}, t("config.load_error", error=exc)
    hotkeys = {**DEFAULT_HOTKEYS, **data.pop("hotkeys", {})}
    known = {f for f in Settings.__dataclass_fields__ if f not in ("hotkeys", "load_error")}
    s = Settings(hotkeys=hotkeys, **{k: v for k, v in data.items() if k in known})
    s.dictate_languages = normalize_dictate_languages(s.dictate_languages)
    s.translate_modes = normalize_translate_modes(s.translate_modes)
    s.selection_languages = normalize_selection_languages(s.selection_languages)
    s.ui_language = normalize_ui_language(s.ui_language)
    s.translate_provider = normalize_translate_provider(s.translate_provider)
    if not isinstance(s.offline_fallback, bool):
        s.offline_fallback = True
    s.output_dir = Path(s.output_dir)
    if not s.output_dir.is_absolute():
        s.output_dir = path.parent / s.output_dir
    if not s.translate_api_key:
        s.translate_api_key = os.environ.get("DIKTE_API_KEY", "")
    s.load_error = error
    return s


def save_settings(settings: Settings, path: Path | None = None) -> None:
    path = Path(path) if path else DEFAULT_SETTINGS_PATH
    data = asdict(settings)
    data.pop("load_error", None)
    data["output_dir"] = str(settings.output_dir)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
