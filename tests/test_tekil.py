import importlib.util
import uuid

from dikte import tekil


def _name():
    return f"Local\\Dikte-Test-{uuid.uuid4().hex}"


def _real():
    # conftest acquire/message_box'ı yamalar; gerçek işlevlere modülü yeniden yükleyerek ulaş
    spec = importlib.util.spec_from_file_location("dikte.tekil_gercek", tekil.__file__)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_second_acquire_fails_and_release_allows_again():
    real, name = _real(), _name()
    assert real.acquire(name) is True
    try:
        assert real.acquire(name) is False  # aynı süreçte ikinci tanıtıcı: ALREADY_EXISTS
        assert real.acquire(name) is False
    finally:
        real.release(name)
    assert real.acquire(name) is True
    real.release(name)


def test_different_names_do_not_conflict():
    real = _real()
    a, b = _name(), _name()
    assert real.acquire(a) and real.acquire(b)
    real.release(a)
    real.release(b)


def test_ctypes_failure_does_not_block(monkeypatch):
    import ctypes
    real = _real()

    def boom(*a, **kw):
        raise OSError("kernel32 yok")

    monkeypatch.setattr(ctypes, "WinDLL", boom, raising=False)
    assert real.acquire(_name()) is True


def test_main_exits_zero_with_message_when_already_running(monkeypatch, tmp_path):
    from dikte import __main__ as entry
    shown, ran = [], []
    monkeypatch.setattr(tekil, "acquire", lambda name=tekil.MUTEX_NAME: False)
    monkeypatch.setattr(tekil, "message_box", lambda text, title="Dikte": shown.append(text))
    monkeypatch.setattr(entry, "_run", lambda p: ran.append(p) or 0)
    assert entry.main(["--settings", str(tmp_path / "s.json")]) == 0
    assert shown == ["Dikte zaten çalışıyor (tepsiye bakın)"] and ran == []
