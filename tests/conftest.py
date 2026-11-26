import pytest

from dikte import i18n


@pytest.fixture(autouse=True)
def _turkish_ui():
    """Testler Türkçe metin bekler: her test arayüz dili tr ile başlar ve biter."""
    i18n.set_language("tr")
    yield
    i18n.set_language("tr")
