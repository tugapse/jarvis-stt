import json
import subprocess

import pytest

from jarvis_stt.desktop import gnome_extension as ext
from jarvis_stt.desktop import gnome_wayland


def test_extension_matches_this_module():
    meta = json.loads(ext.METADATA)
    assert meta["uuid"] == ext.UUID
    js = ext.EXTENSION_JS
    assert f"'{ext.PATH}'" in js and f'name="{ext.IFACE}"' in js and "ActiveWindow()" in js
    # independent of other extensions: its own bus path and interface
    assert "codeclock" not in js.lower()


def test_strv_round_trip():
    assert ext.parse_strv("@as []\n") == []
    v = ext.parse_strv("['ubuntu-dock@ubuntu.com', 'ding@rastersoft.com']\n")
    assert v == ["ubuntu-dock@ubuntu.com", "ding@rastersoft.com"]
    assert ext.format_strv(v) == "['ubuntu-dock@ubuntu.com', 'ding@rastersoft.com']"


@pytest.fixture
def gsettings(monkeypatch):
    state = {"enabled": "['ubuntu-dock@ubuntu.com']\n", "set": []}

    def fake_run(cmd, **kw):
        assert cmd[0] == "gsettings"
        if cmd[1] == "get":
            return subprocess.CompletedProcess(cmd, 0, stdout=state["enabled"], stderr="")
        state["set"].append(cmd[4])
        state["enabled"] = cmd[4]
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    monkeypatch.setattr(ext.subprocess, "run", fake_run)
    monkeypatch.setattr(ext.shutil, "which", lambda t: "/usr/bin/gsettings")
    return state


def test_install_writes_files_and_enables_once(tmp_path, monkeypatch, gsettings):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    assert not ext.files_current() and not ext.is_enabled()
    ext.install()
    d = tmp_path / "gnome-shell" / "extensions" / ext.UUID
    assert (d / "extension.js").read_text() == ext.EXTENSION_JS
    assert ext.files_current() and ext.is_enabled()
    assert gsettings["set"] == [f"['ubuntu-dock@ubuntu.com', '{ext.UUID}']"]
    ext.install()  # already enabled: the list is not written again
    assert len(gsettings["set"]) == 1


def test_gnome_backend_uses_the_extension(monkeypatch):
    monkeypatch.setattr(gnome_wayland.shutil, "which", lambda tool: f"/usr/bin/{tool}")
    window = ext.ActiveWindow("org.gnome.Ptyxis", "", "org.gnome.Ptyxis.desktop", "~")
    monkeypatch.setattr(ext, "shell_active_window", lambda: window)
    inj = gnome_wayland.GnomeWaylandInjector(keyboard=object())
    assert inj.active_window() is window
    from jarvis_stt.desktop import resolve_paste_keys

    assert resolve_paste_keys("auto", inj, terminal_apps=["ptyxis"]) == "ctrl+shift+v"
    assert resolve_paste_keys("auto", inj, terminal_apps=["kitty"]) == "ctrl+v"


def test_no_extension_falls_back_to_ctrl_v(monkeypatch, capsys):
    monkeypatch.setattr(gnome_wayland.shutil, "which", lambda tool: f"/usr/bin/{tool}")

    def missing():
        raise RuntimeError("the jarvis-stt GNOME Shell extension does not answer")

    monkeypatch.setattr(ext, "shell_active_window", missing)
    from jarvis_stt.desktop import resolve_paste_keys

    inj = gnome_wayland.GnomeWaylandInjector(keyboard=object())
    assert resolve_paste_keys("auto", inj, terminal_apps=["ptyxis"]) == "ctrl+v"
    assert "does not answer" in capsys.readouterr().err
