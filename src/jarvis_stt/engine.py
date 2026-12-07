"""Transcription: routes audio to a faster-whisper model per language."""

import sys
import time
from dataclasses import dataclass

import numpy as np

from jarvis_stt.gpu import cuda_device_count, gpu_free_mb, gpu_memory_mb, preload_cuda_libs

from jarvis_stt.config import DEFAULT_COMPUTE_CPU, DEFAULT_COMPUTE_CUDA

GPU_HEADROOM_MB = 1024  # free GPU memory to keep after loading a model (room to run it)
GPU_ESTIMATE_MB = 3800  # a model neither measured nor in the local cache (large-v3 float16)


def estimate_gpu_mb(name: str, compute_type: str) -> int:
    """GPU memory a model will take, from the size of its cached model.bin (measured here:
    ~1.25× in float16, ~0.65× in int8 variants); GPU_ESTIMATE_MB when it is not cached."""
    try:
        from faster_whisper.utils import _MODELS
        from huggingface_hub import try_to_load_from_cache

        import os

        path = try_to_load_from_cache(_MODELS.get(name, name), "model.bin")
        if isinstance(path, str) and os.path.exists(path):
            factor = 0.65 if compute_type.startswith("int8") else 1.25
            return int(os.path.getsize(path) / 2**20 * factor)
    except Exception:
        pass
    return GPU_ESTIMATE_MB


@dataclass
class Result:
    text: str
    language: str
    language_probability: float | None  # None when the language was forced
    model: str
    detect_s: float
    transcribe_s: float
    duration_s: float
    load_s: float = 0.0  # time spent loading models during this call (0 when already loaded)
    device: str = ""  # where the model that transcribed runs (cuda, or cpu after a fallback)


def is_out_of_memory(exc: BaseException) -> bool:
    return "out of memory" in str(exc).lower()


