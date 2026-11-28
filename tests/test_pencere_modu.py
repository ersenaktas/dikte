"""Durum penceresi görünüm modu (auto/box/dot): saf mantık ve ayar geçişi."""
import json

from dikte.arayuz import MESSAGE_TTL_S, Arayuz
from dikte.config import (DEFAULT_SETTINGS_PATH, load_settings, migrate_window_mode,
                          normalize_window_mode, save_settings, save_window_mode)


# --- DotController / çift tık / renkler ----------------------------------------------

def test_box_mode_never_dots():
    from dikte.arayuz import DotController
    c = DotController(6.0, mode="box")
    for st in ("idle", "loading", "recording", "processing"):
        for t0 in (0.0, 6.0, 600.0):
            assert c.update(st, False, t0) is False


def test_dot_mode_always_dot_except_message():
    from dikte.arayuz import DotController
    c = DotController(6.0, mode="dot")
    for st in ("idle", "loading", "recording", "processing"):
        assert c.update(st, False, 0.0) is True  # beklemeden, her durumda nokta
    assert c.update("idle", True, 1.0) is False  # mesaj: kutuya genişler
    assert c.update("processing", True, 1.0) is False
    assert c.update("idle", False, 1.1) is True  # mesaj bitince hemen nokta
    assert c.update("recording", True, 2.0) is True  # kayıtta nokta kırmızı kalır


def test_dot_mode_message_via_viewmodel():
    from dikte.arayuz import DotController, ViewModel
    vm, c = ViewModel(), DotController(6.0, mode="dot")
    vm.set_state("idle", 0.0)
    assert c.update(vm.state, vm.message_active(0.0), 0.0) is True
    vm.show_message("hata", 1.0)
    assert c.update(vm.state, vm.message_active(2.0), 2.0) is False
    end = 1.0 + MESSAGE_TTL_S + 0.1
    assert c.update(vm.state, vm.message_active(end), end) is True


def test_set_mode_switches_and_auto_restarts_timer():
    from dikte.arayuz import DotController
    c = DotController(6.0, mode="dot")
    c.set_mode("auto", 100.0)
    assert c.auto_dot and c.update("idle", False, 100.0) is False
    assert c.update("idle", False, 106.0) is True
    c.set_mode("box", 107.0)
    assert c.update("idle", False, 108.0) is False
    c.set_mode("bozuk", 109.0)
    assert c.mode == "auto"


def test_double_click_cycle():
    from dikte.arayuz import next_mode_on_double_click as nxt
    assert nxt("auto") == "box" and nxt("box") == "auto" and nxt("dot") == "auto"
    assert nxt(nxt(nxt("auto"))) == "box"


def test_dot_colors_per_state():
    from dikte import tema
    from dikte.arayuz import dot_colors
    assert dot_colors("idle")[:2] == (tema.BG_BOTTOM, tema.ACCENT)
    assert dot_colors("recording")[:2] == (tema.DANGER, "#ffffff")
    assert dot_colors("loading")[0] == tema.ACCENT
    assert dot_colors("processing")[0] == tema.CHIP == "#3a5488"
    assert dot_colors("garip") == dot_colors("idle")
    assert len({dot_colors(s)[0] for s in ("idle", "recording", "loading", "processing")}) == 4


def test_position_file_no_longer_writes_auto_dot(tmp_path):
    from dikte.arayuz import load_position, load_scale, save_position
    p = tmp_path / "pencere.json"
    p.write_text(json.dumps({"x": 5, "y": 6, "scale": 1.2, "auto_dot": False}), encoding="utf-8")
    assert load_position(p) == (5, 6) and load_scale(p) == 1.2  # eski alan yok sayılır
    save_position(p, 7, 8, 1.5)
    assert json.loads(p.read_text(encoding="utf-8")) == {"x": 7, "y": 8, "scale": 1.5}


def test_set_mode_is_immediate_normalized_and_queued():
    a = Arayuz()
    assert a.mode == "auto"
    a.set_mode("dot")
    assert a.mode == "dot" and a._q.get_nowait() == ("mode", "dot")
    a.set_mode("saçma")
    assert a.mode == "auto" and a._q.get_nowait() == ("mode", "auto")
    assert Arayuz(mode="box").mode == "box" and Arayuz(mode=None).mode == "auto"


# --- ayar: normalize, geçiş, kayıt -----------------------------------------------------

