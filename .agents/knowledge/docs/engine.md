# Transcriber Engine (`jarvis_stt/engine.py`)

This file manages the loading, caching, and routing of language-specific Whisper models to either GPU or CPU based on memory constraints and configuration.

## Look here to
- How to force a specific model to load on the CPU instead of GPU.
- Where to modify the GPU memory headroom (`GPU_HEADROOM_MB`) before a model loads.
- How to implement a custom model loading mechanism, bypassing `WhisperModel` instantiation.
- How to change the fallback behavior when GPU memory is exhausted during transcription.
- Where to find the model name associated with a specific language code.

## Not here
- The definition of the `WhisperModel` class itself (it is imported from `faster_whisper`).
- The specific audio processing logic (handled in `audio.py`).
- The configuration defaults (defined in `config.py`).
- The low-level GPU memory querying functions (defined in `gpu.py`).

## How it works
### Initializing Transcriber
1. The `Transcriber` is initialized, resolving the target `device` using `resolve_device` (which checks `cuda_device_count` from `gpu.py` if `device` is "auto").
2. `compute_type` is set based on the chosen device and `config.py` defaults.
3. If the device is not "cpu", `preload_cuda_libs()` is called from `gpu.py`.

### Detecting Language
1. `detect(audio)` calls `_retry_oom` to run the detection function on the "*" model.
2. `_retry_oom` attempts the function, and if a GPU error occurs, it drops the model, frees others, and retries. If retries fail and `cpu_fallback` is on, it forces the model to CPU.
3. The language and probability are returned.

### Transcribing Audio
1. `transcribe(audio, language)` first checks if `language` is "auto"; if so, it calls `detect` to find the language and record detection time.
2. It determines the correct model name using `model_for(language)`.
3. It calls `_retry_oom` to execute the `run` function (which calls `_run`), handling GPU memory failures by dropping models and retrying or falling back to CPU.
4. `_run` calls `model.transcribe` on the loaded model, returning the text and duration.

## Changing it
### Adjusting GPU Memory Constraints
1. Modify the global constant `GPU_HEADROOM_MB` at the top of `engine.py`.
2. If you need a different default headroom, pass a custom value to the `Transcriber.__init__` constructor.

### Changing Model Loading Logic
1. Modify the `_load` method to change how `WhisperModel` is instantiated, or replace the call to `WhisperModel` entirely.
2. If replacing the loading mechanism, ensure the returned object conforms to the interface expected by `_run` (i.e., it must have a `transcribe` method).

### Modifying GPU Failure Handling
1. To change the retry logic for OOM errors during transcription, modify the `_retry_oom` method.
2. To change the CPU fallback behavior, modify the `cpu_fallback` logic within `_retry_oom` or the `Transcriber.__init__` setup.

## Contracts & pitfalls
- The `Transcriber` requires the `models` dictionary passed to `__init__` to contain a key `"*"` for language detection and general fallback.
- Model loading relies heavily on the state of GPU memory reported by `gpu.py` functions (`gpu_free_mb`, `gpu_memory_mb`).
- If `cpu_fallback` is false, any GPU memory failure during loading or running will raise an exception immediately.
- The `_retry_oom` mechanism assumes that if a GPU error occurs, dropping the model and freeing others might resolve the issue.
- The `Result` object's `load_s` is only accurate for the current call and accumulates load times across multiple calls if not reset.

## Configuration
No configuration.
