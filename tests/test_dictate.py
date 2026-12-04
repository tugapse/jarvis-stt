import os

from jarvis_stt import dictate
from jarvis_stt.cli import build_parser


def test_parser():
    args = build_parser().parse_args(["dictate", "--language", "pt", "--terminal"])
    assert args.func is dictate.run
    assert args.language == "pt" and args.terminal and not args.cancel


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
