import subprocess

import pytest

from jarvis_stt import setup
from jarvis_stt.desktop import Desktop

GNOME = Desktop("linux", "wayland", "GNOME")
KDE = Desktop("linux", "wayland", "KDE")


@pytest.fixture
def system(monkeypatch):
    """A machine with apt-get, setfacl and the given tools; /dev/uinput writable or not."""
    state = {"tools": {"apt-get", "setfacl"}, "uinput": False}
    monkeypatch.setattr(setup.shutil, "which", lambda t: f"/usr/bin/{t}" if t in state["tools"] else None)
    monkeypatch.setattr(setup, "uinput_writable", lambda: state["uinput"])
    return state


def test_gnome_needs_everything(system):
    steps = setup.paste_steps(GNOME, user="me")
    assert [s.commands[0] for s in steps][0] == ["apt-get", "install", "-y", "wl-clipboard"]
    uinput = steps[1].commands
    assert ["usermod", "-aG", "input", "me"] in uinput
    assert uinput[-1] == ["setfacl", "-m", "u:me:rw", "/dev/uinput"]


def test_ready(system):
    system["tools"] |= {"wl-copy", "wl-paste"}
    system["uinput"] = True
    assert setup.paste_steps(GNOME, user="me") == []


def test_kde_qdbus_and_no_setfacl(system):
    system["tools"] = {"pacman"}
    steps = setup.paste_steps(KDE, user="me")
    assert steps[0].commands == [["pacman", "-S", "--needed", "--noconfirm", "qt6-tools"]]
    assert not any(c[0] == "setfacl" for c in steps[1].commands)
    assert "next login" in steps[1].note


def test_unsupported_desktop(system):
    with pytest.raises(SystemExit):
        setup.paste_steps(Desktop("linux", "x11", "GNOME"))


def test_apply_uses_sudo_and_stops_on_failure(monkeypatch):
    monkeypatch.setattr(setup.os, "geteuid", lambda: 1000)
    ran = []

    def run(cmd):
        ran.append(cmd)
        return subprocess.CompletedProcess(cmd, 1 if cmd[1] == "false" else 0)

    steps = [setup.Step("a", [["true"], ["false"], ["never"]]), setup.Step("b", [["ok"]])]
    assert setup.apply(steps, run=run) is False
    assert ran == [["sudo", "true"], ["sudo", "false"], ["sudo", "ok"]]
