# jarvis_stt/cli.py (`cli.py`)

This file serves as the command-line interface entry point for the jarvis-stt application, parsing arguments to execute various functions like transcription, recording, serving, and configuration.

## Look here to
- How do I run the transcription command on a specific audio file or record live?
- What arguments control the model, device, and precision during transcription?
- Where is the command to install the daemon as a system service?
- How can I test the text pasting functionality without providing input text?
- What information does the `info` command provide about the system and installed components?
- How do I start the HTTP daemon for remote transcription requests?

## Not here
- The specific logic for loading or saving audio files is in [audio.md](/jarvis_stt/audio.md).
- The core transcription logic, including model initialization, is in [engine.md](/jarvis_stt/engine.md).
- Details on desktop injection mechanisms are in [desktop/__init__.md](/jarvis_stt/desktop/__init__.md).
- The configuration structure and settings management are in [config.md](/jarvis_stt/config.md) and [settings.md](/jarvis_stt/settings.md).

## How it works
### Running Transcription (`transcribe`)
1. The user invokes `jarvis-stt transcribe` with optional arguments.
2. If an audio file is provided (`args.audio`), `load_audio` reads it. Otherwise, `_record_interactive` captures audio until Enter or timeout.
3. If audio is recorded, it may be saved using `save_wav` if `--save` is present.
4. A `Transcriber` is initialized using `LANGUAGE_MODELS` (or specified models) and device/compute type settings.
5. The transcription loop runs `max(1, args.repeat)` times, calling `transcriber.transcribe(audio, ...)` for each iteration.
6. The results are printed to `sys.stderr`, and the final text is printed to stdout.

### Running Recording (`record`)
1. The user invokes `jarvis-stt record <output_file>`.
2. `_record_interactive` captures audio.
3. If audio is captured, `save_wav` writes the audio to the specified output file.

### Running Pasting (`paste`)
1. The user invokes `jarvis-stt paste` with optional text or `--test`.
2. `get_injector()` attempts to obtain a desktop injector; failure raises `UnsupportedDesktop`.
3. If successful, `time.sleep(args.delay)` pauses execution.
4. `resolve_paste_keys` determines the necessary keys for the injector.
5. `injector.paste_text` injects the text into the focused window.

### Running Serving (`serve`)
1. The user invokes `jarvis-stt serve` with host/port/model arguments.
2. A `Transcriber` is initialized based on CLI arguments and environment settings.
3. `serve` is called, starting the HTTP daemon on the configured host and port.

## Changing it
### Modifying Transcription Defaults
1. Adjust the default model mapping by modifying `LANGUAGE_MODELS` in [config.md](/jarvis_stt/config.md).
2. If changing default compute type behavior, update the logic within `cmd_transcribe` where `Transcriber` is instantiated.
3. Ensure any changes to default device handling are reflected in the `choices` for `--device` in `build_parser`.

### Changing Paste Test Text
1. Modify the constant `PASTE_TEST_TEXT` in `cli.py`.
2. If the test text needs to be dynamic, update the logic in `cmd_paste` to read from a configuration source instead of the hardcoded constant.

## Contracts & pitfalls
- The `Transcriber` initialization relies on `LANGUAGE_MODELS` from [config.md](/jarvis_stt/config.md) being correctly populated.
- `cmd_paste` requires a functional desktop injection backend; failure results in `UnsupportedDesktop` being raised.
- The `serve` command relies on environment variables (`JARVIS_STT_HOST`, `JARVIS_STT_PORT`, etc.) being present if not overridden by CLI arguments.
- The `_record_interactive` function uses `SAMPLE_RATE` from [config.md](/jarvis_stt/config.md) for duration calculation.

## Configuration
- `JARVIS_STT_HOST`: Controls the host address for the HTTP daemon (default read from environment).
- `JARVIS_STT_PORT`: Controls the port for the HTTP daemon (default read from environment).
- `JARVIS_STT_TOKEN`: Controls the required authorization token for the HTTP daemon (default read from environment).
- `JARVIS_STT_IDLE_UNLOAD`: Controls how long the daemon waits before unloading models (default read from environment).
- `JARVIS_STT_GPU_HEADROOM`: Controls the minimum free GPU memory required for model loading (default read from environment).
- `paste_keys`: Controls the key combinations used for pasting (managed via [settings.md](/jarvis_stt/settings.md)).
