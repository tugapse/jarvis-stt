# Audio Handling (`jarvis_stt/audio.py`)

This file provides classes and functions for recording audio from the microphone, processing audio chunks, and loading/saving audio files in the required 16 kHz, mono, float32 format.

## Look here to
- How do I start recording audio from the microphone in the background?
- Where is the logic for detecting silence or speech using VAD?
- How can I load an audio file from a path, handling WAV vs. other formats?
- What is the process for saving recorded audio into a 16-bit WAV file?
- How do I decode audio data provided as raw bytes (e.g., from an HTTP response)?

## Not here
- Configuration settings for the overall system: defined in [config.py](/config.md).
- Command-line interface execution logic: handled in [cli.py](/cli.md).
- Core initialization logic: found in [__init__.py](/__init__.md).

## How it works
### Recording audio stream
1. An instance of `Recorder` is initialized with `max_seconds` and optional callbacks.
2. `Recorder.start()` initializes and starts an `sd.InputStream` using `SAMPLE_RATE` (16 kHz) and `float32` dtype, passing `_on_audio` as the callback.
3. The `_on_audio` callback executes on the audio thread, checks if `self.frames` exceeds `self.max_frames`, and if not, puts the mono chunk into `self.chunks` and calls `self.on_chunk` if provided.
4. `Recorder.stop()` stops and closes the stream, then drains all collected chunks from `self.chunks` into a single `np.ndarray`.

### Monitoring audio for speech/silence
1. An instance of `SilenceWatcher` is initialized with timing parameters (`silence_s`, `no_speech_s`) and callbacks.
2. `SilenceWatcher.start()` begins a background thread running `_run`.
3. `feed(chunk)` queues the incoming audio chunk from the recording thread.
4. The `_run` loop retrieves chunks, concatenates them into `pending`, and processes them in `WINDOW` sized blocks using the VAD function (either provided or loaded via `_load_vad`).
5. `process(probabilities)` iterates over the VAD probabilities, updating `self.position` and `self.last_speech` if speech is detected above `self.threshold`.
6. If `self.fired` is false, it checks if the time since `self.last_speech` exceeds `self.silence_s` (calling `on_silence`) or if the total time exceeds `self.no_speech_s` (calling `on_no_speech`).

### Loading audio from path
1. `load_audio(path)` first checks if the path ends with ".wav".
2. If it's a WAV, it calls `_read_wav_16k_mono(path)`, which uses the standard `wave` library to read 16-bit, 16 kHz, mono data, returning `None` if format constraints are violated.
3. If the WAV read fails or is not applicable, it uses `faster_whisper.decode_audio(path, sampling_rate=SAMPLE_RATE)` to handle other formats (MP3, FLAC, etc.).

### Decoding audio from bytes
1. `decode_audio_bytes(data)` first checks if the input `data` starts with the WAV header (`b"RIFF"` and `b"WAVE"`).
2. If it appears to be a WAV, it uses `_read_wav_16k_mono` with an in-memory buffer (`io.BytesIO(data)`).
3. If not a recognized WAV, it attempts to decode using `faster_whisper.decode_audio(io.BytesIO(data), sampling_rate=SAMPLE_RATE)`.
4. If decoding fails, it raises `AudioDecodeError`.

## Changing it
### Modifying the audio recording duration
1. Change the `max_seconds` argument when instantiating `Recorder`.
2. If the limit callback needs to change, update the `on_limit` callable passed to `Recorder`.

### Changing VAD processing window size
1. Modify the `WINDOW` constant in `SilenceWatcher` to change the sample size per VAD step.
2. If the VAD model loading fails, the `_run` method currently prints an error and stops; adjust the exception handling in `_run` if a different fallback behavior is required.

### Changing audio file saving format
1. Modify `save_wav` to change the target bit depth or sample rate if the output format needs to differ from 16-bit WAV.
2. Ensure the input `audio` array is correctly scaled and clipped before writing to the `wave` object.

## Contracts & pitfalls
- `Recorder` assumes the microphone provides data at `SAMPLE_RATE` (16 kHz) and 1 channel.
- `SilenceWatcher` relies on `SAMPLE_RATE` (16 kHz) for time calculations; changes to this rate require updating `SAMPLE_RATE` in [config.py](/config.md).
- `_read_wav_16k_mono` strictly enforces 16-bit width (`<i2`) and 16 kHz framerate; non-conforming WAVs return `None`.
- `SilenceWatcher` callbacks (`on_silence`, `on_no_speech`) are called at most once per session, controlled by the `self.fired` flag.
- `Recorder.stop()` returns audio truncated to `self.max_frames` if the limit was hit, even if the stream was stopped manually earlier.

## Configuration
No configuration.
