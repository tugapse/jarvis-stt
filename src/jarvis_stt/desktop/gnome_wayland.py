"""GNOME on Wayland (Ubuntu's default session): clipboard through wl-clipboard (``wl-copy`` /
``wl-paste``), Ctrl+V through the virtual keyboard on /dev/uinput (:mod:`jarvis_stt.desktop.uinput`).

GNOME gives Wayland clients no way to see the focused window (``Shell.Eval`` is disabled since
GNOME 41): ``active_window()`` asks jarvis-stt's own GNOME Shell extension
(:mod:`jarvis_stt.desktop.gnome_extension`, installed by ``jarvis-stt setup paste``). Without it,
paste_keys=auto falls back to Ctrl+V; set ``paste-keys`` in the config, or pass ``--terminal``.
"""

import shutil
import subprocess

from jarvis_stt.desktop.base import ActiveWindow, TextInjector, UnsupportedDesktop
from jarvis_stt.desktop.uinput import VirtualKeyboard


def _require(tool: str) -> str:
    path = shutil.which(tool)
    if not path:
        raise UnsupportedDesktop(f"{tool} not found: run jarvis-stt setup paste (or install wl-clipboard)")
    return path


class GnomeWaylandInjector(TextInjector):
    name = "gnome-wayland (wl-clipboard + uinput)"

    def __init__(self, settle_s: float = 0.4, keyboard: VirtualKeyboard | None = None):
        self.wl_copy = _require("wl-copy")
        self.wl_paste = _require("wl-paste")
        self.keyboard = keyboard or VirtualKeyboard(settle_s)

    def get_clipboard(self) -> str | None:
        # --type text: only text targets; non-zero when the clipboard is empty or holds no text
        # the app that owns the clipboard can fail to answer: then there is nothing to restore
        try:
            out = subprocess.run([self.wl_paste, "--no-newline", "--type", "text"], capture_output=True, timeout=2)
        except subprocess.TimeoutExpired:
            return None
        if out.returncode != 0:
            return None
        return out.stdout.decode("utf-8", errors="replace")

    def set_clipboard(self, text: str) -> None:
        # wl-copy forks a child that serves the clipboard; do not capture its output, or the call
        # would wait for that child to exit
        subprocess.run([self.wl_copy, "--type", "text/plain;charset=utf-8"], input=text.encode("utf-8"),
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True, timeout=5)

    def send_paste(self, keys: str = "ctrl+v") -> None:
        self.keyboard.send_paste(keys)

    def active_window(self) -> ActiveWindow | None:
        from jarvis_stt.desktop.gnome_extension import shell_active_window

        return shell_active_window()

    def close(self) -> None:
        self.keyboard.close()