def is_cuda_error(exc: BaseException) -> bool:
    text = str(exc).lower()
    return "cuda" in text or "cublas" in text or "cudnn" in text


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

    GPU memory is shared with other programs (an LLM). Before loading a model on the GPU, the other
    models are freed if it would not leave ``GPU_HEADROOM_MB`` free (running a model needs room
    too), and the model goes to the CPU if it still would not. When loading or running still fails
    on the GPU, the other models are freed and it is tried again; if it still fails and
    ``cpu_fallback`` is on, that model is loaded on the CPU (int8) and the request runs there.
    ``gpu_headroom_mb`` (default ``GPU_HEADROOM_MB``) is the free GPU memory a model must leave.

    The other program may free the GPU later (an LLM that unloads itself), so a model on the CPU
    is moved back to the GPU at its next use once the GPU has room again: the headroom fits, and
    after a GPU error, more is free than when it failed (so a model that does not fit is not
    reloaded on every request).
    """

    def __init__(self, models: dict[str, str], device: str = "auto", compute_type: str | None = None,
                 vad: bool = True, beam_size: int = 5, verbose: bool = True, cpu_fallback: bool = True,
                 gpu_headroom_mb: int = GPU_HEADROOM_MB):
        if "*" not in models:
            raise ValueError('the language map needs a "*" entry')
        self.models = models
        self.device = resolve_device(device)
        self.compute_type = compute_type or (DEFAULT_COMPUTE_CPU if self.device == "cpu" else DEFAULT_COMPUTE_CUDA)
        self.vad = vad
        self.beam_size = beam_size
        self.verbose = verbose
        self.cpu_fallback = cpu_fallback and self.device != "cpu"
        self.gpu_headroom_mb = gpu_headroom_mb
        self.gpu_failed_free = {}  # model name -> free GPU MB when it failed on the GPU
        self.loaded = {}  # model name -> WhisperModel
        self.devices = {}  # model name -> device it was loaded on
        self.gpu_mb = {}  # model name -> GPU memory it took when loaded (measured)
        self.load_times = {}  # model name -> seconds
        self._load_s = 0.0  # load time accumulated during the current transcribe()
        if self.device != "cpu":
            preload_cuda_libs()

    def _say(self, msg: str) -> None:
        if self.verbose:
            print(msg, file=sys.stderr, flush=True)

    def _load(self, name: str, device: str, compute_type: str):
        """Loads one model (the only place that builds a WhisperModel; tests replace it)."""
        from faster_whisper import WhisperModel

        return WhisperModel(name, device=device, compute_type=compute_type)

    def free_others(self, keep: str) -> list[str]:
        """Frees every loaded model except ``keep``; returns the freed names."""
        import gc

        names = [n for n in self.loaded if n != keep]
        for n in names:
            del self.loaded[n]
            self.devices.pop(n, None)
        if names:
            gc.collect()
        return names

    def _gpu_short(self, name: str) -> tuple[int, int] | None:
        """(free, needed) MB when loading ``name`` would leave less than the headroom free."""
        free = gpu_free_mb()
        need = (self.gpu_mb.get(name) or estimate_gpu_mb(name, self.compute_type)) + self.gpu_headroom_mb
        return (free, need) if free is not None and free < need else None

    def _pick_device(self, name: str) -> str:
        """Where to load ``name``: frees the other models if it would not leave the headroom free
        on the GPU, and picks the CPU if it still would not (a model that loads but has no room
        to run fails on every request)."""
        if self.device == "cpu":
            return "cpu"
        short = self._gpu_short(name)
        if short and self.free_others(keep=name):
            self._say(f"GPU: {short[0]} MB free, {name} needs ~{short[1]} MB: freed the other models")
            short = self._gpu_short(name)
        if short and self.cpu_fallback:
            self._say(f"GPU: {short[0]} MB free, {name} needs ~{short[1]} MB: using the CPU")
            return "cpu"
        return self.device

    def _drop(self, name: str) -> None:
        """Forgets one model instance (after a GPU error it may be unusable)."""
        import gc

        if self.loaded.pop(name, None) is not None:
            self.devices.pop(name, None)
            gc.collect()

    def _gpu_back(self, name: str) -> bool:
        """True when ``name`` is on the CPU only as a fallback and the GPU has room for it now."""
        if self.device == "cpu" or self.devices.get(name) != "cpu":
            return False
        free = gpu_free_mb()
        if free is None or free <= self.gpu_failed_free.get(name, -1):
            return False
        need = (self.gpu_mb.get(name) or estimate_gpu_mb(name, self.compute_type)) + self.gpu_headroom_mb
        return free >= need

    def model(self, name: str, device: str | None = None):
        if name in self.loaded:
            if device is not None or not self._gpu_back(name):
                return self.loaded[name]
            self._say(f"GPU has room again: moving {name} from the CPU to the GPU")
            self._drop(name)
        device = device or self._pick_device(name)
        compute_type = self.compute_type if device == self.device else DEFAULT_COMPUTE_CPU
        before = gpu_memory_mb() if device != "cpu" else None
        t0 = time.monotonic()
        try:
            model = self._load(name, device, compute_type)
        except RuntimeError as exc:
            if device == "cpu" or not is_out_of_memory(exc):
                raise
            model = None
            freed = self.free_others(keep=name)
            if freed:
                self._say(f"GPU out of memory loading {name}: freed {', '.join(freed)}, retrying")
                try:
                    model = self._load(name, device, compute_type)
                except RuntimeError as exc2:
                    if not is_out_of_memory(exc2):
                        raise
            if model is None:
                if not self.cpu_fallback:
                    raise
                self.gpu_failed_free[name] = gpu_free_mb() or 0
                device, compute_type = "cpu", DEFAULT_COMPUTE_CPU
                self._say(f"GPU out of memory loading {name}: using the CPU ({compute_type}) instead")
                model = self._load(name, device, compute_type)
        self.loaded[name] = model
        self.devices[name] = device
        if device != "cpu":
            self.gpu_failed_free.pop(name, None)
        self.load_times[name] = time.monotonic() - t0
        self._load_s += self.load_times[name]
        after = gpu_memory_mb() if before is not None and device != "cpu" else None
        if after is not None and after > before:
            self.gpu_mb[name] = after - before
        self._say(f"Model {name} on {device}/{compute_type} loaded in {self.load_times[name]:.1f} s"
                  + (f" (GPU memory {before} → {after} MB)" if after else ""))
        return model

    def model_for(self, language: str) -> str:
        return self.models.get(language, self.models["*"])

    def models_for(self, language: str = "auto") -> list[str]:
        """Models a transcription in ``language`` may need: for auto, the detector and every
        configured model (the detected language can be any of them)."""
        if language != "auto":
            return [self.model_for(language)]
        return list(dict.fromkeys([self.models["*"], *self.models.values()]))

    def loaded_languages(self) -> list[str]:
        """Language codes (and "*") whose model is loaded."""
        return [lang for lang, name in self.models.items() if name in self.loaded]

    def unload(self) -> list[str]:
        """Frees every loaded model (GPU memory is released when the last reference goes)."""
        import gc

        names = list(self.loaded)
        self.loaded.clear()
        self.devices.clear()
        self.gpu_failed_free.clear()
        gc.collect()
        return names

    def _gpu_failure(self, name: str, exc: BaseException) -> bool:
        on_gpu = self.devices.get(name, self.device) != "cpu"
        return on_gpu and (is_out_of_memory(exc) or is_cuda_error(exc))

    def _retry_oom(self, name: str, step: str, fn):
        """Runs ``fn(model)``. On a GPU error while running (out of memory: the activations need
        room too; or the CUDA error that follows one, e.g. ``cudaErrorInvalidDevice``) the model
        instance is dropped; after out of memory with other models loaded, they are freed and the
        GPU is tried once more; then the model is loaded on the CPU and run there."""
        try:
            return fn(self.model(name))
        except RuntimeError as exc:
            if not self._gpu_failure(name, exc):
                raise
            error = exc
        self._drop(name)
        freed = self.free_others(keep=name)
        if is_out_of_memory(error) and freed:
            self._say(f"GPU out of memory {step} with {name}: freed {', '.join(freed)}, retrying")
            try:
                return fn(self.model(name))
            except RuntimeError as exc:
                if not self._gpu_failure(name, exc):
                    raise
                error = exc
            self._drop(name)
        if not self.cpu_fallback:
            raise error
        self.gpu_failed_free[name] = gpu_free_mb() or 0
        self._say(f"GPU failed {step} with {name} ({error}): using the CPU")
        return fn(self.model(name, device="cpu"))

    def detect(self, audio: np.ndarray) -> tuple[str, float]:
        """Detects the language with the "*" model."""
        language, probability, _ = self._retry_oom(
            self.models["*"], "detecting the language", lambda m: m.detect_language(audio, vad_filter=self.vad))
        return language, probability

    def transcribe(self, audio: np.ndarray, language: str = "auto", prompt: str | None = None) -> Result:
        """``prompt`` is Whisper's initial prompt: earlier text or names to expect ("Jarvis")."""
        self._load_s = 0.0
        probability, detect_s = None, 0.0
        if language == "auto":
            t0 = time.monotonic()
            language, probability = self.detect(audio)
            detect_s = time.monotonic() - t0 - self._load_s  # without loading the detector
        name = self.model_for(language)
        t0 = time.monotonic()

        def run(model):  # called with the model already loaded: time only the run
            nonlocal t0
            t0 = time.monotonic()
            return self._run(model, audio, language, prompt)

        text, duration = self._retry_oom(name, "transcribing", run)
        return Result(text, language, probability, name, detect_s, time.monotonic() - t0, duration,
                      self._load_s, self.devices.get(name, self.device))

    def _run(self, model, audio: np.ndarray, language: str, prompt: str | None = None) -> tuple[str, float]:
        segments, info = model.transcribe(audio, language=language, task="transcribe", vad_filter=self.vad,
                                          beam_size=self.beam_size, initial_prompt=prompt or None)
        return " ".join(s.text.strip() for s in segments), info.duration  # segments is lazy: this runs it
