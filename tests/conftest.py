import pytest

from dikte import i18n


@pytest.fixture(autouse=True)
def _turkish_ui():
    """Testler Türkçe metin bekler: her test arayüz dili tr ile başlar ve biter."""
    i18n.set_language("tr")
    yield
    i18n.set_language("tr")


@pytest.fixture(autouse=True)
def _no_real_mutex(monkeypatch):
    """Testler asla gerçek tek örnek mutex'i almaz (ya da gerçek ileti kutusu açmaz)."""
    from dikte import tekil
    monkeypatch.setattr(tekil, "acquire", lambda name=tekil.MUTEX_NAME: True)
    monkeypatch.setattr(tekil, "message_box", lambda text, title="Dikte": None)


@pytest.fixture(autouse=True)
def _no_offline_model(monkeypatch):
    """Testler gerçek HF önbelleğine/modele dokunmaz: çevrimdışı model varsayılan olarak 'yok'.
    Çevrimdışı yolu deneyen testler bunları kendileri yamalar."""
    from dikte import offline_mt

    def no_model(*a, **kw):
        raise AssertionError("testte gerçek çevrimdışı model çağrıldı")

    monkeypatch.setattr(offline_mt, "is_available", lambda cache_dir=None: False)
    monkeypatch.setattr(offline_mt, "_get_model", no_model)
    monkeypatch.setattr(offline_mt, "_model", None)
