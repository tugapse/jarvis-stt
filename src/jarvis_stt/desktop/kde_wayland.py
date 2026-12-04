"""KDE Plasma on Wayland: clipboard through Klipper's D-Bus API, Ctrl+V through a virtual keyboard
on /dev/uinput (python-evdev).

Keys are sent as keycodes, so the keyboard layout does not matter for Ctrl+V, and the text itself
never goes through key events (accents like ç, ã survive). Needs write access to /dev/uinput:
on Arch with systemd-logind the active user may already have an ACL; otherwise add the user to the
``input`` group or install a udev rule (``KERNEL=="uinput", GROUP="input", MODE="0660"``).

The focused window (for paste_keys=auto) comes from a one-line KWin script, loaded through KWin's
D-Bus scripting API, that calls back into this process over the session bus (jeepney) with the
window's class. Wayland gives clients no other way to see it. A round trip takes a few ms.
"""

import os
import subprocess
import tempfile
import time

from jarvis_stt.desktop.base import ActiveWindow, TextInjector, UnsupportedDesktop

_WINDOW_IFACE = "org.jarvis_stt.Window"
_WINDOW_SCRIPT = """const w = workspace.activeWindow || workspace.activeClient;
callDBus("%s", "/jarvis_stt", "%s", "active",
         w ? String(w.resourceClass || "") : "", w ? String(w.resourceName || "") : "",
         w ? String(w.desktopFileName || "") : "", w ? String(w.caption || "") : "");
"""


def kwin_active_window(timeout: float = 1.0) -> ActiveWindow | None:
    """Asks KWin for the focused window; None without one (desktop focused) or on failure."""
    from jeepney import DBusAddress, new_method_call, new_method_return
    from jeepney.bus_messages import MatchRule
    from jeepney.io.blocking import open_dbus_connection

    scripting = DBusAddress("/Scripting", bus_name="org.kde.KWin", interface="org.kde.kwin.Scripting")
    plugin = f"jarvis-stt-window-{os.getpid()}"
    with open_dbus_connection(bus="SESSION") as conn:
        fd, path = tempfile.mkstemp(prefix="jarvis-stt-", suffix=".js")
        try:
            with os.fdopen(fd, "w") as f:
                f.write(_WINDOW_SCRIPT % (conn.unique_name, _WINDOW_IFACE))
            with conn.filter(MatchRule(type="method_call", interface=_WINDOW_IFACE)) as queue:
                reply = conn.send_and_get_reply(new_method_call(scripting, "loadScript", "ss", (path, plugin)),
                                                timeout=timeout)
                script_id = reply.body[0]
                if script_id < 0:
                    raise RuntimeError("KWin refused the script")
                try:
                    script = DBusAddress(f"/Scripting/Script{script_id}", bus_name="org.kde.KWin",
                                         interface="org.kde.kwin.Script")
                    conn.send_and_get_reply(new_method_call(script, "run"), timeout=timeout)
                    msg = conn.recv_until_filtered(queue, timeout=timeout)
                    conn.send(new_method_return(msg))
                finally:
                    conn.send_and_get_reply(new_method_call(scripting, "unloadScript", "s", (plugin,)),
                                            timeout=timeout)
        finally:
            os.remove(path)
    window = ActiveWindow(*(str(v) for v in msg.body[:4]))
    return window if (window.app_class or window.name or window.desktop_file) else None


def _qdbus() -> str:
    import shutil

    for name in ("qdbus6", "qdbus", "qdbus-qt6"):
        if shutil.which(name):
            return name
    raise UnsupportedDesktop("qdbus not found (KDE's qt6-tools / qdbus6)")


class KdeWaylandInjector(TextInjector):
    name = "kde-wayland (klipper + uinput)"

    def __init__(self, settle_s: float = 0.4):
        try:
            from evdev import UInput, ecodes
        except ImportError as exc:
            raise UnsupportedDesktop("python-evdev is not installed") from exc
        self.qdbus = _qdbus()
        self.e = ecodes
        try:
            self.ui = UInput({ecodes.EV_KEY: [ecodes.KEY_LEFTCTRL, ecodes.KEY_LEFTSHIFT, ecodes.KEY_V,
                                              ecodes.KEY_INSERT]},
                             name="jarvis-stt-keyboard")
        except (OSError, PermissionError) as exc:
            raise UnsupportedDesktop(f"cannot open /dev/uinput ({exc}); see jarvis_stt.desktop.kde_wayland") from exc
        time.sleep(settle_s)  # the compositor needs a moment to pick up the new device

    def get_clipboard(self) -> str | None:
        out = subprocess.run([self.qdbus, "org.kde.klipper", "/klipper", "getClipboardContents"],
                             capture_output=True, text=True)
        return out.stdout.removesuffix("\n") if out.returncode == 0 else None

    def set_clipboard(self, text: str) -> None:
        subprocess.run([self.qdbus, "org.kde.klipper", "/klipper", "setClipboardContents", text], check=True)

    def _combo(self, *keys: int) -> None:
        for key in keys:
            self.ui.write(self.e.EV_KEY, key, 1)
            self.ui.syn()
            time.sleep(0.01)
        for key in reversed(keys):
            self.ui.write(self.e.EV_KEY, key, 0)
            self.ui.syn()
            time.sleep(0.01)

    def send_paste(self, keys: str = "ctrl+v") -> None:
        e = self.e
        combos = {
            "ctrl+v": (e.KEY_LEFTCTRL, e.KEY_V),
            "ctrl+shift+v": (e.KEY_LEFTCTRL, e.KEY_LEFTSHIFT, e.KEY_V),
            "shift+insert": (e.KEY_LEFTSHIFT, e.KEY_INSERT),
        }
        if keys not in combos:
            raise ValueError(f"unknown paste keys {keys!r}")
        self._combo(*combos[keys])

    def active_window(self) -> ActiveWindow | None:
        return kwin_active_window()

    def close(self) -> None:
        self.ui.close()
