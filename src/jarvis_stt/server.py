"""
HTTP daemon: keeps the models loaded and transcribes audio sent by clients (Jarvis, jarvis-wake,
desktop dictation, another machine on the LAN). Standard library only (``http.server``).

    jarvis-stt serve                          # 127.0.0.1:8178
    jarvis-stt serve --host 0.0.0.0 --token SECRET   # LAN, clients send "Authorization: Bearer SECRET"

API (JSON responses; errors are ``{"error": "..."}`` with a 4xx/5xx status):

    POST /transcribe[?language=auto|pt|en|…]   body: the audio (audio/wav 16 kHz mono int16 is
         the fast path; other WAV rates, mp3, ogg, flac, webm… are decoded with PyAV)
         → {"text", "language", "language_probability", "duration", "model", "device",
            "queue_ms", "load_ms", "detect_ms", "transcribe_ms"}
    POST /warmup[?language=…]   start loading the models in the background, return at once (202)
         → {"status": "loading"|"loaded", "models": [...]}
    POST /unload                free the models now (GPU memory back to other programs)
    GET  /health                → {"status": "ok", "version", "loaded": [languages], "models": [...],
                                   "devices": {model: device}, "busy", "queued", "loading", "device",
                                   "compute_type", "idle_unload_s"}

Requests are served one at a time (queued, never refused). When the GPU is full (an LLM loaded
next to it), the other models are freed and, failing that, the model runs on the CPU ("device" in
the response says where it ran; 503 if even that fails). Models are loaded on first use (or by
/warmup) and unloaded after ``idle_unload`` seconds without requests. When a token is set, every
endpoint except GET /health needs ``Authorization: Bearer <token>``.
"""

import hmac
import json
import os
import sys
import threading
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from jarvis_stt import __version__

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8178
DEFAULT_IDLE_UNLOAD = 600  # seconds; 0 = never
MAX_BODY = 50 * 1024 * 1024  # 50 MB ≈ 26 min of 16 kHz int16
MAX_PROMPT = 500  # characters; Whisper keeps at most ~half its 448-token context for it
LANGUAGE_CHARS = set("abcdefghijklmnopqrstuvwxyz*")


class Service:
    """The model side of the daemon: one lock serializes loading, transcription and unloading, so
    concurrent requests queue up instead of being refused."""

    def __init__(self, transcriber, idle_unload: float = DEFAULT_IDLE_UNLOAD, log=None):
        self.transcriber = transcriber
        self.idle_unload = idle_unload
        self.log = log or (lambda msg: print(msg, file=sys.stderr, flush=True))
        self.lock = threading.Lock()
        self.state = threading.Lock()  # guards the counters below
        self.queued = 0
        self.busy = False
        self.loading = False
        self.last_used = time.monotonic()
        self._stop = threading.Event()
        if idle_unload > 0:
            threading.Thread(target=self._idle_loop, daemon=True, name="idle-unload").start()

    # -- requests ---------------------------------------------------------------------------------

    def transcribe(self, audio, language: str = "auto", prompt: str | None = None) -> dict:
        t0 = time.monotonic()
        with self.state:
            self.queued += 1
        with self.lock:
            queue_ms = (time.monotonic() - t0) * 1000
            with self.state:
                self.queued -= 1
                self.busy = True
            try:
                r = self.transcriber.transcribe(audio, language, prompt)
            finally:
                with self.state:
                    self.busy = False
                self.last_used = time.monotonic()
        return {
            "text": r.text,
            "language": r.language,
            "language_probability": None if r.language_probability is None else round(r.language_probability, 3),
            "duration": round(r.duration_s, 2),
            "model": r.model,
            "device": r.device,
            "queue_ms": round(queue_ms),
            "load_ms": round(r.load_s * 1000),
            "detect_ms": round(r.detect_s * 1000),
            "transcribe_ms": round(r.transcribe_s * 1000),
        }

    def warmup(self, language: str = "auto") -> dict:
        names = self.transcriber.models_for(language)
        self.last_used = time.monotonic()
        if all(name in self.transcriber.loaded for name in names):
            return {"status": "loaded", "models": names}
        with self.state:
            already = self.loading
            self.loading = True
        if not already:
            threading.Thread(target=self._load, args=(names,), daemon=True, name="warmup").start()
        return {"status": "loading", "models": names}

    def _load(self, names: list[str]) -> None:
        try:
            with self.lock:
                for name in names:
                    if name not in self.transcriber.loaded:
                        t0 = time.monotonic()
                        self.transcriber.model(name)
                        self.log(f"warmup: loaded {name} in {time.monotonic() - t0:.1f} s")
                self.last_used = time.monotonic()
        except Exception as exc:  # a failed warmup is reported again by the next /transcribe
            self.log(f"warmup failed: {exc}")
        finally:
            with self.state:
                self.loading = False

    def unload(self, reason: str = "request") -> list[str]:
        with self.lock:
            names = self.transcriber.unload()
        if names:
            self.log(f"unloaded {', '.join(names)} ({reason})")
        return names

    def health(self) -> dict:
        t = self.transcriber
        with self.state:
            busy, queued, loading = self.busy, self.queued, self.loading
        return {
            "status": "ok",
            "version": __version__,
            "loaded": t.loaded_languages(),
            "models": list(t.loaded),
            "devices": dict(t.devices),
            "busy": busy,
            "queued": queued,
            "loading": loading,
            "device": t.device,
            "compute_type": t.compute_type,
            "idle_unload_s": self.idle_unload,
        }

    # -- idle unload ------------------------------------------------------------------------------

    def _idle_loop(self) -> None:
        check = max(1.0, min(30.0, self.idle_unload / 4))
        while not self._stop.wait(check):
            if not self.transcriber.loaded:
                continue
            with self.state:
                active = self.busy or self.loading or self.queued
            if not active and time.monotonic() - self.last_used >= self.idle_unload:
                self.unload(f"idle for {self.idle_unload:.0f} s")

    def close(self) -> None:
        self._stop.set()


