"""
Desktop dictation, made for a global hotkey: the first run starts recording, the next run stops it,
transcribes and pastes the text into the focused window.

    jarvis-stt dictate                    # toggle: start recording / stop, transcribe and paste
    jarvis-stt dictate --language pt      # force the language (one hotkey per language)
    jarvis-stt dictate --terminal         # force Ctrl+Shift+V (default: the paste-keys setting, auto)
    jarvis-stt dictate --cancel           # stop the recording and throw it away
    jarvis-stt dictate --auto-stop        # also stop on its own after 2 s of silence

Clicking the "Recording…" notification (or its Stop button) also stops; Cancel throws it away.

The recording runs in the process started by the first press; later runs only signal it (SIGUSR1 =
stop and paste, SIGUSR2 = cancel), so they return at once. The options that matter (language,
paste keys…) are the ones given to the first run. Pasting uses the paste-keys setting
(`jarvis-stt config`): ``auto`` (default) presses Ctrl+Shift+V when the focused window is a
terminal and Ctrl+V elsewhere. Transcription goes to the daemon
(`jarvis-stt serve`, http://127.0.0.1:8178 by default, `--url`/`JARVIS_STT_URL`), which keeps the
models loaded; the models are warmed up while you speak. Without a daemon the models are loaded in
this process (a few seconds more per dictation). Progress shows as desktop notifications
(notify-send) and the text is also printed on stdout.

Linux and macOS (signals); the paste step needs a supported desktop, see `jarvis-stt info`.
"""

import argparse
import io
import json
import os
import signal
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from jarvis_stt.config import SAMPLE_RATE

MIN_SECONDS = 0.3  # shorter recordings (a double press) are dropped
AUTO_STOP_S = 2.0  # --auto-stop without a value: seconds of silence after speech
NO_SPEECH_S = 10.0  # --auto-stop: give up when nothing was said in this long
STOP, CANCEL, NO_SPEECH = "stop", "cancel", "no-speech"


def state_dir() -> str:
    base = os.environ.get("XDG_RUNTIME_DIR") or os.path.join(tempfile.gettempdir(), f"jarvis-stt-{os.getuid()}")
    path = os.path.join(base, "jarvis-stt")
    os.makedirs(path, mode=0o700, exist_ok=True)
    return path


def pid_file() -> str:
    return os.path.join(state_dir(), "dictate.pid")


def _is_ours(pid: int) -> bool:
    """Linux: make sure the PID was not reused by another program (elsewhere: trust it)."""
    try:
        with open(f"/proc/{pid}/cmdline", "rb") as f:
            return b"jarvis" in f.read()
    except FileNotFoundError:
        return True


def running_pid() -> int | None:
    """PID of the dictation recording in progress, or None (a stale file is removed)."""
    path = pid_file()
    try:
        with open(path) as f:
            pid = int(f.read().strip())
        os.kill(pid, 0)
        if not _is_ours(pid):
            raise ProcessLookupError
        return pid
    except FileNotFoundError:
        return None
    except (ValueError, ProcessLookupError, PermissionError):
        try:
            os.remove(path)
        except FileNotFoundError:
            pass
        return None


