"""OpenAI uyumlu /chat/completions istemcisi: API birincil, yerel (LM Studio) yedek."""
import requests

from dikte.config import LANGUAGES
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
    pass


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


def _with_fallback(text: str, settings, target_lang: str, system_prompt: str | None) -> str:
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


def translate_with_fallback(text: str, settings, target_lang: str) -> str:
    return _with_fallback(text, settings, target_lang, None)


def translate_between(text: str, a: str, b: str, settings) -> str:
    """İki dilli çeviri: metin A dilindeyse B'ye, değilse A'ya. API birincil, yerel yedek."""
    names = lambda c: f"{LANGUAGES.get(c, c)} ({c})"  # noqa: E731
    prompt = BETWEEN_PROMPT.format(a=names(a), b=names(b))
    return _with_fallback(text, settings, a, prompt)
