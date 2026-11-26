from dikte.arayuz import MESSAGE_TTL_S, STYLES, ViewModel, format_elapsed


def test_state_maps_to_color_and_text():
    vm = ViewModel()
    for state, (color, text) in STYLES.items():
        if state == "recording":
            continue
        vm.set_state(state, 0.0)
        v = vm.view(0.0)
        assert (v.color, v.text, v.show_level) == (color, text, False)


def test_unknown_state_falls_back_to_idle():
    vm = ViewModel()
    vm.set_state("garip", 0.0)
    assert vm.view(0.0).text == STYLES["idle"][1]


def test_recording_shows_elapsed_and_level():
    vm = ViewModel()
    vm.set_state("recording", 10.0)
    vm.set_level(0.6)
    v = vm.view(75.0)
    assert v.show_level and v.level == 0.6
    assert v.color == STYLES["recording"][0] and v.text.endswith("1:05")


def test_level_is_clamped_and_decays():
    vm = ViewModel()
    vm.set_level(5.0)
    assert vm.level == 1.0
    vm.decay()
    assert vm.level < 1.0
    vm.set_level(0.1)  # düşük seviye, sönen çubuğu aşağı çekmez
    assert vm.level > 0.5


def test_new_recording_resets_level():
    vm = ViewModel()
    vm.set_level(0.9)
    vm.set_state("recording", 0.0)
    assert vm.level == 0.0


def test_message_expires_back_to_state():
    vm = ViewModel()
    vm.set_state("idle", 0.0)
    vm.show_message("Ses algılanamadı", 100.0)
    assert vm.view(100.0 + MESSAGE_TTL_S - 0.1).text == "Ses algılanamadı"
    assert vm.view(100.0 + MESSAGE_TTL_S + 0.1).text == STYLES["idle"][1]


def test_recording_takes_priority_over_message():
    vm = ViewModel()
    vm.show_message("eski mesaj", 0.0)
    vm.set_state("recording", 1.0)
    assert vm.view(2.0).text.startswith("Kayıt")


def test_format_elapsed():
    assert format_elapsed(0) == "0:00" and format_elapsed(61.9) == "1:01"


def test_clamp_position_keeps_window_on_screen():
    from dikte.arayuz import WIDTH, HEIGHT, clamp_position
    assert clamp_position(-50, -20, 1920, 1080) == (0, 0)
    assert clamp_position(5000, 5000, 1920, 1080) == (1920 - WIDTH, 1080 - HEIGHT)
    assert clamp_position(100, 200, 1920, 1080) == (100, 200)


def test_position_roundtrip_and_missing_file(tmp_path):
    from dikte.arayuz import load_position, save_position
    p = tmp_path / "pencere.json"
    assert load_position(p) is None
    save_position(p, 120, 340)
    assert load_position(p) == (120, 340)
    assert load_position(None) is None


def test_clamp_scale_limits():
    from dikte.arayuz import SCALE_MAX, SCALE_MIN, clamp_scale
    assert clamp_scale(0.1) == SCALE_MIN
    assert clamp_scale(9) == SCALE_MAX
    assert clamp_scale(1.3) == 1.3


def test_clamp_position_uses_scaled_size():
    from dikte.arayuz import clamp_position
    assert clamp_position(1900, 1000, 1920, 1080, 600, 96) == (1320, 984)


def test_scale_saved_and_loaded(tmp_path):
    from dikte.arayuz import load_position, load_scale, save_position
    p = tmp_path / "pencere.json"
    assert load_scale(p) == 1.0
    save_position(p, 10, 20, 1.6)
    assert load_scale(p) == 1.6
    assert load_position(p) == (10, 20)


def test_styles_have_readable_text_colors():
    from dikte import tema
    from dikte.arayuz import _STYLE_FG, STYLES
    for state, (color, _text) in STYLES.items():
        assert tema.contrast_ratio(_STYLE_FG[state], color) >= 4.5, state


def test_rounded_points_stay_inside_box():
    from dikte.arayuz import rounded_points
    pts = rounded_points(300, 48, 14)
    assert all(0 <= x <= 299 for x in pts[0::2]) and all(0 <= y <= 47 for y in pts[1::2])
    assert len(pts) % 2 == 0


# --- nokta modu ---------------------------------------------------------------------

