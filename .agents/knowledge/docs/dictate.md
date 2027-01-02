# Desktop dictation (`jarvis_stt/dictate.py`)

This file manages the entire process of desktop dictation, handling hotkey toggling, audio recording, transcription (via daemon or local engine), and pasting the resulting text into the active window.

## Look here to
- How to implement the logic for stopping a recording started by a previous hotkey press.
- Where to configure the daemon URL or token for transcription services.
- How to modify the behavior when audio recording is stopped due to silence or time limit.
- How to integrate custom desktop injection logic for pasting text.
- Where to adjust the minimum recording time before transcription is attempted.

## Not here
- The definition of the audio recording mechanism: handled in [audio.py](/jarvis_stt/audio.md).
- The core transcription logic for local models: found in [engine.py](/jarvis_stt/engine.md).
- The configuration structure for the daemon: defined in [config.py](/jarvis_stt/config.md).
- The implementation of desktop notification handling: detailed in [desktop/__init__.py](/jarvis_stt/desktop/__init__.md).

## How it works
### Toggling Recording State
1. `run` checks `running_pid()` to see if a recording is active.
2. If active, `os.kill(pid, signal.SIGUSR2 if args.cancel else signal.SIGUSR1)` sends a stop/cancel signal, and `run` returns immediately.
3. If not active, `_claim_pid_file()` attempts to claim a PID file; if it fails, another process is running, and `run` returns.
4. If successful, `record_and_paste` is called to start the recording flow.

### Recording and Transcription Flow
1. `record_and_paste` initializes `DaemonClient` and checks `client.available()` to determine if the daemon is reachable.
2. If `args.auto_stop` is set, `SilenceWatcher` is started; otherwise, it is not.
3. `Recorder` starts recording, feeding chunks to the `SilenceWatcher` if present.
4. `notify.ask` displays the recording notification, blocking until a user action or timeout.
5. Upon completion (via signal, notification click, or timeout), `rec.stop()` is called, and the outcome is determined.
6. If the outcome is not CANCEL or NO_SPEECH, the audio is converted to WAV bytes using `_wav_bytes`.
7. Transcription is performed: either `client.transcribe` (daemon) or `engine.transcribe` (local).
8. If pasting is enabled (`args.no_paste` is false), `InjectorLoader` is used to get the injector, and `injector.paste_text` is called after resolving paste keys.

### Local Engine Preloading Flow
1. `LocalEngine.__init__` creates a `Transcriber` instance and starts a background thread targeting `_preload`.
2. `_preload` iterates over models returned by `self.transcriber.models_for(language)` and calls `self.transcriber.model(name)` for each.
3. `LocalEngine.transcribe` calls `self.thread.join()` to ensure preloading is complete before calling `self.transcriber.transcribe`.

## Changing it
### Modifying the Daemon URL/Token
1. Update the `default_url` function to use a different fallback mechanism if `JARVIS_STT_URL` is not set.
2. Modify `add_arguments` to change the default value or help text for `--url` or `--token`.

### Changing Auto-Stop Behavior
1. Adjust the constant `AUTO_STOP_S` or `NO_SPEECH_S` at the top of the file.
2. If the logic needs to change how silence is detected, modify the `on_silence` or `on_no_speech` callbacks passed to `SilenceWatcher` within `record_and_paste`.

### Changing Paste Keys Resolution
1. Modify the call to `resolve_paste_keys(args.paste_keys, injector)` within `record_and_paste` if the logic for determining paste keys needs adjustment.
2. Ensure that `jarvis_stt.desktop.resolve_paste_keys` is updated if the expected input format changes.

## Contracts & pitfalls
- The recording process relies on POSIX signals (`SIGUSR1`, `SIGUSR2`); it will fail gracefully on systems lacking these signals (e.g., Windows).
- The PID file mechanism (`_claim_pid_file`, `running_pid`) assumes that if a PID is found, it belongs to this process or is stale; stale files are cleaned up upon detection.
- The `Notifier` relies on `notify-send` and `stdbuf` being available in the system PATH for desktop notifications to function.
- The `InjectorLoader` assumes that if `self.factory()` raises an exception, it is either an `UnsupportedDesktop` or something that should be wrapped as such.
- The `DaemonClient` assumes the daemon returns JSON on success and handles HTTP errors by attempting to parse an error message from the response body.

## Configuration
- `JARVIS_STT_URL`: Controls the base URL for the transcription daemon. Default is derived from `jarvis_stt.server.settings_from_env()['port']` if the environment variable is unset.
- `JARVIS_STT_TOKEN`: The authentication token for the transcription daemon. Default is read from `jarvis_stt.settings.settings_from_env()['token']`.
- `no_notify`: Boolean flag controlling whether desktop notifications are displayed. Default is `False`.
- `paste_keys`: Argument controlling how paste keys are resolved, read via `add_paste_keys_arguments`. Default depends on `jarvis_stt.settings.settings_from_env()`.
