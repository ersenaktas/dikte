import numpy as np

from dikte.recorder import Recorder


class FakeStream:
    def __init__(self, **kwargs):
        self.callback = kwargs["callback"]

    def start(self):
        pass

    def stop(self):
        pass

    def close(self):
        pass


class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


def _make(tmp_path, clock, **kw):
    streams = []

    def factory(**kwargs):
        s = FakeStream(**kwargs)
        streams.append(s)
        return s

    r = Recorder(tmp_path, stream_factory=factory, clock=clock, **kw)
    return r, streams


def test_short_press_returns_none_and_cleans_up(tmp_path):
    clock = Clock()
    r, streams = _make(tmp_path, clock, min_record_ms=400)
    r.start()
    streams[0].callback(np.zeros((160, 1), dtype="float32"), 160, None, None)
    clock.t = 0.1
    r.stop()
    assert r.result() is None
    assert not list(tmp_path.glob("*.wav"))


def test_long_press_writes_wav(tmp_path):
    clock = Clock()
    r, streams = _make(tmp_path, clock, min_record_ms=100)
    r.start()
    streams[0].callback(np.zeros((1600, 1), dtype="float32"), 1600, None, None)
    clock.t = 1.0
    r.stop()
    out = r.result()
    assert out is not None and out.exists() and out.suffix == ".wav"
    assert out.stat().st_size > 44  # başlıktan büyük: ses verisi yazıldı


def test_max_record_limit_triggers_callback(tmp_path):
    clock = Clock()
    hits = []
    r, streams = _make(tmp_path, clock, min_record_ms=100, max_record_s=5,
                       on_limit=lambda: hits.append(1))
    r.start()
    clock.t = 6.0
    streams[0].callback(np.zeros((160, 1), dtype="float32"), 160, None, None)
    assert hits == [1]


def test_discard_removes_file(tmp_path):
    clock = Clock()
    r, streams = _make(tmp_path, clock, min_record_ms=100)
    r.start()
    streams[0].callback(np.zeros((1600, 1), dtype="float32"), 1600, None, None)
    clock.t = 1.0
    r.stop()
    out = r.result()
    r.discard()
    assert not out.exists()
