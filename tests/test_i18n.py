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


def test_every_language_pack_is_consistent_with_reference():
    """Katkıyla gelen her lang/<kod>.json: _name var, anahtarlar tr'de var, yer tutucular aynı."""
    tr = _pack("tr")
    for path in sorted(i18n.LANG_DIR.glob("*.json")):
        pack = json.loads(path.read_text(encoding="utf-8-sig"))
        assert pack.get("_name"), path.name
        assert set(pack) <= set(tr), f"{path.name}: bilinmeyen anahtar {set(pack) - set(tr)}"
        for key, text in pack.items():
            assert set(PLACEHOLDER.findall(text)) == set(PLACEHOLDER.findall(tr[key])),                 f"{path.name}: {key}"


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


# --- Kodda gömülü kalan Türkçe arayüz metni taraması --------------------------------

import ast
from pathlib import Path

TURKISH = re.compile(r"[çğıöşüÇĞİÖŞÜ]")
LOG_NAMES = {"log", "logging"}
# config.LANGUAGES: referans Türkçe adlar (testli) ve çeviri istemi için; arayüz lang.<kod> kullanır
SKIP_ASSIGNMENTS = {"LANGUAGES"}
# Bilerek Türkçe kalan sabitler: (dosya, metnin başı)
ALLOWED = {
    ("__main__.py", "settings.json yolu"),  # argparse --help (konsol metni)
}
# Tümüyle muaf dosyalar. kurulum.py: kur.bat'in konsolunda çalışan kurulum adımları; arayüz
# dil paketini (dikte.i18n) bilerek kullanmaz ve kendi iki dilli MESSAGES sözlüğünü taşır
# (tr/en anahtar eşitliği test_kurulum'da denetlenir). Metinleri aksanlı Türkçedir.
ALLOWED_FILES = {"kurulum.py"}


class _Scanner(ast.NodeVisitor):
    def __init__(self):
        self.found: list[tuple[int, str]] = []

    def _skip_docstring(self, node):
        body = getattr(node, "body", [])
        if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant):
            body = body[1:]
        for child in body:
            self.visit(child)
        for field in ("decorator_list", "args", "returns"):
            value = getattr(node, field, None)
            for child in (value if isinstance(value, list) else [value]):
                if isinstance(child, ast.AST):
                    self.visit(child)

    visit_Module = visit_FunctionDef = visit_AsyncFunctionDef = visit_ClassDef = _skip_docstring

    def visit_Call(self, node):
        func = node.func
        if isinstance(func, ast.Name) and func.id == "t":
            return  # t("anahtar", ...) çağrısı: anahtar ve yer tutucular serbest
        if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name) \
                and func.value.id in LOG_NAMES:
            return  # günlük mesajları yerelleşmez
        self.generic_visit(node)

    def visit_Assign(self, node):
        if any(isinstance(tg, ast.Name) and tg.id in SKIP_ASSIGNMENTS for tg in node.targets):
            return
        self.generic_visit(node)

    def visit_Dict(self, node):
        for value in node.values:  # sözlük anahtarları hariç
            if value is not None:
                self.visit(value)

    def visit_Constant(self, node):
        if isinstance(node.value, str) and TURKISH.search(node.value):
            self.found.append((node.lineno, node.value))


def find_turkish_literals(source: str) -> list[tuple[int, str]]:
    scanner = _Scanner()
    scanner.visit(ast.parse(source))
    return scanner.found


def test_scanner_flags_literal_and_skips_allowed_places():
    src = '''"""Modül açıklaması: ğüş."""
import logging
log = logging.getLogger(__name__)
def f(x):
    """Fonksiyon açıklaması: çok."""
    log.info("günlük %s", x)
    d = {"anahtar_ş": 1}
    ok = t("app.ready")
    return f"Hata oluştu: {x}"
'''
    assert [text for _, text in find_turkish_literals(src)] == ["Hata oluştu: "]


def test_no_hardcoded_turkish_ui_strings():
    leftovers = []
    for path in sorted((Path(i18n.__file__).parent).glob("*.py")):
        if path.name in ALLOWED_FILES:
            continue
        for line, text in find_turkish_literals(path.read_text(encoding="utf-8")):
            if not any(path.name == f and text.startswith(p) for f, p in ALLOWED):
                leftovers.append(f"{path.name}:{line}: {text!r}")
    assert leftovers == [], "t() dışında Türkçe metin:\n" + "\n".join(leftovers)