class Notifier:
    """Desktop notifications through notify-send, each one replacing the previous one."""

    def __init__(self, enabled: bool = True):
        import shutil

        self.cmd = shutil.which("notify-send") if enabled else None
        # notify-send prints the notification id with stdio: through a pipe it stays in the buffer
        # until notify-send exits (on GNOME, when the notification is closed); stdbuf flushes it
        self.line_buffered = ["stdbuf", "-oL"] if shutil.which("stdbuf") else []
        self.id: str | None = None
        self.waiting: subprocess.Popen | None = None  # notify-send waiting for a click on an action

    def _args(self, summary: str, body: str, timeout_ms: int, icon: str, urgency: str = "") -> list[str]:
        args = [self.cmd, "-a", "jarvis-stt", "-i", icon, "-t", str(timeout_ms), "-p"]
        if urgency:
            args += ["-u", urgency]
        if self.id:
            args += ["-r", self.id]
        return args

    def _stop_waiting(self) -> None:
        if self.waiting is not None:
            self.waiting.kill()  # SIGKILL: no handler that could close the (replaced) notification
            self.waiting.wait()
            self.waiting = None

    def __call__(self, summary: str, body: str = "", timeout_ms: int = 4000, icon: str = "audio-input-microphone"):
        print(f"{summary}{': ' + body if body else ''}", file=sys.stderr)
        if not self.cmd:
            return
        try:
            out = subprocess.run(self._args(summary, body, timeout_ms, icon) + [summary, body],
                                 capture_output=True, text=True, timeout=5)
            self.id = out.stdout.strip() or self.id
        except (OSError, subprocess.SubprocessError):
            pass
        self._stop_waiting()

    def ask(self, summary: str, body: str, actions: dict[str, str], on_action, timeout_ms: int = 4000,
            icon: str = "audio-input-microphone", urgency: str = "") -> None:
        """A notification with buttons; ``on_action(name)`` is called (from a thread) when one is
        clicked. The name ``default`` is the click on the notification itself. Closing it does
        nothing. ``urgency="critical"`` keeps it on screen (GNOME hides normal ones after a few
        seconds). Never blocks for more than ~1 s."""
        import select

        print(f"{summary}{': ' + body if body else ''}", file=sys.stderr)
        if not self.cmd:
            return
        args = self._args(summary, body, timeout_ms, icon, urgency)
        for name, label in actions.items():
            args += ["-A", f"{name}={label}"]
        try:
            proc = subprocess.Popen(self.line_buffered + args + [summary, body], stdout=subprocess.PIPE,
                                    stderr=subprocess.DEVNULL, text=True)
        except OSError:
            return
        # the id comes first; wait for it briefly so later notifications replace this one
        if select.select([proc.stdout], [], [], 1.0)[0]:
            first = proc.stdout.readline().strip()
            if first.isdigit():
                self.id = first
            elif first in actions:
                on_action(first)
        self._stop_waiting()
        self.waiting = proc

        def wait():
            for line in proc.stdout:
                line = line.strip()
                if line.isdigit() and not self.id:
                    self.id = line
                elif line in actions:
                    on_action(line)

        threading.Thread(target=wait, daemon=True).start()

    def close(self) -> None:
        self._stop_waiting()


class DaemonClient:
    def __init__(self, url: str, token: str | None):
        self.url = url.rstrip("/")
        self.token = token

    def _request(self, method: str, path: str, data: bytes | None = None, timeout: float = 5) -> dict:
        req = urllib.request.Request(self.url + path, data=data, method=method)
        if self.token:
            req.add_header("Authorization", f"Bearer {self.token}")
        if data is not None:
            req.add_header("Content-Type", "audio/wav")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read())
        except urllib.error.HTTPError as exc:
            try:
                message = json.loads(exc.read()).get("error", str(exc))
            except ValueError:
                message = str(exc)
            raise RuntimeError(f"daemon: {message}") from exc

    def available(self) -> bool:
        try:
            return self._request("GET", "/health", timeout=1).get("status") == "ok"
        except (OSError, RuntimeError, ValueError):
            return False

    def warmup(self, language: str) -> None:
        try:
            self._request("POST", "/warmup?" + urllib.parse.urlencode({"language": language}))
        except (OSError, RuntimeError, ValueError):
            pass

    def transcribe(self, wav: bytes, language: str, prompt: str | None) -> str:
        query = {"language": language}
        if prompt:
            query["prompt"] = prompt
        return self._request("POST", "/transcribe?" + urllib.parse.urlencode(query), wav, timeout=180)["text"]


class LocalEngine:
    """No daemon: load the models in this process, starting while the user speaks."""

    def __init__(self, language: str):
        from jarvis_stt.config import LANGUAGE_MODELS
        from jarvis_stt.engine import Transcriber

        self.transcriber = Transcriber(LANGUAGE_MODELS)
        self.thread = threading.Thread(target=self._preload, args=(language,), daemon=True)
        self.thread.start()

    def _preload(self, language: str) -> None:
        try:
            for name in self.transcriber.models_for(language):
                self.transcriber.model(name)
        except Exception as exc:  # reported again, with context, by transcribe()
            print(f"preload failed: {exc}", file=sys.stderr)

    def transcribe(self, audio, language: str, prompt: str | None) -> str:
        self.thread.join()
        return self.transcriber.transcribe(audio, language, prompt).text