def _json_error(status: int, message: str) -> tuple[int, dict]:
    return status, {"error": message}


def make_handler(service: Service, token: str | None):
    class Handler(BaseHTTPRequestHandler):
        server_version = f"jarvis-stt/{__version__}"
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt, *args):  # one short line per request on stderr
            service.log(f"{self.address_string()} {fmt % args}")

        # -- plumbing -----------------------------------------------------------------------------

        def _send(self, status: int, body: dict) -> None:
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _authorized(self) -> bool:
            if not token:
                return True
            header = self.headers.get("Authorization", "")
            given = header[7:].strip() if header.lower().startswith("bearer ") else ""
            return hmac.compare_digest(given.encode(), token.encode())

        def _read_chunked(self) -> bytes | None:
            data = bytearray()
            while True:
                line = self.rfile.readline(1024)
                try:
                    size = int(line.split(b";")[0].strip(), 16)
                except ValueError:
                    self.close_connection = True
                    self._send(*_json_error(HTTPStatus.BAD_REQUEST, "bad chunked encoding"))
                    return None
                if size == 0:
                    while self.rfile.readline(1024) not in (b"\r\n", b"\n", b""):
                        pass  # trailers
                    return bytes(data)
                if len(data) + size > MAX_BODY:
                    self.close_connection = True
                    self._send(*_json_error(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, f"audio larger than {MAX_BODY} bytes"))
                    return None
                data += self.rfile.read(size)
                self.rfile.readline(1024)  # CRLF after the chunk

        def _read_body(self) -> bytes | None:
            if "chunked" in self.headers.get("Transfer-Encoding", "").lower():
                return self._read_chunked()
            length = self.headers.get("Content-Length")
            if length is None:
                return b""  # a POST without a body (curl -X POST, fetch without body)
            try:
                n = int(length)
            except ValueError:
                self._send(*_json_error(HTTPStatus.BAD_REQUEST, "bad Content-Length"))
                return None
            if n > MAX_BODY:
                self.close_connection = True
                self._send(*_json_error(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, f"audio larger than {MAX_BODY} bytes"))
                return None
            return self.rfile.read(n) if n else b""

        def _language(self, query: dict) -> str | None:
            language = query.get("language", ["auto"])[0].strip().lower() or "auto"
            if language != "auto" and (not 2 <= len(language) <= 3 or not set(language) <= LANGUAGE_CHARS):
                self._send(*_json_error(HTTPStatus.BAD_REQUEST, f"bad language {language!r} (auto, pt, en, …)"))
                return None
            return language

        # -- routes -------------------------------------------------------------------------------

        def do_GET(self):
            url = urlparse(self.path)
            if url.path == "/health":
                self._send(HTTPStatus.OK, service.health())
            elif url.path in ("/transcribe", "/warmup", "/unload"):
                self._send(*_json_error(HTTPStatus.METHOD_NOT_ALLOWED, f"use POST {url.path}"))
            else:
                self._send(*_json_error(HTTPStatus.NOT_FOUND, f"no route {url.path}"))

        def do_POST(self):
            url = urlparse(self.path)
            query = parse_qs(url.query)
            if url.path not in ("/transcribe", "/warmup", "/unload"):
                self._read_body()  # keep the connection usable
                self._send(*_json_error(HTTPStatus.NOT_FOUND, f"no route {url.path}"))
                return
            if not self._authorized():
                self.close_connection = True
                self._send(*_json_error(HTTPStatus.UNAUTHORIZED, "missing or wrong bearer token"))
                return
            body = self._read_body()
            if body is None:
                return
            language = self._language(query)
            if language is None:
                return
            if url.path == "/warmup":
                self._send(HTTPStatus.ACCEPTED, service.warmup(language))
            elif url.path == "/unload":
                self._send(HTTPStatus.OK, {"unloaded": service.unload()})
            else:
                prompt = query.get("prompt", [""])[0].strip()
                if len(prompt) > MAX_PROMPT:
                    self._send(*_json_error(HTTPStatus.BAD_REQUEST, f"prompt longer than {MAX_PROMPT} characters"))
                    return
                self._transcribe(body, language, prompt or None)

        def _transcribe(self, body: bytes, language: str, prompt: str | None = None) -> None:
            from jarvis_stt.audio import AudioDecodeError, decode_audio_bytes

            if not body:
                self._send(*_json_error(HTTPStatus.BAD_REQUEST, "empty body: send the audio as the request body"))
                return
            try:
                audio = decode_audio_bytes(body)
            except AudioDecodeError as exc:
                self._send(*_json_error(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, str(exc)))
                return
            if audio.size == 0:
                self._send(*_json_error(HTTPStatus.BAD_REQUEST, "the audio is empty"))
                return
            try:
                self._send(HTTPStatus.OK, service.transcribe(audio, language, prompt))
            except Exception as exc:
                from jarvis_stt.engine import is_out_of_memory

                service.log(f"transcription failed: {exc!r}")
                status = HTTPStatus.SERVICE_UNAVAILABLE if is_out_of_memory(exc) else HTTPStatus.INTERNAL_SERVER_ERROR
                self._send(*_json_error(status, f"transcription failed: {exc}"))

    return Handler


