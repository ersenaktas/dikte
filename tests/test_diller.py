from dikte.ayarlar import (choice_to_code, code_to_choice, language_choices,
                           parse_language_list, validate_pair)
from dikte.config import LANGUAGES, Settings
from dikte.tray import mode_label


def test_choice_code_roundtrip():
    assert code_to_choice("tr") == "tr – Türkçe"
    assert choice_to_code("tr – Türkçe") == "tr"
    assert choice_to_code("EN") == "en"
    assert len(language_choices()) == len(LANGUAGES)
    assert all(choice_to_code(c) in LANGUAGES for c in language_choices())


def test_parse_language_list():
    assert parse_language_list("tr, en") == ["tr", "en"]
    assert parse_language_list(" DE;fr tr,de") == ["de", "fr", "tr"]
    assert parse_language_list("") is None
    assert parse_language_list("tr,xx") is None


def test_validate_pair():
    assert validate_pair("tr", "en", "F9") is None
    assert "aynı" in validate_pair("tr", "tr", "F9")
    assert validate_pair("", "en", "F9") is not None


def test_tray_labels_default_and_custom():
    s = Settings()
    assert mode_label("dictate", s) == "Dikte"
    assert mode_label("tr_to_en", s) == "Türkçe→İngilizce"
    assert mode_label("en_to_tr", s) == "İngilizce→Türkçe"
    s.translate_modes["tr_to_en"] = ["de", "fr"]
    assert mode_label("tr_to_en", s) == "Almanca→Fransızca"
    assert mode_label("tr_to_en") == "Türkçe→İngilizce"  # ayar verilmezse varsayılan


def test_auto_in_settings_helpers():
    assert parse_language_list("auto") == ["auto"]
    assert parse_language_list("auto, tr") is None
    assert validate_pair("auto", "en", "F9") is None
    assert validate_pair("tr", "auto", "F9") is not None
    assert language_choices(with_auto=True)[0] == "auto – Otomatik"
    assert "auto – Otomatik" not in language_choices()  # hedef listede yok
    assert choice_to_code("auto – Otomatik") == "auto"
    assert code_to_choice("auto") == "auto – Otomatik"


def test_tray_label_auto_source():
    s = Settings()
    s.translate_modes["tr_to_en"] = ["auto", "en"]
    assert mode_label("tr_to_en", s) == "Otomatik→İngilizce"


def test_validate_selection_pair():
    from dikte.ayarlar import validate_selection_pair as v
    assert v("tr", "en") is None
    assert v("tr", "tr") is not None
    assert v("auto", "en") is not None
    assert v("tr", "") is not None


def test_ui_language_choices_auto_first_and_native_names():
    from dikte.ayarlar import ui_language_choices
    from dikte.i18n import set_language
    choices = ui_language_choices()
    assert list(choices)[0] == "auto" and choices["auto"] == "Otomatik"
    assert choices["tr"] == "Türkçe" and choices["en"] == "English"
    set_language("en")
    assert ui_language_choices()["auto"] == "Auto" and ui_language_choices()["tr"] == "Türkçe"


def test_language_choices_follow_ui_language():
    from dikte.i18n import set_language
    set_language("en")
    assert code_to_choice("de") == "de – German"
    assert language_choices(with_auto=True)[0] == "auto – Auto"
    assert choice_to_code("de – German") == "de"
    assert mode_label("tr_to_en", Settings()) == "Turkish→English"
