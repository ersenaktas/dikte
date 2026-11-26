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


def _run(env, lock=None):
    return secim.capture_and_restore_selection(
        env.get, env.set, env.send, env.sleep, env.clock, lock=lock or threading.Lock())


def test_selection_returned_and_clipboard_restored():
    env = FakeEnv()
    assert _run(env) == "merhaba"
    assert env.clip == "eski pano"


def test_no_selection_returns_none_and_restores_clipboard():
    env = FakeEnv(selection=None)
    assert _run(env) is None
    assert env.clip == "eski pano"


def test_nothing_is_pasted():
    env = FakeEnv()
    _run(env)
    assert [k for k in env.log if k[0] == "send"] == [("send", "ctrl+c")]


def test_clipboard_restored_when_capture_raises():
    env = FakeEnv()

    def boom(keys):
        raise RuntimeError("klavye yok")

    assert secim.capture_and_restore_selection(
        env.get, env.set, boom, env.sleep, env.clock, lock=threading.Lock()) is None
    assert env.clip == "eski pano"


def test_lock_released_after_run():
    env = FakeEnv()
    lock = threading.Lock()
    _run(env, lock=lock)
    assert lock.acquire(blocking=False)
