"""Mikrofon kaydı: ses callback'i yalnız kuyruğa atar, yazıcı thread WAV'a kademeli yazar."""
from datetime import datetime
from pathlib import Path
import logging
import queue
import threading
import time
import wave
from typing import Callable

import numpy as np

log = logging.getLogger(__name__)

SAMPLE_RATE = 16000


class Recorder:
    def __init__(self, output_dir: Path, min_record_ms: int, max_record_s: int = 600,
                 stream_factory=None, clock=time.monotonic, on_limit=None,
                 on_level: Callable[[float], None] | None = None):
        self.output_dir = Path(output_dir)
        self.min_record_ms = min_record_ms
        self.max_record_s = max_record_s
        self.stream_factory = stream_factory
        self.clock = clock
        self.on_limit = on_limit  # pipeline sonradan atayabilir
        self._stream = None
        self._queue: queue.Queue = queue.Queue()
        self._writer: threading.Thread | None = None
        self._path: Path | None = None
        self._result: Path | None = None
        self._started_at = 0.0
        self._limit_hit = False
        self.on_level = on_level  # blok tepe değeri (0..1); arayüz seviye çubuğu için
        self.peak = 0.0  # kayıt boyunca görülen en yüksek tepe değeri

    def start(self) -> None:
        self.output_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        self._path = self.output_dir / f"kayit_{stamp}.wav"
        self._result = None
        self._limit_hit = False
        self.peak = 0.0
        self._queue = queue.Queue()
        wav = wave.open(str(self._path), "wb")
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(SAMPLE_RATE)
        self._writer = threading.Thread(target=self._write_loop, args=(wav,), daemon=True)
        self._writer.start()
        factory = self.stream_factory
        if factory is None:
            import sounddevice
            factory = sounddevice.InputStream
        self._started_at = self.clock()
        self._stream = factory(samplerate=SAMPLE_RATE, channels=1, dtype="float32",
                               callback=self._on_audio)
        self._stream.start()

    def _on_audio(self, indata, frames, time_info, status) -> None:
        # Disk işlemi yok: yalnız kuyruğa at.
        self._queue.put(indata.copy())
        try:
            level = float(np.abs(indata).max()) if indata.size else 0.0
            level = min(level, 1.0)
            if level > self.peak:
                self.peak = level
            if self.on_level:
                self.on_level(level)
        except Exception:
            log.exception("Seviye hesaplanamadı")
        if (not self._limit_hit and self.max_record_s
                and self.clock() - self._started_at > self.max_record_s):
            self._limit_hit = True
            if self.on_limit:
                self.on_limit()

    def _write_loop(self, wav) -> None:
        try:
            while True:
                chunk = self._queue.get()
                if chunk is None:
                    break
                data = np.clip(chunk, -1.0, 1.0)
                wav.writeframes((data * 32767).astype(np.int16).tobytes())
        finally:
            wav.close()

    def stop(self) -> None:
        if self._stream is not None:
            self._stream.stop()
            self._stream.close()
            self._stream = None
        elapsed_ms = (self.clock() - self._started_at) * 1000
        self._queue.put(None)
        if self._writer is not None:
            self._writer.join()
            self._writer = None
        if elapsed_ms < self.min_record_ms:
            self._delete(self._path)
            self._result = None
        else:
            self._result = self._path

    def result(self) -> Path | None:
        return self._result

    def discard(self) -> None:
        self._delete(self._result)

    @staticmethod
    def _delete(path: Path | None) -> None:
        if path is not None:
            path.unlink(missing_ok=True)
