import threading

from dikte import oku
from dikte.config import load_settings, normalize_read_speed
from dikte.oku import Reader, pick_edge_voice, pick_sapi_voice

ZIRA = [("Microsoft Zira Desktop", "en-US")]


class Player:
    def __init__(self, fail=False, block=None):
        self.played, self.stops, self.fail, self.block = [], 0, fail, block

    def play(self, path):
        if self.fail:
            raise OSError("mci")
        self.played.append(path)
        if self.block:
            self.block.wait(2)

    def stop(self):
        self.stops += 1
        if self.block:
            self.block.set()


class Proc:
    def __init__(self):
        self.killed, self._done = False, threading.Event()

    def wait(self):
        self._done.wait(2)

    def kill(self):
        self.killed = True
        self._done.set()


def make(synth=None, player=None, voices=ZIRA, detect=lambda text: "tr", speed="normal"):
    log = {"synth": [], "sapi": []}

    def default_synth(text, voice, rate):
        log["synth"].append((text, voice, rate))
        return "yok-dosya.mp3"

    def sapi_speak(text, voice, rate):
        log["sapi"].append((text, voice, rate))
        proc = Proc()
        proc._done.set()
        return proc

    reader = Reader(synth or default_synth, player or Player(), lambda: voices, sapi_speak,
                    detect, lambda: speed)
    return reader, log


def _boom(*a):
    raise OSError("ağ yok")


def test_pick_edge_voice():
    assert pick_edge_voice("tr") == "tr-TR-EmelNeural"
    assert pick_edge_voice("en").startswith("en-")
    assert pick_edge_voice("xx") is None and pick_edge_voice(None) is None


def test_pick_sapi_voice_matches_language_only():
    assert pick_sapi_voice(ZIRA, "en") == "Microsoft Zira Desktop"
    assert pick_sapi_voice(ZIRA, "tr") is None
    assert pick_sapi_voice(ZIRA + [("Tolga", "tr-TR")], "tr") == "Tolga"
    assert pick_sapi_voice(ZIRA, None) is None


def test_edge_used_first_with_detected_voice_and_rate():
    player = Player()
    reader, log = make(player=player, speed="fast")
    assert reader.read_text("merhaba dünya") is None
    assert log["synth"] == [("merhaba dünya", "tr-TR-EmelNeural", "+30%")]
    assert player.played == ["yok-dosya.mp3"] and log["sapi"] == []


def test_explicit_lang_skips_detection():
    reader, log = make(detect=lambda text: 1 / 0)
    reader.read_text("hello", "en")
    assert log["synth"][0][1].startswith("en-")


def test_edge_failure_falls_back_to_sapi_with_matching_voice():
    reader, log = make(synth=_boom, detect=lambda text: "en", speed="slow")
    assert reader.read_text("hello there") is None
    assert log["sapi"] == [("hello there", "Microsoft Zira Desktop", -3)]


def test_player_failure_also_falls_back_to_sapi():
    reader, log = make(player=Player(fail=True), detect=lambda text: "en")
    assert reader.read_text("hello") is None
    assert len(log["sapi"]) == 1


def test_turkish_without_sapi_voice_gives_clear_error_and_no_sapi():
    reader, log = make(synth=_boom)
    error = reader.read_text("merhaba dünya")
    assert "Türkçe" in error and "ağ yok" in error and log["sapi"] == []
    assert not reader.busy()


def test_empty_text_and_undetected_language():
    reader, _ = make()
    assert reader.read_text("  ") == "Okunacak seçili metin yok"
    reader, log = make(detect=lambda text: None)
    assert reader.read_text("??") == "Metnin dili algılanamadı" and log["synth"] == []


def test_temp_file_removed(tmp_path):
    f = tmp_path / "a.mp3"
    f.write_bytes(b"x")
    reader, _ = make(synth=lambda *a: str(f))
    reader.read_text("merhaba")
    assert not f.exists()


def test_stop_while_playing_and_toggle():
    player = Player(block=threading.Event())
    reader, _ = make(player=player)
    th = threading.Thread(target=reader.read_text, args=("merhaba",))
    th.start()
    while not player.played:
        pass
    assert reader.busy()
    assert reader.read_text("başka") is None  # okurken tekrar çağrı = durdur
    th.join(2)
    assert not th.is_alive() and player.stops == 1 and not reader.busy()


def test_stop_kills_sapi_process():
    reader, _ = make(synth=_boom, detect=lambda text: "en")
    proc = Proc()
    reader._sapi_speak = lambda *a: proc
    th = threading.Thread(target=reader.read_text, args=("hello",))
    th.start()
    while reader._proc is None:
        pass
    reader.stop()
    th.join(2)
    assert proc.killed and not th.is_alive()


def test_stop_during_synth_does_not_play():
    player = Player()
    holder = {}

    def synth(*a):
        holder["reader"].stop()
        return "yok.mp3"

    reader, _ = make(synth=synth, player=player)
    holder["reader"] = reader
    assert reader.read_text("merhaba") is None
    assert player.played == []


def test_read_speed_normalization_and_config(tmp_path):
    assert normalize_read_speed("FAST") == "fast" and normalize_read_speed("x") == "normal"
    f = tmp_path / "s.json"
    f.write_text('{"read_speed": "slow"}', encoding="utf-8")
    assert load_settings(f).read_speed == "slow"
    f.write_text('{"read_speed": 5}', encoding="utf-8")
    assert load_settings(f).read_speed == "normal"


def test_every_speed_has_rates_and_every_language_a_voice():
    from dikte.config import LANGUAGES, READ_SPEEDS
    assert set(oku.EDGE_RATE) == set(oku.SAPI_RATE) == set(READ_SPEEDS)
    assert set(oku.EDGE_VOICES) == set(LANGUAGES)
