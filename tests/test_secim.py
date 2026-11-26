import threading

from dikte import secim


class FakeEnv:
    """Sahte pano + klavye. selection: ctrl+c'nin panoya koyacağı metin (None = seçim yok)."""

    def __init__(self, clip="eski pano", selection="merhaba", copy_delay_polls=0):
        self.clip = clip
        self.selection = selection
        self.log = []
        self.t = 0.0
        self.polls_left = copy_delay_polls
        self.copy_pending = False

    def get(self):
        if self.copy_pending:
            if self.polls_left > 0:
                self.polls_left -= 1
            else:
                self.clip = self.selection
                self.copy_pending = False
        return self.clip

    def set(self, text):
        self.log.append(("set", text))
        self.clip = text

    def send(self, keys):
        self.log.append(("send", keys))
        if keys == "ctrl+c" and self.selection is not None:
            self.copy_pending = True

    def sleep(self, s):
        self.t += s

    def clock(self):
        return self.t


def _capture(env):
    return secim.capture_selection(env.get, env.set, env.send, env.sleep, env.clock)


def test_capture_returns_selection():
    env = FakeEnv(selection="seçili metin")
    assert _capture(env) == "seçili metin"
    assert ("send", "ctrl+c") in env.log


def test_capture_waits_for_slow_copy():
    env = FakeEnv(selection="yavaş", copy_delay_polls=5)
    assert _capture(env) == "yavaş"


def test_capture_no_selection_times_out_within_half_second():
    env = FakeEnv(selection=None)
    assert _capture(env) is None
    assert 0.5 <= env.t < 0.6


def test_capture_blank_selection_counts_as_none():
    env = FakeEnv(selection="   ")
    assert _capture(env) is None


def _run(env, translate=lambda t: t.upper(), paste_result="pasted", lock=None):
    calls = {"paste": [], "notify": []}

    def paste_fn(text, target):
        calls["paste"].append((text, target))
        env.set(text)  # gerçek paste_text önce panoya yazar
        return paste_result

    status = secim.translate_selection(
        translate, paste_fn, lambda: 42, calls["notify"].append,
        env.get, env.set, env.send, env.sleep, env.clock,
        lock=lock or threading.Lock())
    return status, calls


def test_pasted_restores_original_clipboard():
    env = FakeEnv()
    status, calls = _run(env)
    assert status == "pasted"
    assert calls["paste"] == [("MERHABA", 42)]
    assert env.clip == "eski pano"
    assert calls["notify"] == []


def test_no_selection_restores_clipboard_and_pastes_nothing():
    env = FakeEnv(selection=None)
    status, calls = _run(env)
    assert status == "no_selection"
    assert calls["paste"] == []
    assert env.clip == "eski pano"


def test_translate_failure_keeps_selection_on_clipboard():
    env = FakeEnv()

    def boom(t):
        raise RuntimeError("ağ yok")

    status, calls = _run(env, translate=boom)
    assert status == "translate_failed"
    assert env.clip == "merhaba"  # ham seçim panoda, eski pano geri yüklenmedi
    assert calls["paste"] == [] and len(calls["notify"]) == 1


def test_focus_changed_keeps_translation_on_clipboard():
    env = FakeEnv()
    status, calls = _run(env, paste_result="focus_changed")
    assert status == "focus_changed"
    assert env.clip == "MERHABA"
    assert len(calls["notify"]) == 1


def test_paste_failed_keeps_translation_on_clipboard():
    env = FakeEnv()
    status, calls = _run(env, paste_result="failed")
    assert status == "paste_failed"
    assert env.clip == "MERHABA"


def test_busy_is_ignored():
    env = FakeEnv()
    lock = threading.Lock()
    lock.acquire()
    status, calls = _run(env, lock=lock)
    assert status == "busy"
    assert env.log == []  # panoya da dokunulmadı


def test_lock_released_after_run():
    env = FakeEnv()
    lock = threading.Lock()
    _run(env, lock=lock)
    assert lock.acquire(blocking=False)
