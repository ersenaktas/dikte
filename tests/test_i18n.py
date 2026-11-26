import json
import re

from dikte import i18n
from dikte.config import LANGUAGES, language_name, load_settings, normalize_ui_language
from dikte.i18n import resolve_language, set_language, t

PLACEHOLDER = re.compile(r"\{([a-z_]*)\}")


def _pack(code):
    return json.loads((i18n.LANG_DIR / f"{code}.json").read_text(encoding="utf-8"))


def test_tr_and_en_have_identical_keys():
    assert _pack("tr").keys() == _pack("en").keys()


def test_placeholders_match_between_languages():
    tr, en = _pack("tr"), _pack("en")
    for key in tr:
        assert set(PLACEHOLDER.findall(tr[key])) == set(PLACEHOLDER.findall(en[key])), key


def test_every_supported_language_has_a_name():
    for code in LANGUAGES:
        assert f"lang.{code}" in _pack("tr") and f"lang.{code}" in _pack("en")
        assert _pack("tr")[f"lang.{code}"] == LANGUAGES[code]


def test_available_languages_read_name_from_pack():
    langs = i18n.available_languages()
    assert langs["tr"] == "Türkçe" and langs["en"] == "English"


def test_t_formats_placeholders():
    assert t("status.idle", key="F8") == "Hazır – F8 basılı tut"
    set_language("en")
    assert t("status.idle", key="F8") == "Ready – hold F8"


def test_missing_key_falls_back_to_reference_then_key(monkeypatch):
    set_language("en")
    monkeypatch.setitem(i18n._cache, "en", {"_name": "English"})
    assert t("app.ready") == "Hazır"  # en'de yok → tr
    assert t("yok.boyle.bir.anahtar") == "yok.boyle.bir.anahtar"


def test_missing_format_argument_does_not_crash():
    assert t("status.idle") == "Hazır – {key} basılı tut"
    assert t("status.idle", other="x") == "Hazır – {key} basılı tut"


def test_set_language_unknown_falls_back_to_english():
    set_language("xx")
    assert i18n.current_language() == "en"
    set_language("tr")
    assert i18n.current_language() == "tr"


def test_resolve_language():
    assert resolve_language("auto", "tr-TR") == "tr"
    assert resolve_language("auto", "tr_TR") == "tr"
    assert resolve_language("auto", "en-US") == "en"
    assert resolve_language("auto", "de-DE") == "en"  # desteklenmeyen sistem dili
    assert resolve_language("auto", None) == "en"
    assert resolve_language("auto", "") == "en"
    assert resolve_language("tr", "en-US") == "tr"  # açık seçim sistem dilini ezer
    assert resolve_language("EN", "tr-TR") == "en"
    assert resolve_language("xx", "tr-TR") == "en"


def test_language_name_follows_ui_language():
    assert language_name("de") == "Almanca" and language_name("auto") == "Otomatik"
    set_language("en")
    assert language_name("de") == "German" and language_name("auto") == "Auto"
    assert language_name("qq") == "qq"


def test_ui_language_normalize_and_default(tmp_path):
    assert normalize_ui_language("auto") == "auto"
    assert normalize_ui_language(" EN ") == "en"
    for bad in ("xx", "", None, 5, ["tr"]):
        assert normalize_ui_language(bad) == "auto"
    assert load_settings(tmp_path / "yok.json").ui_language == "auto"
    f = tmp_path / "s.json"
    f.write_text(json.dumps({"ui_language": "klingon"}), encoding="utf-8")
    assert load_settings(f).ui_language == "auto"
    f.write_text(json.dumps({"ui_language": "en"}), encoding="utf-8")
    assert load_settings(f).ui_language == "en"
