import os

from jarvis_stt import dictate
from jarvis_stt.cli import build_parser


def test_parser():
    args = build_parser().parse_args(["dictate", "--language", "pt", "--terminal"])
    assert args.func is dictate.run
    assert args.language == "pt" and args.paste_keys == "ctrl+shift+v" and not args.cancel


def test_running_pid(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setattr(dictate, "_is_ours", lambda pid: True)
    assert dictate.running_pid() is None
    assert dictate._claim_pid_file()
    assert not dictate._claim_pid_file()  # a second press does not start another recording
    assert dictate.running_pid() == os.getpid()
    monkeypatch.setattr(dictate, "_is_ours", lambda pid: False)  # PID reused by another program
    assert dictate.running_pid() is None
    assert not os.path.exists(dictate.pid_file())


def test_stale_pid_file_is_removed(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    with open(dictate.pid_file(), "w") as f:
        f.write("999999999")
    assert dictate.running_pid() is None
    assert not os.path.exists(dictate.pid_file())


def test_cancel_without_recording(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    args = build_parser().parse_args(["dictate", "--cancel", "--no-notify"])
    assert dictate.run(args) == 0
    assert "No dictation in progress" in capsys.readouterr().err


def test_daemon_client_unreachable():
    assert not dictate.DaemonClient("http://127.0.0.1:9", None).available()


def _watcher(silence_s=1.0, no_speech_s=None):
    from jarvis_stt.audio import SilenceWatcher

    events = []
    w = SilenceWatcher(silence_s, lambda: events.append("silence"), no_speech_s, lambda: events.append("none"))
    return w, events


def _windows(seconds):
    from jarvis_stt.audio import SilenceWatcher
    from jarvis_stt.config import SAMPLE_RATE

    return int(seconds * SAMPLE_RATE / SilenceWatcher.WINDOW)


def test_silence_watcher_waits_for_speech_then_silence():
    import numpy as np

    w, events = _watcher(silence_s=1.0)
    w.process(np.zeros(_windows(3)))  # silence before speaking: no stop
    assert events == []
    w.process(np.ones(_windows(2)))  # speech
    w.process(np.zeros(_windows(0.5)))  # a short pause
    w.process(np.ones(_windows(1)))
    assert events == []
    w.process(np.zeros(_windows(1.1)))
    assert events == ["silence"]
    w.process(np.zeros(_windows(3)))  # fires once
    assert events == ["silence"]


def test_silence_watcher_no_speech():
    import numpy as np

    w, events = _watcher(silence_s=1.0, no_speech_s=5)
    w.process(np.zeros(_windows(4.9)))
    assert events == []
    w.process(np.zeros(_windows(0.2)))
    assert events == ["none"]


def test_silence_watcher_thread_with_fake_vad():
    import numpy as np

    from jarvis_stt.audio import SilenceWatcher
    from jarvis_stt.config import SAMPLE_RATE

    import threading

    fired = threading.Event()
    w = SilenceWatcher(0.5, fired.set, vad=lambda win: (np.abs(win.reshape(-1, 512)).max(axis=1) > 0.1).astype(float))
    w.start()
    w.feed(np.full(SAMPLE_RATE, 0.5, dtype=np.float32))  # 1 s "speech"
    for _ in range(10):
        w.feed(np.zeros(1000, dtype=np.float32))  # odd chunk sizes
    assert fired.wait(2)
    w.stop()


def test_dictate_auto_stop_option():
    parser = build_parser()
    assert parser.parse_args(["dictate"]).auto_stop == 0
    assert parser.parse_args(["dictate", "--auto-stop"]).auto_stop == 2.0
    assert parser.parse_args(["dictate", "--auto-stop", "3"]).auto_stop == 3.0


def test_injector_loader_returns_and_closes():
    from jarvis_stt.dictate import InjectorLoader

    class Inj:
        closed = False

        def close(self):
            self.closed = True

    loader = InjectorLoader(factory=Inj).start()
    inj = loader.result()
    assert isinstance(inj, Inj)
    loader.close()
    assert inj.closed


def test_injector_loader_wraps_errors():
    import pytest

    from jarvis_stt.desktop import UnsupportedDesktop
    from jarvis_stt.dictate import InjectorLoader

    def boom():
        raise PermissionError("uinput")

    loader = InjectorLoader(factory=boom).start()
    with pytest.raises(UnsupportedDesktop, match="uinput"):
        loader.result()
    loader.close()  # nothing to close, must not raise


def test_notifier_ask_does_not_block(tmp_path):
    """notify-send that never flushes its id (GNOME without stdbuf) must not stall the caller."""
    import time

    from jarvis_stt.dictate import Notifier

    fake = tmp_path / "notify-send"
    fake.write_text("#!/bin/sh\nsleep 30\n")
    fake.chmod(0o755)
    n = Notifier()
    n.cmd = str(fake)
    n.line_buffered = []
    t = time.monotonic()
    n.ask("Recording", "", {"stop": "Stop"}, lambda a: None, urgency="critical")
    assert time.monotonic() - t < 3
    n.close()


def test_notifier_reads_id_and_actions(tmp_path):
    import threading

    from jarvis_stt.dictate import Notifier

    fake = tmp_path / "notify-send"
    fake.write_text("#!/bin/sh\necho 42\nsleep 0.2\necho stop\n")
    fake.chmod(0o755)
    clicked = threading.Event()
    n = Notifier()
    n.cmd = str(fake)
    n.ask("Recording", "", {"stop": "Stop"}, lambda a: clicked.set())
    assert n.id == "42"
    assert clicked.wait(3)
    n.close()
