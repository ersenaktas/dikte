import pytest

from dikte import tema

AA = 4.5

PAIRS = [
    ("TEXT/BG", tema.TEXT, tema.BG),
    ("TEXT/BG_TOP", tema.TEXT, tema.BG_TOP),
    ("TEXT/BG_BOTTOM", tema.TEXT, tema.BG_BOTTOM),
    ("TEXT/CARD", tema.TEXT, tema.CARD),
    ("TEXT_SOFT/BG", tema.TEXT_SOFT, tema.BG),
    ("TEXT_SOFT/BG_BOTTOM", tema.TEXT_SOFT, tema.BG_BOTTOM),
    ("TEXT_SOFT/CARD", tema.TEXT_SOFT, tema.CARD),
    ("ON_ACCENT/ACCENT", tema.ON_ACCENT, tema.ACCENT),
    ("ON_ACCENT/ACCENT_HOVER", tema.ON_ACCENT, tema.ACCENT_HOVER),
    ("ON_ACCENT/ACCENT_PRESSED", tema.ON_ACCENT, tema.ACCENT_PRESSED),
    ("ACCENT/BG", tema.ACCENT, tema.BG),
    ("TEXT/CHIP", tema.TEXT, tema.CHIP),
    ("TEXT/CHIP_HOVER", tema.TEXT, tema.CHIP_HOVER),
    ("FIELD_FG/FIELD_BG", tema.FIELD_FG, tema.FIELD_BG),
    ("DANGER_TEXT/BG", tema.DANGER_TEXT, tema.BG),
    ("DANGER_TEXT/CARD", tema.DANGER_TEXT, tema.CARD),
    ("OK/BG", tema.OK, tema.BG),
    ("TEXT/DANGER", tema.TEXT, tema.DANGER),
    ("DISABLED_FG/CARD", tema.DISABLED_FG, tema.CARD),
]


@pytest.mark.parametrize("name,fg,bg", PAIRS, ids=[p[0] for p in PAIRS])
def test_wcag_aa_contrast(name, fg, bg):
    assert tema.contrast_ratio(fg, bg) >= AA, f"{name}: {tema.contrast_ratio(fg, bg):.2f}"


def test_contrast_reference_values():
    assert tema.contrast_ratio("#000000", "#ffffff") == pytest.approx(21.0)
    assert tema.contrast_ratio("#ffffff", "#ffffff") == pytest.approx(1.0)


def test_hex_rgb_roundtrip_and_lerp():
    assert tema.hex_to_rgb("#ffc43d") == (255, 196, 61)
    assert tema.rgb_to_hex((255, 196, 61)) == "#ffc43d"
    assert tema.lerp_color("#000000", "#ffffff", 0.5) == "#7f7f7f"
    assert tema.lerp_color(tema.BG_TOP, tema.BG_BOTTOM, 0) == tema.BG_TOP


def test_asset_path_and_ico_header():
    ico = tema.asset_path("dikte.ico")
    assert ico.is_file()
    data = ico.read_bytes()
    assert data[:4] == b"\x00\x00\x01\x00"
    assert int.from_bytes(data[4:6], "little") >= 7
    assert tema.asset_path("dikte-256.png").is_file()


def test_set_window_icon_sets_default_and_is_silent_on_errors(monkeypatch, tmp_path):
    class Root:
        def __init__(self, exc=None):
            self.calls, self.exc = [], exc

        def iconbitmap(self, **kw):
            if self.exc:
                raise self.exc
            self.calls.append(kw)

    r = Root()
    tema.set_window_icon(r)
    assert r.calls == [{"default": str(tema.asset_path("dikte.ico"))}]
    tema.set_window_icon(Root(RuntimeError("tk yok")))  # sessiz
    monkeypatch.setattr(tema, "asset_path", lambda n: tmp_path / n)  # dosya yok
    r2 = Root()
    tema.set_window_icon(r2)
    assert r2.calls == []
