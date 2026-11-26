"""Çeviri zinciri: API (OpenAI uyumlu /chat/completions) → yerel (Ollama/LM Studio) →
çevrimdışı (NLLB-200, yalnız model yerelde varsa)."""
import requests

from dikte import offline_mt
from dikte.config import AUTO, LANGUAGES
from dikte.i18n import t

SYSTEM_PROMPT = (
    "You are a translation engine. Translate the user's text into the target language "
    "(ISO code: {lang}). Reply with ONLY the translation, no quotes, no explanation."
)

BETWEEN_PROMPT = (
    "Translate the user's text. If it is written in {a}, translate it into {b}; "
    "otherwise translate it into {a}. Reply with ONLY the translation, no quotes, no explanation."
)

LOCAL_TIMEOUT = 90.0


class TranslateError(Exception):
    """offline_missing: zincir başarısız ve çevrimdışı model indirilmemiş; detail: ipucu
    eklenmeden önceki hata metni (durum penceresinde kısa gösterim için)."""

    def __init__(self, message: str = "", offline_missing: bool = False, detail: str | None = None):
        super().__init__(message)
        self.offline_missing = offline_missing
        self.detail = detail if detail is not None else message


def translate(text: str, provider: str, base_url: str, api_key: str, model: str,
              target_lang: str, timeout: float = 20.0, system_prompt: str | None = None) -> str:
    if provider == "api" and not api_key:
        raise TranslateError(t("translate.api_key_empty"))
    url = base_url.rstrip("/") + "/chat/completions"
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    body = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt or SYSTEM_PROMPT.format(lang=target_lang)},
            {"role": "user", "content": text},
        ],
        "temperature": 0,
    }
    try:
        resp = requests.post(url, headers=headers, json=body, timeout=timeout)
        resp.raise_for_status()
        out = resp.json()["choices"][0]["message"]["content"].strip()
    except Exception as exc:
        raise TranslateError(t("translate.failed", provider=provider, error=exc)) from exc
    if not out:
        raise TranslateError(t("translate.empty", provider=provider))
    return out


def _translate_local(text: str, settings, target_lang: str, system_prompt: str | None = None) -> str:
    # Yerel model ilk istekte belleğe yüklenirken 20 sn'yi aşabilir.
    return translate(text, "local", settings.local_base_url, "", settings.local_model,
                     target_lang, timeout=LOCAL_TIMEOUT, system_prompt=system_prompt)


def between_direction(detected: str | None, a: str, b: str) -> tuple[str, str]:
    """İki dilli çevirinin yönü (kaynak, hedef): metin A ise A→B; değilse (B ya da
    algılanamadı) B→A — BETWEEN_PROMPT'taki "aksi halde A'ya" kuralı."""
    return (a, b) if detected == a else (b, a)


def _translate_offline(offline_call) -> str:
    try:
        out = offline_call()
    except Exception as exc:
        raise TranslateError(t("translate.failed", provider="offline", error=exc)) from exc
    if not out:
        raise TranslateError(t("translate.empty", provider="offline"))
    return out


def _offline_missing_error(error) -> TranslateError:
    return TranslateError(t("offline.with_hint", error=error, hint=t("offline.hint_download")),
                          offline_missing=True, detail=str(error))


def _with_fallback(text: str, settings, target_lang: str, system_prompt: str | None,
                   offline_call) -> str:
    """API → yerel → çevrimdışı. offline_call(): çevrimdışı çeviriyi yapan çağrı."""
    if settings.translate_provider == "offline":
        if not offline_mt.is_available():
            raise _offline_missing_error(t("offline.not_downloaded"))
        return _translate_offline(offline_call)
    try:
        if settings.translate_provider == "local":
            return _translate_local(text, settings, target_lang, system_prompt)
        try:
            return translate(text, settings.translate_provider, settings.translate_base_url,
                             settings.translate_api_key, settings.translate_model, target_lang,
                             system_prompt=system_prompt)
        except TranslateError as exc:
            first = exc
        if not (settings.fallback_to_local and settings.translate_provider == "api"):
            raise first
        try:
            return _translate_local(text, settings, target_lang, system_prompt)
        except TranslateError as second:
            raise TranslateError(t("translate.local_fallback", first=first, second=second)) from first
    except TranslateError as exc:
        failed = exc
    if not getattr(settings, "offline_fallback", True):
        raise failed
    if not offline_mt.is_available():
        raise _offline_missing_error(failed) from failed
    try:
        return _translate_offline(offline_call)
    except TranslateError as offline_exc:
        raise TranslateError(t("offline.fallback_failed", first=failed, second=offline_exc)) from failed


def translate_with_fallback(text: str, settings, target_lang: str) -> str:
    return _with_fallback(text, settings, target_lang, None,
                          lambda: offline_mt.translate(text, AUTO, target_lang))


def translate_between(text: str, a: str, b: str, settings) -> str:
    """İki dilli çeviri: metin A dilindeyse B'ye, değilse A'ya. API → yerel → çevrimdışı."""
    names = lambda c: f"{LANGUAGES.get(c, c)} ({c})"  # noqa: E731
    prompt = BETWEEN_PROMPT.format(a=names(a), b=names(b))

    def offline_call():
        source, target = between_direction(offline_mt.detect_language(text, [a, b]), a, b)
        return offline_mt.translate(text, source, target)

    return _with_fallback(text, settings, a, prompt, offline_call)
