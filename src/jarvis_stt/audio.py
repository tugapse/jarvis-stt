"""Microphone recording and audio files (sounddevice/PortAudio: Linux, Windows, macOS)."""

import os
import queue
import sys
from collections.abc import Callable

import numpy as np

from jarvis_stt.config import SAMPLE_RATE


class Recorder:
    """Records mono 16 kHz float32 from the default microphone in the background.

    ``start()`` opens the stream, ``stop()`` closes it and returns the audio. Recording stops on its
    own after ``max_seconds`` (``on_limit`` is called once). Usable as a context manager, which
    closes the stream even on Ctrl+C. The caller decides when to stop (Enter, an API call, …), so
    no thread ever blocks on stdin.
    """

    def __init__(self, max_seconds: float = 120, on_limit: Callable[[], None] | None = None,
                 on_chunk: Callable[[np.ndarray], None] | None = None):
        self.max_frames = int(max_seconds * SAMPLE_RATE)
        self.on_limit = on_limit
        self.on_chunk = on_chunk  # called on the audio thread with each new chunk: keep it cheap
        self.chunks: "queue.Queue[np.ndarray]" = queue.Queue()
        self.frames = 0
        self.limit_hit = False
        self.stream = None

    def _on_audio(self, indata, frames, time_info, status):
        if status:
            print(f"[audio] {status}", file=sys.stderr)
        if self.frames >= self.max_frames:
            if not self.limit_hit:
                self.limit_hit = True
                if self.on_limit:
                    self.on_limit()
            return
        chunk = indata[:, 0].copy()
        self.chunks.put(chunk)
        self.frames += frames
        if self.on_chunk:
            self.on_chunk(chunk)

    def start(self) -> "Recorder":
        import sounddevice as sd

        self.stream = sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="float32", callback=self._on_audio)
        self.stream.start()
        return self

    def stop(self) -> np.ndarray:
        if self.stream is not None:
            self.stream.stop()
            self.stream.close()
            self.stream = None
        parts = []
        while not self.chunks.empty():
            parts.append(self.chunks.get())
        return np.concatenate(parts)[: self.max_frames] if parts else np.zeros(0, dtype=np.float32)

    def __enter__(self) -> "Recorder":
        return self.start()

    def __exit__(self, *exc) -> None:
        self.stop()


class SilenceWatcher:
    """Watches live audio with the Silero VAD (the one transcription uses, on the CPU) and calls
    ``on_silence`` once speech was heard and then ``silence_s`` passed without speech, or
    ``on_no_speech`` when nothing was said in the first ``no_speech_s``. Each is called at most once.

    ``feed()`` only queues the chunk (safe from the audio callback); the VAD runs in its own thread.
    Time is counted in samples, not wall clock. ``vad`` (windows of 512 samples -> speech
    probabilities) replaces the Silero model in tests.
    """

    WINDOW = 512  # samples per VAD step (32 ms at 16 kHz)

    def __init__(self, silence_s: float, on_silence: Callable[[], None], no_speech_s: float | None = None,
                 on_no_speech: Callable[[], None] | None = None, threshold: float = 0.5,
                 vad: Callable[[np.ndarray], np.ndarray] | None = None):
        import threading

        self.silence_s = silence_s
        self.on_silence = on_silence
        self.no_speech_s = no_speech_s
        self.on_no_speech = on_no_speech
        self.threshold = threshold
        self.vad = vad
        self.queue: "queue.Queue[np.ndarray | None]" = queue.Queue()
        self.position = 0  # samples processed
        self.last_speech: int | None = None  # sample position where speech was last heard
        self.fired = False
        self.thread = threading.Thread(target=self._run, daemon=True)

    def feed(self, chunk: np.ndarray) -> None:
        self.queue.put(chunk)

    def start(self) -> "SilenceWatcher":
        self.thread.start()
        return self

    def stop(self) -> None:
        self.queue.put(None)

    def _load_vad(self) -> Callable[[np.ndarray], np.ndarray]:
        from faster_whisper.vad import get_vad_model

        model = get_vad_model()
        return lambda windows: np.asarray(model(windows)).reshape(-1)

    def _run(self) -> None:
        try:
            vad = self.vad or self._load_vad()
        except Exception as exc:  # no onnxruntime…: recording goes on, stopped by hand
            print(f"[auto-stop] VAD unavailable: {exc}", file=sys.stderr)
            return
        pending = np.zeros(0, dtype=np.float32)
        while not self.fired:
            chunk = self.queue.get()
            if chunk is None:
                return
            pending = np.concatenate([pending, chunk])
            usable = len(pending) - len(pending) % self.WINDOW
            if usable:
                self.process(vad(pending[:usable]))
                pending = pending[usable:]

    def process(self, probabilities: np.ndarray) -> None:
        """Advances by one window per probability and fires the callbacks when due."""
        for p in probabilities:
            self.position += self.WINDOW
            if p >= self.threshold:
                self.last_speech = self.position
        if self.fired:
            return
        if self.last_speech is not None:
            if (self.position - self.last_speech) / SAMPLE_RATE >= self.silence_s:
                self.fired = True
                self.on_silence()
        elif self.no_speech_s is not None and self.position / SAMPLE_RATE >= self.no_speech_s:
            self.fired = True
            if self.on_no_speech:
                self.on_no_speech()


