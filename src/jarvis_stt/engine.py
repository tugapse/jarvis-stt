"""Transcription: routes audio to a faster-whisper model per language."""

import sys
import time
from dataclasses import dataclass

import numpy as np

from jarvis_stt.gpu import cuda_device_count, gpu_memory_mb, preload_cuda_libs


@dataclass
class Result:
    text: str
    language: str
    language_probability: float | None  # None when the language was forced
    model: str
    detect_s: float
    transcribe_s: float
    duration_s: float


def resolve_device(device: str) -> str:
    """``auto`` -> ``cuda`` if ctranslate2 sees a GPU, else ``cpu``."""
    if device == "auto":
        return "cuda" if cuda_device_count() > 0 else "cpu"
    return device


class Transcriber:
    """Routes audio to a model per language; models are loaded on first use and kept.

    ``models`` maps language codes to models (Hugging Face repo or faster-whisper size); the "*"
    entry is used for the other languages and for language detection. A model shared by several
    languages is loaded once.
    """

    def __init__(self, models: dict[str, str], device: str = "auto", compute_type: str | None = None,
                 vad: bool = True, beam_size: int = 5, verbose: bool = True):
        if "*" not in models:
            raise ValueError('the language map needs a "*" entry')
        self.models = models
        self.device = resolve_device(device)
        self.compute_type = compute_type or ("int8" if self.device == "cpu" else "float16")
        self.vad = vad
        self.beam_size = beam_size
        self.verbose = verbose
        self.loaded = {}  # model name -> WhisperModel
        self.load_times = {}  # model name -> seconds
        if self.device != "cpu":
            preload_cuda_libs()

    def model(self, name: str):
        if name not in self.loaded:
            from faster_whisper import WhisperModel

            before = gpu_memory_mb() if self.device != "cpu" else None
            t0 = time.monotonic()
            self.loaded[name] = WhisperModel(name, device=self.device, compute_type=self.compute_type)
            self.load_times[name] = time.monotonic() - t0
            if self.verbose:
                after = gpu_memory_mb() if before is not None else None
                print(f"Model {name} on {self.device}/{self.compute_type} loaded in {self.load_times[name]:.1f} s"
                      + (f" (GPU memory {before} → {after} MB)" if after else ""), file=sys.stderr)
        return self.loaded[name]

    def model_for(self, language: str) -> str:
        return self.models.get(language, self.models["*"])

    def detect(self, audio: np.ndarray) -> tuple[str, float]:
        """Detects the language with the "*" model."""
        language, probability, _ = self.model(self.models["*"]).detect_language(audio, vad_filter=self.vad)
        return language, probability

    def transcribe(self, audio: np.ndarray, language: str = "auto") -> Result:
        probability, detect_s = None, 0.0
        if language == "auto":
            t0 = time.monotonic()
            language, probability = self.detect(audio)
            detect_s = time.monotonic() - t0
        name = self.model_for(language)
        model = self.model(name)
        t0 = time.monotonic()
        segments, info = model.transcribe(audio, language=language, task="transcribe",
                                          vad_filter=self.vad, beam_size=self.beam_size)
        text = " ".join(s.text.strip() for s in segments)  # segments is lazy: this runs the model
        return Result(text, language, probability, name, detect_s, time.monotonic() - t0, info.duration)
