"""KDE Plasma on Wayland: clipboard through Klipper's D-Bus API, Ctrl+V through a virtual keyboard
on /dev/uinput (python-evdev).

Keys are sent as keycodes, so the keyboard layout does not matter for Ctrl+V, and the text itself
never goes through key events (accents like ç, ã survive). Needs write access to /dev/uinput:
on Arch with systemd-logind the active user may already have an ACL; otherwise add the user to the
``input`` group or install a udev rule (``KERNEL=="uinput", GROUP="input", MODE="0660"``).
"""

import subprocess
import time

from jarvis_stt.desktop.base import TextInjector, UnsupportedDesktop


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
            self.ui = UInput({ecodes.EV_KEY: [ecodes.KEY_LEFTCTRL, ecodes.KEY_LEFTSHIFT, ecodes.KEY_V]},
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

    def send_paste(self, terminal: bool = False) -> None:
        e = self.e
        if terminal:
            self._combo(e.KEY_LEFTCTRL, e.KEY_LEFTSHIFT, e.KEY_V)
        else:
            self._combo(e.KEY_LEFTCTRL, e.KEY_V)

    def close(self) -> None:
        self.ui.close()