def record_until_enter(max_seconds: float, on_limit: Callable[[], None] | None = None) -> np.ndarray:
    """Records until Enter is pressed (read on the calling thread, so Ctrl+C raises
    KeyboardInterrupt there cleanly) and returns the audio. The stream is closed in every case."""
    rec = Recorder(max_seconds, on_limit).start()
    try:
        input()
    except EOFError:  # stdin closed: stop as if Enter was pressed
        pass
    finally:
        audio = rec.stop()
    return audio


def level_stats(audio: np.ndarray) -> tuple[float, float]:
    """Peak and RMS level in dBFS (-inf for silence)."""
    if audio.size == 0:
        return float("-inf"), float("-inf")
    peak = float(np.abs(audio).max())
    rms = float(np.sqrt(np.mean(audio.astype(np.float64) ** 2)))
    to_db = lambda x: 20 * np.log10(x) if x > 0 else float("-inf")
    return to_db(peak), to_db(rms)


def speech_seconds(audio: np.ndarray) -> float:
    """Seconds of speech found by the Silero VAD (the same filter transcription uses)."""
    from faster_whisper.vad import VadOptions, get_speech_timestamps

    return sum(t["end"] - t["start"] for t in get_speech_timestamps(audio, VadOptions())) / SAMPLE_RATE


def save_wav(path: str, audio: np.ndarray) -> None:
    """Writes mono 16 kHz float32 audio as a 16-bit WAV."""
    import wave

    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    pcm = (np.clip(audio, -1, 1) * 32767).astype("<i2")
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SAMPLE_RATE)
        w.writeframes(pcm.tobytes())


def _read_wav_16k_mono(source) -> np.ndarray | None:
    """Reads a 16-bit 16 kHz WAV (path or file object) with the standard library (mono, or stereo
    averaged); None for anything else."""
    import wave

    try:
        with wave.open(source, "rb") as w:
            if w.getsampwidth() != 2 or w.getframerate() != SAMPLE_RATE or w.getnchannels() > 2:
                return None
            channels = w.getnchannels()
            data = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2")
    except (wave.Error, EOFError):
        return None
    audio = data.astype(np.float32) / 32768.0
    return audio.reshape(-1, channels).mean(axis=1) if channels > 1 else audio


def load_audio(path: str) -> np.ndarray:
    """Loads an audio file as mono 16 kHz float32: 16 kHz 16-bit WAVs directly, anything else
    (other rates, mp3, flac…) through PyAV via faster-whisper."""
    audio = _read_wav_16k_mono(path) if path.lower().endswith(".wav") else None
    if audio is not None:
        return audio
    from faster_whisper import decode_audio

    return decode_audio(path, sampling_rate=SAMPLE_RATE)


class AudioDecodeError(ValueError):
    pass


def decode_audio_bytes(data: bytes) -> np.ndarray:
    """Decodes audio from memory (an HTTP body) to mono 16 kHz float32: 16 kHz 16-bit WAV with the
    standard library, anything else (other rates, mp3, ogg, flac, webm…) through PyAV."""
    import io

    if data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        audio = _read_wav_16k_mono(io.BytesIO(data))
        if audio is not None:
            return audio
    try:
        from faster_whisper import decode_audio

        return decode_audio(io.BytesIO(data), sampling_rate=SAMPLE_RATE)
    except Exception as exc:  # PyAV raises its own error types
        raise AudioDecodeError(f"cannot decode the audio: {exc}") from exc
