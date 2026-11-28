import json
import subprocess
import sys
import types

import pytest

from dikte import kurulum


def _result(code=0, stderr=""):
    return subprocess.CompletedProcess([], code, stdout="", stderr=stderr)


def test_gpu_detected_when_nvidia_smi_succeeds():
    assert kurulum.has_nvidia_gpu(lambda cmd: _result(0)) is True


def test_gpu_not_detected_on_failure_or_missing_command():
    assert kurulum.has_nvidia_gpu(lambda cmd: _result(9)) is False

    def missing(cmd):
        raise FileNotFoundError("nvidia-smi")

    assert kurulum.has_nvidia_gpu(missing) is False


def test_choose_asr_model():
    assert kurulum.choose_asr_model(True) == "medium"
    assert kurulum.choose_asr_model(False) == "small"


def test_write_initial_settings_creates_new_file(tmp_path):
    path = tmp_path / "settings.json"
    assert kurulum.write_initial_settings(path, "small") is True
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["asr_model"] == "small"
    assert data["hotkeys"]["dictate"] == "f8"


def test_write_initial_settings_keeps_existing_file(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text('{"asr_model": "large-v3"}', encoding="utf-8")
    assert kurulum.write_initial_settings(path, "small") is False
    assert path.read_text(encoding="utf-8") == '{"asr_model": "large-v3"}'


def test_download_whisper_success_and_failure():
    calls = []
    msgs = []
    assert kurulum.download_whisper("small", progress=msgs.append, downloader=calls.append, lang="tr")
    assert calls == ["small"]

    def boom(model):
        raise OSError("ağ yok")

    msgs.clear()
    assert kurulum.download_whisper("small", progress=msgs.append, downloader=boom, lang="tr") is False
    assert any("ağ yok" in m for m in msgs)


@pytest.fixture
def fake_mt(monkeypatch):
    mod = types.SimpleNamespace(available=False, downloaded=[], fail=False)

    def is_available():
        return mod.available

    def download_model(progress_cb=None):
        if mod.fail:
            raise RuntimeError("indirme hatası")
        mod.downloaded.append(progress_cb)

    mod.is_available = is_available
    mod.download_model = download_model
    import dikte
    monkeypatch.setitem(sys.modules, "dikte.offline_mt", mod)
    monkeypatch.setattr(dikte, "offline_mt", mod, raising=False)
    return mod


def test_offline_download_when_user_says_yes(fake_mt):
    asked = []
    assert kurulum.maybe_download_offline_model(lambda p: asked.append(p) or True,
                                                progress=lambda m: None, lang="tr")
    assert "650 MB" in asked[0] and "[E/H]" in asked[0]
    assert len(fake_mt.downloaded) == 1


def test_offline_not_downloaded_when_user_says_no(fake_mt):
    assert kurulum.maybe_download_offline_model(lambda p: False, progress=lambda m: None) is False
    assert fake_mt.downloaded == []


def test_offline_skips_question_when_already_available(fake_mt):
    fake_mt.available = True

    def never(_):
        raise AssertionError("sorulmamalı")

    assert kurulum.maybe_download_offline_model(never, progress=lambda m: None) is True


def test_offline_download_error_does_not_crash(fake_mt):
    fake_mt.fail = True
    msgs = []
    assert kurulum.maybe_download_offline_model(lambda p: True, progress=msgs.append, lang="tr") is False
    assert any("Ayarlar" in m for m in msgs)


def test_offline_module_missing_does_not_crash(monkeypatch):
    import dikte
    monkeypatch.setitem(sys.modules, "dikte.offline_mt", None)  # içe aktarma ImportError verir
    monkeypatch.delattr(dikte, "offline_mt", raising=False)
    msgs = []
    assert kurulum.maybe_download_offline_model(lambda p: True, progress=msgs.append, lang="tr") is False
    assert any("Ayarlar" in m for m in msgs)


def test_shortcut_command_contents(tmp_path):
    target = tmp_path / "it's" / "dikte_baslat.cmd"
    cmd = kurulum.build_shortcut_command(target, "Dikte")
    assert cmd[0] == "powershell"
    script = cmd[-1]
    assert "WScript.Shell" in script and "Dikte.lnk" in script
    assert "it''s" in script  # tek tırnak kaçışı
    assert "WorkingDirectory" in script and "GetFolderPath('Desktop')" in script
    assert f"$s.IconLocation='{kurulum.ICON_PATH},0'" in script
    assert kurulum.ICON_PATH.name == "dikte.ico" and kurulum.ICON_PATH.is_file()


def test_create_desktop_shortcut_uses_runner_and_reports_failure(tmp_path):
    seen = []
    ok = kurulum.create_desktop_shortcut(tmp_path / "a.cmd", run=lambda c: seen.append(c) or _result(0),
                                         progress=lambda m: None)
    assert ok and seen[0][0] == "powershell"
    assert kurulum.create_desktop_shortcut(tmp_path / "a.cmd", run=lambda c: _result(1, "hata"),
                                           progress=lambda m: None) is False


def test_main_runs_steps_with_flags(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(kurulum, "PROJECT_DIR", tmp_path)
    (tmp_path / "dikte").mkdir()
    monkeypatch.setattr(kurulum, "has_nvidia_gpu", lambda: False)
    monkeypatch.setattr(kurulum, "download_whisper", lambda m, **k: calls.append(("whisper", m)))
    monkeypatch.setattr(kurulum, "maybe_download_offline_model",
                        lambda ask, **k: calls.append(("offline", ask("?"))))
    monkeypatch.setattr(kurulum, "create_desktop_shortcut", lambda t, **k: calls.append(("lnk", t.name)))
    assert kurulum.main(["--yes-offline"]) == 0
    assert calls == [("whisper", "small"), ("offline", True), ("lnk", "dikte_baslat.cmd")]
    assert json.loads((tmp_path / "dikte" / "settings.json").read_text(encoding="utf-8"))["asr_model"] == "small"

    calls.clear()
    assert kurulum.main(["--no-offline", "--skip-model-download"]) == 0
    assert calls == [("lnk", "dikte_baslat.cmd")]


def test_messages_have_same_keys():
    assert kurulum.MESSAGES["tr"].keys() == kurulum.MESSAGES["en"].keys()
