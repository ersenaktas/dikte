from dataclasses import dataclass, field, asdict
from pathlib import Path
import json
import os

DEFAULT_HOTKEYS = {"dictate": "f8", "tr_to_en": "f9", "en_to_tr": "f10"}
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
    language_auto: bool = True
    output_dir: Path = Path("kayitlar")
    load_error: str | None = field(default=None, repr=False)


def load_settings(path: Path | None = None) -> Settings:
    path = Path(path) if path else DEFAULT_SETTINGS_PATH
    data: dict = {}
    error = None
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            data, error = {}, f"settings.json okunamadı: {exc}"
    hotkeys = {**DEFAULT_HOTKEYS, **data.pop("hotkeys", {})}
    known = {f for f in Settings.__dataclass_fields__ if f not in ("hotkeys", "load_error")}
    s = Settings(hotkeys=hotkeys, **{k: v for k, v in data.items() if k in known})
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
