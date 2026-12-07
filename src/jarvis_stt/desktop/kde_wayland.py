"""KDE Plasma on Wayland: clipboard through Klipper's D-Bus API, Ctrl+V through the virtual keyboard
on /dev/uinput (:mod:`jarvis_stt.desktop.uinput`).

The focused window (for paste_keys=auto) comes from a one-line KWin script, loaded through KWin's
D-Bus scripting API, that calls back into this process over the session bus (jeepney) with the
window's class. Wayland gives clients no other way to see it. A round trip takes a few ms.
"""

import os
import subprocess
import tempfile
from jarvis_stt.desktop.base import ActiveWindow, TextInjector, UnsupportedDesktop
from jarvis_stt.desktop.uinput import VirtualKeyboard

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
        self.qdbus = _qdbus()
        self.keyboard = VirtualKeyboard(settle_s)

    def get_clipboard(self) -> str | None:
        out = subprocess.run([self.qdbus, "org.kde.klipper", "/klipper", "getClipboardContents"],
                             capture_output=True, text=True)
        return out.stdout.removesuffix("\n") if out.returncode == 0 else None

    def set_clipboard(self, text: str) -> None:
        subprocess.run([self.qdbus, "org.kde.klipper", "/klipper", "setClipboardContents", text], check=True)

    def send_paste(self, keys: str = "ctrl+v") -> None:
        self.keyboard.send_paste(keys)

    def active_window(self) -> ActiveWindow | None:
        return kwin_active_window()

    def close(self) -> None:
        self.keyboard.close()
