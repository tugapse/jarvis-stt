import subprocess

import pytest

from jarvis_stt import desktop
from jarvis_stt.desktop import gnome_wayland


class FakeKeyboard:
    def __init__(self):
        self.pressed = []
        self.closed = False

    def send_paste(self, keys="ctrl+v"):
        self.pressed.append(keys)

    def close(self):
        self.closed = True


@pytest.fixture
def injector(monkeypatch):
    monkeypatch.setattr(gnome_wayland.shutil, "which", lambda tool: f"/usr/bin/{tool}")
    calls = []

    def fake_run(cmd, **kw):
        calls.append((cmd, kw))
        if cmd[0].endswith("wl-paste"):
            return subprocess.CompletedProcess(cmd, 0, stdout="olá, Jarvis".encode(), stderr=b"")
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(gnome_wayland.subprocess, "run", fake_run)
    inj = gnome_wayland.GnomeWaylandInjector(keyboard=FakeKeyboard())
    inj.calls = calls
    return inj


def test_clipboard_round_trip(injector):
    assert injector.get_clipboard() == "olá, Jarvis"
    injector.set_clipboard("ação")
    cmd, kw = injector.calls[-1]
    assert cmd[0] == "/usr/bin/wl-copy"
    assert kw["input"] == "ação".encode()
    # wl-copy's child keeps serving the clipboard: its output must not be captured
    assert kw["stdout"] is subprocess.DEVNULL and "capture_output" not in kw


def test_empty_clipboard(injector, monkeypatch):
    monkeypatch.setattr(gnome_wayland.subprocess, "run",
                        lambda cmd, **kw: subprocess.CompletedProcess(cmd, 1, stdout=b"", stderr=b"Nothing is copied"))
    assert injector.get_clipboard() is None


def test_paste_and_close(injector):
    injector.send_paste("ctrl+shift+v")
    assert injector.keyboard.pressed == ["ctrl+shift+v"]
    assert injector.active_window() is None
    injector.close()
    assert injector.keyboard.closed


def test_missing_wl_clipboard(monkeypatch):
    monkeypatch.setattr(gnome_wayland.shutil, "which", lambda tool: None)
    with pytest.raises(desktop.UnsupportedDesktop, match="wl-clipboard"):
        gnome_wayland.GnomeWaylandInjector(keyboard=FakeKeyboard())


def test_get_injector_picks_gnome(monkeypatch):
    created = []
    monkeypatch.setattr(gnome_wayland.GnomeWaylandInjector, "__init__", lambda self: created.append(self))
    inj = desktop.get_injector(desktop.Desktop("linux", "wayland", "GNOME"))
    assert isinstance(inj, gnome_wayland.GnomeWaylandInjector) and created


def test_clipboard_owner_not_answering(injector, monkeypatch):
    def hang(cmd, **kw):
        raise subprocess.TimeoutExpired(cmd, kw.get("timeout"))

    monkeypatch.setattr(gnome_wayland.subprocess, "run", hang)
    assert injector.get_clipboard() is None
