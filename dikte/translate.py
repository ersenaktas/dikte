"""OpenAI uyumlu /chat/completions istemcisi: API birincil, yerel (LM Studio) yedek."""
import requests

SYSTEM_PROMPT = (
    "You are a translation engine. Translate the user's text into the target language "
    "(ISO code: {lang}). Reply with ONLY the translation, no quotes, no explanation."
)


LOCAL_TIMEOUT = 90.0


class TranslateError(Exception):
    pass


def translate(text: str, provider: str, base_url: str, api_key: str, model: str,
              target_lang: str, timeout: float = 20.0) -> str:
    if provider == "api" and not api_key:
        raise TranslateError("Çeviri API anahtarı boş")
    url = base_url.rstrip("/") + "/chat/completions"
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    body = {
        "model": model,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT.format(lang=target_lang)},
            {"role": "user", "content": text},
        ],
        "temperature": 0,
    }
    try:
        resp = requests.post(url, headers=headers, json=body, timeout=timeout)
        resp.raise_for_status()
        out = resp.json()["choices"][0]["message"]["content"].strip()
    except Exception as exc:
        raise TranslateError(f"Çeviri başarısız ({provider}): {exc}") from exc
    if not out:
        raise TranslateError(f"Çeviri boş döndü ({provider})")
    return out


def _translate_local(text: str, settings, target_lang: str) -> str:
    # Yerel model ilk istekte belleğe yüklenirken 20 sn'yi aşabilir.
    return translate(text, "local", settings.local_base_url, "", settings.local_model,
                     target_lang, timeout=LOCAL_TIMEOUT)


def translate_with_fallback(text: str, settings, target_lang: str) -> str:
    if settings.translate_provider == "local":
        return _translate_local(text, settings, target_lang)
    try:
        return translate(text, settings.translate_provider, settings.translate_base_url,
                         settings.translate_api_key, settings.translate_model, target_lang)
    except TranslateError as exc:
        first = exc
    if not (settings.fallback_to_local and settings.translate_provider == "api"):
        raise first
    try:
        return _translate_local(text, settings, target_lang)
    except TranslateError as second:
        raise TranslateError(f"{first}; yerel yedek: {second}") from first