def is_loopback(host: str) -> bool:
    return host in ("127.0.0.1", "::1", "localhost") or host.startswith("127.")


def serve(transcriber, host: str = DEFAULT_HOST, port: int = DEFAULT_PORT, token: str | None = None,
          idle_unload: float = DEFAULT_IDLE_UNLOAD, warmup: bool = False,
          ready: threading.Event | None = None) -> None:
    """Runs the daemon until Ctrl+C / SIGTERM. ``ready`` (tests) is set once the socket listens."""
    import signal

    service = Service(transcriber, idle_unload)
    server = ThreadingHTTPServer((host, port), make_handler(service, token))
    server.daemon_threads = True
    host_shown, port_shown = server.server_address[:2]
    service.log(f"jarvis-stt {__version__} listening on http://{host_shown}:{port_shown} "
                f"(device {transcriber.device}/{transcriber.compute_type}, idle unload "
                f"{f'{idle_unload:.0f} s' if idle_unload > 0 else 'off'}, token {'on' if token else 'off'})")
    if not is_loopback(host) and not token:
        service.log("warning: listening beyond this machine without a token (--token or JARVIS_STT_TOKEN)")
    if warmup:
        service.warmup("auto")

    def stop(*_):
        raise KeyboardInterrupt

    if threading.current_thread() is threading.main_thread() and hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, stop)  # systemd stop → same clean path as Ctrl+C
    if ready:
        ready.set()
    try:
        server.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        service.log("stopping")
    finally:
        server.server_close()
        service.close()


def settings_from_env() -> dict:
    """Defaults that can come from the environment (the CLI flags win)."""
    def number(name, default, cast):
        value = os.environ.get(name)
        return cast(value) if value not in (None, "") else default

    return {
        "host": os.environ.get("JARVIS_STT_HOST") or DEFAULT_HOST,
        "port": number("JARVIS_STT_PORT", DEFAULT_PORT, int),
        "token": os.environ.get("JARVIS_STT_TOKEN") or None,
        "idle_unload": number("JARVIS_STT_IDLE_UNLOAD", DEFAULT_IDLE_UNLOAD, float),
        "gpu_headroom": number("JARVIS_STT_GPU_HEADROOM", None, int),
    }