def _wav_bytes(audio) -> bytes:
    import wave

    import numpy as np

    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SAMPLE_RATE)
        w.writeframes((np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes())
    return buf.getvalue()


def _claim_pid_file() -> bool:
    try:
        fd = os.open(pid_file(), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        return False
    with os.fdopen(fd, "w") as f:
        f.write(str(os.getpid()))
    return True


class InjectorLoader:
    """Creates the desktop's text injector in a background thread. ``result()`` waits for it and
    returns it, or raises the UnsupportedDesktop it hit; ``close()`` closes it once it exists."""

    def __init__(self, factory=None):
        self.factory = factory
        self.injector = None
        self.error: Exception | None = None
        self.thread = threading.Thread(target=self._run, daemon=True)

    def _run(self) -> None:
        try:
            if self.factory is None:
                from jarvis_stt.desktop import get_injector

                self.factory = get_injector
            self.injector = self.factory()
        except Exception as exc:
            self.error = exc

    def start(self) -> "InjectorLoader":
        self.thread.start()
        return self

    def result(self):
        self.thread.join()
        if self.error is not None:
            from jarvis_stt.desktop import UnsupportedDesktop

            if isinstance(self.error, UnsupportedDesktop):
                raise self.error
            raise UnsupportedDesktop(str(self.error)) from self.error
        return self.injector

    def close(self) -> None:
        self.thread.join()
        if self.injector is not None:
            self.injector.close()


def record_and_paste(args: argparse.Namespace, notify: Notifier) -> int:
    from jarvis_stt.audio import Recorder, SilenceWatcher

    outcome: list[str] = []
    done = threading.Event()

    def finish(what: str, why: str = ""):
        if not outcome:
            outcome.append(what)
            print(f"Stopped: {what}" + (f" ({why})" if why else ""), file=sys.stderr)
        done.set()

    signal.signal(signal.SIGUSR1, lambda *_: finish(STOP, "shortcut"))
    for sig in (signal.SIGUSR2, signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: finish(CANCEL, "signal"))

    client = DaemonClient(args.url, args.token)
    use_daemon = client.available()
    if use_daemon:
        threading.Thread(target=client.warmup, args=(args.language,), daemon=True).start()

    # The injector is only needed to paste: create it while recording (a uinput device can take
    # ~2 s to appear), so the recording and its notification start at once.
    loader = None if args.no_paste else InjectorLoader().start()
    injector = None

    try:
        watcher = None
        if args.auto_stop:
            watcher = SilenceWatcher(args.auto_stop, on_silence=lambda: finish(STOP, f"{args.auto_stop:g} s of silence"),
                                     no_speech_s=NO_SPEECH_S, on_no_speech=lambda: finish(NO_SPEECH)).start()
        rec = Recorder(args.max_seconds, on_limit=lambda: finish(STOP, "time limit"), on_chunk=watcher.feed if watcher else None)
        try:
            rec.start()
        except Exception as exc:  # no microphone, PortAudio error…
            notify("jarvis-stt: microphone error", str(exc), icon="dialog-error")
            return 1
        language = "" if args.language == "auto" else f" ({args.language})"
        how = f"Stops after {args.auto_stop:g} s of silence, or click here." if args.auto_stop else \
            "Click here or press the shortcut again to stop."
        notify.ask(f"Recording{language}…", how, {"default": "Stop", "stop": "Stop", "cancel": "Cancel"},
                   lambda action: finish(CANCEL if action == "cancel" else STOP, "notification"),
                   timeout_ms=int(args.max_seconds * 1000) + 5000, urgency="critical")
        engine = None if use_daemon else LocalEngine(args.language)
        try:
            done.wait()
        finally:
            audio = rec.stop()
            if watcher:
                watcher.stop()

        if outcome[0] == CANCEL:
            notify("Dictation cancelled", timeout_ms=2000)
            return 130
        if outcome[0] == NO_SPEECH:
            notify("No speech heard", f"Nothing said in {NO_SPEECH_S:g} s: stopped.", timeout_ms=2500)
            return 1
        seconds = len(audio) / SAMPLE_RATE
        if seconds < MIN_SECONDS:
            notify("Nothing recorded", timeout_ms=2000)
            return 1

        notify("Transcribing…", f"{seconds:.1f} s of audio", timeout_ms=60000)
        try:
            if use_daemon:
                text = client.transcribe(_wav_bytes(audio), args.language, args.prompt)
            else:
                text = engine.transcribe(audio, args.language, args.prompt)
        except Exception as exc:
            notify("jarvis-stt: transcription failed", str(exc), icon="dialog-error")
            return 1

        text = text.strip()
        if not text:
            notify("No speech recognised", timeout_ms=2500)
            return 1
        print(text)
        if loader is not None:
            from jarvis_stt.desktop import UnsupportedDesktop

            try:
                injector = loader.result()
            except UnsupportedDesktop as exc:
                notify("jarvis-stt: cannot paste", f"{exc}\n\n{text}", icon="dialog-error", timeout_ms=10000)
                return 1
        if injector is not None:
            from jarvis_stt.desktop import resolve_paste_keys

            keys = resolve_paste_keys(args.paste_keys, injector)
            print(f"paste keys: {keys}", file=sys.stderr)
            injector.paste_text(text + (" " if args.trailing_space else ""), keys=keys,
                                restore_clipboard=not args.keep_clipboard)
        notify("Dictated", text if len(text) <= 200 else text[:197] + "…", timeout_ms=3000)
        return 0
    finally:
        notify.close()
        if loader is not None:
            loader.close()


def run(args: argparse.Namespace) -> int:
    if not hasattr(signal, "SIGUSR1"):
        print("dictate needs POSIX signals (Linux, macOS); not available on Windows yet", file=sys.stderr)
        return 1
    notify = Notifier(enabled=not args.no_notify)
    pid = running_pid()
    if pid is not None:  # a recording is in progress: stop (or cancel) it
        os.kill(pid, signal.SIGUSR2 if args.cancel else signal.SIGUSR1)
        return 0
    if args.cancel:
        print("No dictation in progress.", file=sys.stderr)
        return 0
    if not _claim_pid_file():  # another press won the race
        return 0
    try:
        return record_and_paste(args, notify)
    finally:
        try:
            os.remove(pid_file())
        except FileNotFoundError:
            pass


def default_url() -> str:
    from jarvis_stt.server import settings_from_env

    return os.environ.get("JARVIS_STT_URL") or f"http://127.0.0.1:{settings_from_env()['port']}"


def add_arguments(p: argparse.ArgumentParser) -> None:
    from jarvis_stt.server import settings_from_env

    env = settings_from_env()
    url = default_url()
    p.add_argument("--language", default="auto", help="pt, en, … or auto (default: auto)")
    p.add_argument("--cancel", action="store_true", help="stop the recording in progress without transcribing")
    from jarvis_stt.settings import add_paste_keys_arguments

    add_paste_keys_arguments(p)
    p.add_argument("--no-paste", action="store_true", help="only print the text (stdout), do not paste")
    p.add_argument("--keep-clipboard", action="store_true", help="leave the text in the clipboard")
    p.add_argument("--trailing-space", action="store_true", help="add a space after the text (for dictating in chunks)")
    p.add_argument("--prompt", help='Whisper initial prompt: names or words to expect, e.g. "Jarvis"')
    p.add_argument("--auto-stop", type=float, nargs="?", const=AUTO_STOP_S, default=0, metavar="SECONDS",
                   help=f"also stop after this much silence once you have spoken (default {AUTO_STOP_S:g} s; "
                        f"gives up after {NO_SPEECH_S:g} s without speech)")
    p.add_argument("--max-seconds", type=float, default=120, help="stop on its own after this long (default 120)")
    p.add_argument("--url", default=url, help=f"daemon URL (default {url}) [JARVIS_STT_URL]")
    p.add_argument("--token", default=env["token"], help="daemon token [JARVIS_STT_TOKEN]")
    p.add_argument("--no-notify", action="store_true", help="no desktop notifications")
