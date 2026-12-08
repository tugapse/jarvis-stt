"""jarvis-stt's own GNOME Shell extension: tells jarvis-stt which window has the focus.

GNOME on Wayland gives clients no way to see the focused window (``Shell.Eval`` is disabled since
GNOME 41), so paste_keys=auto cannot spot a terminal. This tiny extension, written and enabled by
``jarvis-stt setup paste``, exports one method on GNOME Shell's own bus connection; jarvis-stt calls
it on ``org.gnome.Shell``, a name only GNOME Shell can own. GNOME on Wayland loads a newly installed
extension at the next login.
"""

import os
import shutil
import subprocess
from pathlib import Path

from jarvis_stt.desktop.base import ActiveWindow

UUID = "jarvis-stt@tugapse.github.io"
SHELL = "org.gnome.Shell"
PATH = "/io/github/tugapse/JarvisStt"
IFACE = "io.github.tugapse.JarvisStt.Window"

METADATA = """{
  "uuid": "%s",
  "name": "jarvis-stt active window",
  "description": "Tells jarvis-stt which window has the focus, so dictation pastes with Ctrl+Shift+V in terminals on GNOME under Wayland. Installed by jarvis-stt setup paste.",
  "shell-version": ["45", "46", "47", "48", "49", "50"],
  "url": "https://github.com/tugapse/jarvis-stt"
}
""" % UUID

EXTENSION_JS = """// Installed by jarvis-stt: answers which window has the focus over D-Bus.
//
// GNOME on Wayland does not let apps see the focused window, so this extension exports
// one method on GNOME Shell's own bus connection. jarvis-stt calls it on org.gnome.Shell,
// which only GNOME Shell can own.

import Gio from 'gi://Gio';
import Shell from 'gi://Shell';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';

const PATH = '%s';
const IFACE = `
<node>
  <interface name="%s">
    <method name="ActiveWindow">
      <arg type="s" direction="out" name="wm_class"/>
      <arg type="s" direction="out" name="wm_class_instance"/>
      <arg type="s" direction="out" name="app_id"/>
      <arg type="s" direction="out" name="title"/>
    </method>
  </interface>
</node>`;

export default class JarvisSttExtension extends Extension {
    enable() {
        this._dbus = Gio.DBusExportedObject.wrapJSObject(IFACE, this);
        this._dbus.export(Gio.DBus.session, PATH);
    }

    disable() {
        this._dbus?.unexport();
        this._dbus = null;
    }

    ActiveWindow() {
        const w = global.display.focus_window;
        if (!w)
            return ['', '', '', ''];
        const app = Shell.WindowTracker.get_default().get_window_app(w);
        const appId = app?.get_id() ?? w.get_gtk_application_id() ?? '';
        return [w.get_wm_class() ?? '', w.get_wm_class_instance() ?? '', appId, w.get_title() ?? ''];
    }
}
""" % (PATH, IFACE)

FILES = {"metadata.json": METADATA, "extension.js": EXTENSION_JS}


def shell_active_window(timeout: float = 1.0) -> ActiveWindow | None:
    """Asks the extension for the focused window; None without one. Raises when the extension
    does not answer (not installed, not enabled, or not loaded yet)."""
    from jeepney import DBusAddress, DBusErrorResponse, new_method_call
    from jeepney.io.blocking import open_dbus_connection
    from jeepney.wrappers import unwrap_msg

    addr = DBusAddress(PATH, bus_name=SHELL, interface=IFACE)
    with open_dbus_connection(bus="SESSION") as conn:
        reply = conn.send_and_get_reply(new_method_call(addr, "ActiveWindow"), timeout=timeout)
    try:
        body = unwrap_msg(reply)
    except DBusErrorResponse as exc:
        raise RuntimeError(f"the jarvis-stt GNOME Shell extension does not answer ({exc.name}): "
                           "run jarvis-stt setup paste, then log out and in") from None
    wm_class, instance, app_id, title = (str(v) for v in body[:4])
    window = ActiveWindow(wm_class, instance, app_id, title)
    return window if (window.app_class or window.name or window.desktop_file) else None


def extension_dir() -> Path:
    data = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    return data / "gnome-shell" / "extensions" / UUID


def files_current() -> bool:
    d = extension_dir()
    try:
        return all((d / name).read_text() == content for name, content in FILES.items())
    except OSError:
        return False


def _gsettings(*args: str) -> str:
    out = subprocess.run(["gsettings", *args], capture_output=True, text=True, timeout=5)
    if out.returncode != 0:
        raise RuntimeError(f"gsettings {' '.join(args)}: {out.stderr.strip()}")
    return out.stdout


def parse_strv(text: str) -> list[str]:
    """A GVariant string array as gsettings prints it: ``['a', 'b']`` or ``@as []``."""
    return text.split("'")[1::2]


def format_strv(items: list[str]) -> str:
    return "[" + ", ".join(f"'{i}'" for i in items) + "]"


def is_enabled() -> bool:
    if not shutil.which("gsettings"):
        return False
    try:
        return UUID in parse_strv(_gsettings("get", "org.gnome.shell", "enabled-extensions"))
    except (RuntimeError, subprocess.TimeoutExpired):
        return False


def user_extensions_disabled() -> bool:
    try:
        return _gsettings("get", "org.gnome.shell", "disable-user-extensions").strip() == "true"
    except (RuntimeError, OSError, subprocess.TimeoutExpired):
        return False


def install() -> None:
    """Writes the extension files and adds the extension to GNOME's enabled extensions."""
    d = extension_dir()
    d.mkdir(parents=True, exist_ok=True)
    for name, content in FILES.items():
        (d / name).write_text(content)
    enabled = parse_strv(_gsettings("get", "org.gnome.shell", "enabled-extensions"))
    if UUID not in enabled:
        _gsettings("set", "org.gnome.shell", "enabled-extensions", format_strv(enabled + [UUID]))