def test_dot_after_idle_threshold():
    from dikte.arayuz import DotController
    c = DotController(6.0)
    assert c.update("idle", False, 0.0) is False
    assert c.update("idle", False, 5.9) is False
    assert c.update("idle", False, 6.0) is True


def test_dot_expands_immediately_on_work_and_returns_after_threshold():
    from dikte.arayuz import DotController
    c = DotController(6.0)
    c.update("idle", False, 0.0)
    assert c.update("idle", False, 10.0) is True
    for st in ("recording", "processing"):
        assert c.update(st, False, 11.0) is False
    assert c.update("idle", False, 12.0) is False  # süre baştan sayılır
    assert c.update("idle", False, 17.9) is False
    assert c.update("idle", False, 18.0) is True


def test_message_expands_dot_and_restarts_timer():
    from dikte.arayuz import DotController, ViewModel
    vm, c = ViewModel(), DotController(6.0)
    vm.set_state("idle", 0.0)
    assert c.update(vm.state, vm.message_active(0.0), 0.0) is False
    assert c.update(vm.state, vm.message_active(7.0), 7.0) is True
    vm.show_message("merhaba", 8.0)
    assert c.update(vm.state, vm.message_active(8.0), 8.0) is False
    # mesaj bitince (8 + TTL) 6 sn daha beklenir
    end = 8.0 + MESSAGE_TTL_S + 0.1
    assert c.update(vm.state, vm.message_active(end), end) is False
    assert c.update(vm.state, vm.message_active(end + 6.0), end + 6.0) is True


def test_no_dot_while_loading():
    from dikte.arayuz import DotController
    c = DotController(6.0)
    for t0 in (0.0, 100.0, 1000.0):
        assert c.update("loading", False, t0) is False


def test_auto_dot_off_never_dots():
    from dikte.arayuz import DotController
    c = DotController(6.0, auto_dot=False)
    for t0 in (0.0, 6.0, 600.0):
        assert c.update("idle", False, t0) is False


def test_auto_dot_toggle_on_restarts_timer():
    from dikte.arayuz import DotController
    c = DotController(6.0, auto_dot=False)
    c.update("idle", False, 0.0)
    c.set_auto_dot(True, 100.0)
    assert c.update("idle", False, 100.0) is False
    assert c.update("idle", False, 106.0) is True
    c.set_auto_dot(False, 107.0)
    assert c.update("idle", False, 108.0) is False


def test_dot_geometry_keeps_center_and_clamps():
    from dikte.arayuz import dot_geometry, expand_geometry
    sw, sh, w, h, d = 1920, 1080, 300, 48, 28
    x, y = dot_geometry(500, 400, w, h, d, sw, sh)
    assert (x + d // 2, y + d // 2) == (500 + w // 2, 400 + h // 2)
    assert expand_geometry(x, y, w, h, d, sw, sh) == (500, 400)
    # köşede: nokta ekrana sığar, genişleme de ekrana sığar
    assert dot_geometry(0, 0, w, h, d, sw, sh) == (136, 10)
    assert dot_geometry(sw - w, sh - h, w, h, d, sw, sh) == (sw - w + 136, sh - h + 10)
    assert expand_geometry(0, 0, w, h, d, sw, sh) == (0, 0)
    ex, ey = expand_geometry(sw - d, sh - d, w, h, d, sw, sh)
    assert (ex, ey) == (sw - w, sh - h)


def test_auto_dot_default_and_roundtrip(tmp_path):
    import json
    from dikte.arayuz import load_auto_dot, load_position, load_scale, save_position
    p = tmp_path / "pencere.json"
    assert load_auto_dot(p) is True and load_auto_dot(None) is True
    p.write_text(json.dumps({"x": 5, "y": 6, "scale": 1.2}), encoding="utf-8")  # eski biçim
    assert load_auto_dot(p) is True
    assert load_position(p) == (5, 6) and load_scale(p) == 1.2
    save_position(p, 7, 8, 1.5, auto_dot=False)
    assert load_auto_dot(p) is False
    assert load_position(p) == (7, 8) and load_scale(p) == 1.5
    save_position(p, 7, 8)  # eski çağrı biçimi
    assert load_auto_dot(p) is True
    p.write_text('{"x":1,"y":2,"auto_dot":"hayır"}', encoding="utf-8")
    assert load_auto_dot(p) is True
