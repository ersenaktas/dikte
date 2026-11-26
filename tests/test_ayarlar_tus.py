from dikte.ayarlar import keysym_to_key


def test_function_key_and_letters_lowercase():
    assert keysym_to_key("F7") == "f7"
    assert keysym_to_key("Pause") == "pause"


def test_special_names_mapped():
    assert keysym_to_key("Prior") == "page up"
    assert keysym_to_key("Return") == "enter"


def test_modifiers_and_tab_ignored():
    assert keysym_to_key("Tab") is None
    assert keysym_to_key("Shift_L") is None