def test_window_mode_default_normalize_and_example(tmp_path):
    assert load_settings(tmp_path / "yok.json").window_mode == "auto"
    for good in ("auto", "box", "dot"):
        assert normalize_window_mode(good) == good
    assert normalize_window_mode(" DOT ") == "dot"
    for bad in ("x", "", None, 3, ["dot"]):
        assert normalize_window_mode(bad) == "auto"
    f = tmp_path / "s.json"
    f.write_text(json.dumps({"window_mode": "kutu"}), encoding="utf-8")
    assert load_settings(f).window_mode == "auto"
    ex = json.loads((DEFAULT_SETTINGS_PATH.parent / "settings.example.json").read_text(encoding="utf-8"))
    assert ex["window_mode"] == "auto"


def test_window_mode_migrates_from_pencere_auto_dot(tmp_path):
    pen = tmp_path / "pencere.json"
    assert migrate_window_mode({}, pen) is None and migrate_window_mode({}, None) is None
    pen.write_text('{"x":1,"y":2,"auto_dot":true}', encoding="utf-8")
    assert migrate_window_mode({}, pen) == "auto"
    pen.write_text('{"auto_dot":false}', encoding="utf-8")
    assert migrate_window_mode({}, pen) == "box"
    assert migrate_window_mode({"window_mode": "dot"}, pen) is None  # ayar dosyası önceliklidir
    pen.write_text('{"auto_dot":"evet"}', encoding="utf-8")
    assert migrate_window_mode({}, pen) is None
    pen.write_text("{bozuk", encoding="utf-8")
    assert migrate_window_mode({}, pen) is None


def test_load_settings_uses_migration_read_only(tmp_path):
    f = tmp_path / "s.json"
    pen = tmp_path / "pencere.json"
    f.write_text(json.dumps({"asr_model": "small"}), encoding="utf-8")
    pen.write_text('{"auto_dot":false}', encoding="utf-8")
    before = (f.read_text(encoding="utf-8"), pen.read_text(encoding="utf-8"))
    assert load_settings(f).window_mode == "box"
    assert (f.read_text(encoding="utf-8"), pen.read_text(encoding="utf-8")) == before
    f.write_text(json.dumps({"window_mode": "dot"}), encoding="utf-8")
    assert load_settings(f).window_mode == "dot"


def test_save_window_mode_changes_only_that_field(tmp_path):
    f = tmp_path / "s.json"
    f.write_text(json.dumps({"translate_api_key": "gizli", "ozel": [1], "asr_model": "small"}),
                 encoding="utf-8")
    assert save_window_mode("dot", f) is True
    assert json.loads(f.read_text(encoding="utf-8")) == {
        "translate_api_key": "gizli", "ozel": [1], "asr_model": "small", "window_mode": "dot"}
    f.write_text("{bozuk", encoding="utf-8")
    assert save_window_mode("box", f) is False
    assert f.read_text(encoding="utf-8") == "{bozuk"


def test_save_settings_roundtrips_window_mode_and_old_fields(tmp_path):
    f = tmp_path / "s.json"
    s = load_settings(f)
    s.window_mode, s.asr_model = "dot", "small"
    save_settings(s, f)
    again = load_settings(f)
    assert again.window_mode == "dot" and again.asr_model == "small"
    assert again.hotkeys == s.hotkeys


def test_tray_menu_has_window_mode_submenu_with_radio_checks():
    import pytest
    pystray = pytest.importorskip("pystray")
    from dikte.tray import build_icon
    state = {"mode": "dot"}
    handle = build_icon(lambda: None, lambda: None, on_set_mode=lambda m: None,
                        mode_fn=lambda: state["mode"])
    items = [i for i in handle.icon.menu.items if i.text == "Pencere görünümü"]
    assert len(items) == 1
    subs = {i.text: i for i in items[0].submenu.items}
    assert list(subs) == ["Otomatik (boşta küçül)", "Hep kutu", "Hep nokta"]
    assert [i.checked for i in subs.values()] == [False, False, True]
    state["mode"] = "box"
    assert [i.checked for i in subs.values()] == [False, True, False]
    assert all(i.radio for i in subs.values())
    without = build_icon(lambda: None, lambda: None)
    assert not [i for i in without.icon.menu.items if i.text == "Pencere görünümü"]
    assert isinstance(pystray.Menu, type)


def test_settings_window_mode_choices_follow_ui_language():
    from dikte.ayarlar import window_mode_choices
    from dikte.i18n import set_language
    tr = window_mode_choices()
    assert list(tr) == ["auto", "box", "dot"] and tr["box"] == "Hep kutu"
    set_language("en")
    assert window_mode_choices()["dot"] == "Always dot"
