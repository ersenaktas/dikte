"""Çeviri sağlayıcısı: hazır servis listesi, ayarlara uygulama ve yerel sunucu algılama.

Saf mantık (tk yok). Ağ erişimi yalnız detect_local_servers'ta ve enjekte edilebilir
`http_get(url, timeout) -> (status, json_or_None)` ile yapılır.
"""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from urllib.parse import urlsplit

DETECT_TIMEOUT = 0.8
_PREFERRED_MODELS = ("qwen", "gemma", "llama", "mistral", "aya", "translate")
_EMBED_MARKERS = ("embed",)  # "embedding" ve "nomic-embed" da bunu içerir


@dataclass(frozen=True)
class Preset:
    key: str
    kind: str  # "api" | "local" | "offline"
    base_url: str
    default_model: str
    needs_key: bool
    key_help_url: str | None
    i18n_key: str  # görünen ad; metni dil paketine başka biri ekler


PRESETS: dict[str, Preset] = {
    p.key: p for p in (
        Preset("offline", "offline", "", "", False, None, "provider.offline"),
        Preset("groq", "api", "https://api.groq.com/openai/v1", "qwen/qwen3.8-27b", True,
               "https://console.groq.com/keys", "provider.groq"),
        Preset("openai", "api", "https://api.openai.com/v1", "gpt-4o-mini", True,
               "https://platform.openai.com/api-keys", "provider.openai"),
        Preset("ollama", "local", "http://127.0.0.1:11434/v1", "", False, None, "provider.ollama"),
        Preset("lmstudio", "local", "http://127.0.0.1:1234/v1", "", False, None,
               "provider.lmstudio"),
        Preset("custom", "api", "", "", False, None, "provider.custom"),
    )
}
PRESET_ORDER: list[str] = list(PRESETS)

# Algılanacak yerel adaylar: (preset anahtarı, base_url)
LOCAL_CANDIDATES: list[tuple[str, str]] = [
    ("ollama", "http://127.0.0.1:11434/v1"),
    ("lmstudio", "http://127.0.0.1:1234/v1"),
    ("lmstudio", "http://127.0.0.1:1235/v1"),
]


@dataclass(frozen=True)
class DetectedServer:
    preset_key: str
    base_url: str
    models: list[str]


def _norm_url(url: str) -> str:
    url = (url or "").strip().lower().rstrip("/")
    parts = urlsplit(url)
    if parts.hostname == "localhost":
        url = url.replace("//localhost", "//127.0.0.1", 1)
    return url


def match_preset(base_url: str, provider: str) -> str:
    """Mevcut ayarlara denk gelen hazır servis anahtarı; yoksa "custom"."""
    if (provider or "").strip().lower() == "offline":
        return "offline"
    url = _norm_url(base_url)
    if not url:
        return "custom"
    for key in PRESET_ORDER:
        p = PRESETS[key]
        if p.kind != "offline" and p.base_url and _norm_url(p.base_url) == url:
            return key
    if any(k == "lmstudio" and _norm_url(u) == url for k, u in LOCAL_CANDIDATES):
        return "lmstudio"
    return "custom"


def preset_settings(key: str, model: str | None = None, *, primary: bool = True,
                    base_url: str | None = None) -> dict:
    """Hazır servis için Settings alanlarının yeni değerleri (API anahtarına dokunmaz).

    base_url: yerel sunucu alternatif portta (ör. 1235) algılandıysa onu geçir.
    primary: yerel sunucu çeviri için birincil mi (translate_provider="local")."""
    p = PRESETS[key]
    if p.kind == "offline":
        return {"translate_provider": "offline"}
    if p.kind == "local":
        out = {"local_base_url": base_url or p.base_url, "local_model": model or ""}
        if primary:
            out["translate_provider"] = "local"
        return out
    out = {"translate_provider": "api", "translate_model": model or p.default_model}
    if p.base_url or base_url:
        out["translate_base_url"] = base_url or p.base_url
    return out


def apply_preset(settings, key: str, *, model: str | None = None, primary: bool = True,
                 base_url: str | None = None) -> dict:
    """preset_settings değerlerini Settings üzerine yazar; uygulanan dict'i döndürür."""
    values = preset_settings(key, model, primary=primary, base_url=base_url)
    for name, value in values.items():
        setattr(settings, name, value)
    return values


def _default_http_get(url: str, timeout: float):
    import requests
    resp = requests.get(url, timeout=timeout)
    try:
        return resp.status_code, resp.json()
    except ValueError:
        return resp.status_code, None


def is_embedding_model(name: str) -> bool:
    return any(m in name.lower() for m in _EMBED_MARKERS)


def _probe(candidate, http_get) -> DetectedServer | None:
    key, base = candidate
    try:
        status, data = http_get(base + "/models", DETECT_TIMEOUT)
        if status != 200 or not isinstance(data, dict) or not isinstance(data.get("data"), list):
            return None
        ids = [m["id"] for m in data["data"] if isinstance(m, dict) and isinstance(m.get("id"), str)]
    except Exception:
        return None
    return DetectedServer(key, base, [i for i in ids if not is_embedding_model(i)])


def detect_local_servers(http_get=None) -> list[DetectedServer]:
    """Çalışan OpenAI uyumlu yerel sunucuları bulur; hata/zaman aşımı adayı yok sayar."""
    http_get = http_get or _default_http_get
    with ThreadPoolExecutor(max_workers=len(LOCAL_CANDIDATES)) as pool:
        results = list(pool.map(lambda c: _probe(c, http_get), LOCAL_CANDIDATES))
    return [r for r in results if r is not None]


def pick_default_model(preset_key: str, models: list[str]) -> str:
    """Çeviri için makul varsayılan: tercih sırasındaki ilk eşleşme, yoksa ilk model."""
    if not models:
        return ""
    for word in _PREFERRED_MODELS:
        for m in models:
            if word in m.lower():
                return m
    return models[0]
