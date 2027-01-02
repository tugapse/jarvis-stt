# jarvis_stt/server.py (`server.py`)

This file implements the HTTP daemon that serves transcription, warmup, and unloading endpoints, managing model lifecycle based on usage and idle timeouts.

## Look here to
- How to configure the server to listen on a specific host or port.
- Where to find the logic for handling incoming audio data and transcription requests.
- How to implement the background model unloading mechanism based on inactivity.
- What the required authorization token format is for protected endpoints.
- How to trigger a background model loading process via the `/warmup` endpoint.

## Not here
- The core logic for audio decoding: handled in [audio.md](/jarvis_stt/audio.md).
- The underlying transcription engine implementation: detailed in [engine.md](/jarvis_stt/engine.md).
- The definition of the `Service` class methods: see [service.md](/jarvis_stt/service.md).
- CLI argument parsing and startup logic: see [cli.md](/jarvis_stt/cli.md).

## How it works
### Starting the Server
1. `serve` is called with a `transcriber` instance, host, port, and optional token/idle unload settings.
2. A `Service` instance is created, which initializes the idle unload thread if `idle_unload` is positive.
3. A `ThreadingHTTPServer` is created using `make_handler`, which binds the `Service` instance and token to the HTTP request handler.
4. The server starts listening via `server.serve_forever()`.
5. On receiving a signal (like SIGTERM), the `stop` function is called, which raises `KeyboardInterrupt`, leading to `server.server_close()` and `service.close()`.

### Handling a Transcription Request (`POST /transcribe`)
1. `make_handler` intercepts the request, checks authorization via `_authorized()`.
2. `_read_body()` reads the audio data, respecting `MAX_BODY`.
3. `_language()` parses the `language` query parameter, validating its format.
4. `_transcribe()` attempts to decode the body using `decode_audio_bytes` from [audio.md](/jarvis_stt/audio.md).
5. If decoding succeeds, `service.transcribe()` is called, which acquires the `lock` to manage state, calls `self.transcriber.transcribe()`, and returns the structured JSON response.
6. If transcription fails (e.g., OOM), the handler catches the exception and returns a 503 or 500 status.

### Handling Warmup (`POST /warmup`)
1. `do_POST` routes to `/warmup`.
2. `service.warmup(language)` is called, which checks if all required models are loaded.
3. If not all models are loaded, `self.loading` is set to True, and `_load` is started in a background thread.
4. The function immediately returns a 202 Accepted status with `{"status": "loading"}`.

### Idle Unload Cycle
1. The `_idle_loop` thread runs periodically, checking every `check` seconds.
2. It checks if `self.busy`, `self.loading`, or `self.queued` are all false, AND if `time.monotonic() - self.last_used >= self.idle_unload`.
3. If both conditions are met, `self.unload()` is called, which uses `self.transcriber.unload()` to free models.

## Changing it
### Changing the Maximum Audio Size Limit
1. Modify the `MAX_BODY` constant in `server.py`.
2. Update the corresponding error message in `_read_body` and `_read_chunked` to reflect the new limit.

### Modifying Idle Unload Behavior
1. Change the `DEFAULT_IDLE_UNLOAD` constant or the `idle_unload` parameter in `serve`.
2. Adjust the `check` interval calculation within `_idle_loop` if the polling frequency needs to change relative to the unload time.

### Changing the Token Authentication Requirement
1. Modify the `_authorized` method in `Handler` to change the required header name or comparison logic.
2. Update the logic in `do_POST` to determine which endpoints require authorization if the rule changes.

## Contracts & pitfalls
- Requests are strictly queued; the server never refuses a request due to capacity limits, instead queuing it or returning 503 if GPU/CPU resources are exhausted.
- The `Service` relies on `self.lock` to serialize all state-modifying operations (loading, transcription, unloading).
- The `_idle_loop` relies on `self.last_used` being updated correctly by `transcribe` and `warmup` to function as intended.
- The `_read_body` logic must correctly handle both `Content-Length` and `Transfer-Encoding: chunked` headers.
- If `idle_unload` is set to 0, the idle unload thread will not run.

## Configuration
JARVIS_STT_HOST: Controls the host address the server binds to. Default: "127.0.0.1".
JARVIS_STT_PORT: Controls the TCP port the server listens on. Default: 8178.
JARVIS_STT_TOKEN: The bearer token required for protected endpoints. Default: None.
JARVIS_STT_IDLE_UNLOAD: Time in seconds before models are unloaded if inactive. Default: 600.
JARVIS_STT_GPU_HEADROOM: Controls GPU headroom settings (read by `Service` initialization, though not explicitly used in the provided methods). Default: None.
