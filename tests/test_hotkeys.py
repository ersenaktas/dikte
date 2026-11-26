from dikte.hotkeys import HotkeyListener


class FakeBackend:
    def __init__(self):
        self.hooks = {}      # key -> (press, release)
        self.unhooked = []
        self._n = 0

    def hook_key(self, key, on_press, on_release):
        self._n += 1
        handle = f"h{self._n}"
        self.hooks[key] = (on_press, on_release, handle)
        return handle

    def unhook(self, handle):
        self.unhooked.append(handle)
        for k, v in list(self.hooks.items()):
            if v[2] == handle:
                del self.hooks[k]

    def press(self, key):
        self.hooks[key][0]()

    def release(self, key):
        self.hooks[key][1]()


def _listener(hotkeys, b, events):
    return HotkeyListener(hotkeys,
                          on_start=lambda m: events.append(("start", m)),
                          on_end=lambda m: events.append(("end", m)),
                          backend=b)


def test_press_and_release_fire_callbacks():
    events, b = [], FakeBackend()
    h = _listener({"dictate": "f8", "tr_to_en": "f9"}, b, events)
    h.start()
    b.press("f8")
    b.release("f8")
    b.press("f9")
    assert events == [("start", "dictate"), ("end", "dictate"), ("start", "tr_to_en")]


def test_key_repeat_is_swallowed():
    events, b = [], FakeBackend()
    h = _listener({"dictate": "f8"}, b, events)
    h.start()
    for _ in range(5):      # basılı tutunca tekrarlayan press olayları
        b.press("f8")
    b.release("f8")
    assert events == [("start", "dictate"), ("end", "dictate")]


def test_release_without_press_is_ignored():
    events, b = [], FakeBackend()
    h = _listener({"dictate": "f8"}, b, events)
    h.start()
    b.release("f8")
    assert events == []


def test_update_hotkeys_replaces_only_own_hooks():
    events, b = [], FakeBackend()
    h = _listener({"dictate": "f8"}, b, events)
    h.start()
    h.update_hotkeys({"dictate": "f7"})
    assert "f7" in b.hooks and "f8" not in b.hooks
    assert len(b.unhooked) == 1  # yalnız eski handle kaldırıldı
    b.press("f7")
    assert events == [("start", "dictate")]


def test_update_while_pressed_ends_recording():
    events, b = [], FakeBackend()
    h = _listener({"dictate": "f8"}, b, events)
    h.start()
    b.press("f8")
    h.update_hotkeys({"dictate": "f7"})  # basılıyken değişirse takılı kayıt bitirilir
    assert events == [("start", "dictate"), ("end", "dictate")]


def test_stop_unhooks_everything():
    events, b = [], FakeBackend()
    h = _listener({"dictate": "f8", "tr_to_en": "f9"}, b, events)
    h.start()
    h.stop()
    assert not b.hooks and len(b.unhooked) == 2
