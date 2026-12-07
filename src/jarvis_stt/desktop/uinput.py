"""A virtual keyboard on /dev/uinput (python-evdev) that presses the paste shortcut.

Keys are sent as keycodes, so the keyboard layout does not matter, and the text itself never goes
through key events (accents like ç, ã survive). Works under any Wayland compositor and on X11.
Needs write access to /dev/uinput: on some distributions systemd-logind gives the active user an
ACL; otherwise install a udev rule (``KERNEL=="uinput", GROUP="input", MODE="0660"``) and add the
user to the ``input`` group.
"""

import time

from jarvis_stt.desktop.base import UnsupportedDesktop

UINPUT_HELP = ('echo \'KERNEL=="uinput", GROUP="input", MODE="0660"\' | sudo tee /etc/udev/rules.d/60-uinput.rules; '
               'sudo usermod -aG input "$USER"; sudo udevadm control --reload && sudo udevadm trigger /dev/uinput; '
               "then log out and in again")


class VirtualKeyboard:
    def __init__(self, settle_s: float = 0.4):
        try:
            from evdev import UInput, ecodes
        except ImportError as exc:
            raise UnsupportedDesktop("python-evdev is not installed") from exc
        self.e = ecodes
        try:
            self.ui = UInput({ecodes.EV_KEY: [ecodes.KEY_LEFTCTRL, ecodes.KEY_LEFTSHIFT, ecodes.KEY_V,
                                              ecodes.KEY_INSERT]},
                             name="jarvis-stt-keyboard")
        except (OSError, PermissionError) as exc:
            raise UnsupportedDesktop(f"cannot open /dev/uinput ({exc}); to allow it: {UINPUT_HELP}") from exc
        time.sleep(settle_s)  # the compositor needs a moment to pick up the new device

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

    def close(self) -> None:
        self.ui.close()
