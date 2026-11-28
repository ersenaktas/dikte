import json

from dikte.arayuz import (HEIGHT, MESSAGE_MAX_LINES, MESSAGE_MAX_WIDTH, WIDTH, Arayuz,
                          ViewModel, grow_geometry, message_layout, should_give_back,
                          truncate_lines, wrap_text)


def measure(text):  # her karakter 7 px
    return 7 * len(text)


LINE = 18


def test_short_message_keeps_normal_size():
    lines, w, h = message_layout("Hazır", measure, LINE)
    assert lines == ["Hazır"] and (w, h) == (WIDTH, HEIGHT)


def test_long_message_wraps_and_grows_height_first():
    text = "Çeviri başarısız, ham metin panoda: API anahtarı boş"  # 52 karakter = 364 px
    lines, w, h = message_layout(text, measure, LINE)
    assert 2 <= len(lines) <= MESSAGE_MAX_LINES
    assert w == WIDTH and h == max(HEIGHT, len(lines) * LINE + 16)
    assert " ".join(lines) == text
    assert all(measure(line) <= WIDTH - 24 for line in lines)


def test_very_long_message_widens_then_truncates():
    text = " ".join(["kelime"] * 60)
    lines, w, h = message_layout(text, measure, LINE)
    assert len(lines) == MESSAGE_MAX_LINES and lines[-1].endswith("…")
    assert WIDTH < w <= MESSAGE_MAX_WIDTH
    assert all(measure(line) <= MESSAGE_MAX_WIDTH - 24 for line in lines)


def test_message_layout_scales():
    lines, w, h = message_layout("x" * 10, measure, LINE, scale=2.0)
    assert (w, h) == (2 * WIDTH, 2 * HEIGHT)


def test_long_word_is_split_by_characters():
    url = "https://api.groq.com/openai/v1/chat/completions?" + "a" * 40
    lines = wrap_text(url, measure, 100)
    assert "".join(lines) == url and all(measure(line) <= 100 for line in lines)


def test_truncate_lines():
    assert truncate_lines(["a", "b"], measure, 100, 3) == ["a", "b"]
    out = truncate_lines(["aaaa", "bbbb", "cccccccccccccc", "d"], measure, 70, 3)
    assert out[:2] == ["aaaa", "bbbb"] and out[2].endswith("…") and measure(out[2]) <= 70


def test_grow_geometry_keeps_center_and_clamps():
    x, y = grow_geometry(500, 400, 300, 48, 460, 80, 1920, 1080)
    assert (x + 230, y + 40) == (500 + 150, 400 + 24)
    assert grow_geometry(0, 0, 300, 48, 460, 80, 1920, 1080) == (0, 0)
    assert grow_geometry(1620, 1032, 300, 48, 460, 80, 1920, 1080) == (1920 - 460, 1080 - 80)


def test_message_view_is_marked():
    vm = ViewModel()
    vm.set_state("idle", 0.0)
    assert vm.view(0.0).message is False
    vm.show_message("uzun", 0.0)
    assert vm.view(0.1).message is True


def test_should_give_back_focus():
    me = 10
    assert should_give_back(prev=111, current=222, prev_pid=5, current_pid=me, my_pid=me)
    assert not should_give_back(0, 222, 0, me, me)  # önceki pencere yok
    assert not should_give_back(111, 111, 5, 5, me)  # odak hâlâ öncekinde
    assert not should_give_back(111, 333, 5, 7, me)  # odak başka bir uygulamaya geçti
    assert not should_give_back(111, 222, me, me, me)  # önceki de bizimdi
