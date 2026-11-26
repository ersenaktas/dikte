import pytest


# --- Ayarlar penceresi ve durum penceresi yardımcıları ---------------------------------

def test_settings_helpers():
    from dikte.ayarlar import download_percent, offline_state_text
    assert offline_state_text(True) == "Model hazır"
    assert offline_state_text(False) == "Model indirilmedi"
    assert download_percent(0.0) == 0 and download_percent(0.256) == 26
    assert download_percent(1.0) == 100 and download_percent(2) == 100 and download_percent(-1) == 0


def test_status_window_gets_short_offline_hint():
    from dikte.__main__ import short_translate_error, with_short_errors
    from dikte.translate import TranslateError

    plain = TranslateError("API anahtarı boş")
    assert short_translate_error(plain) is plain
    missing = TranslateError("uzun metin", offline_missing=True, detail="API anahtarı boş")
    short = short_translate_error(missing)
    assert isinstance(short, TranslateError) and short.offline_missing
    assert str(short).startswith("Çevrimdışı model yok: Ayarlar'dan indirebilirsiniz")
    assert "API anahtarı boş" in str(short)

    def failing(text, target_lang):
        raise missing

    with pytest.raises(TranslateError) as ei:
        with_short_errors(failing)("merhaba", target_lang="en")
    assert str(ei.value).startswith("Çevrimdışı model yok")
    assert with_short_errors(lambda text, target_lang: text.upper())("a", target_lang="en") == "A"
