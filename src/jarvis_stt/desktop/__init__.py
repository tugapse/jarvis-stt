"""Putting text into the active window, per OS and desktop.

Each backend implements :class:`TextInjector`. ``detect()`` describes the current desktop and
``get_injector()`` returns the backend for it, or raises :class:`UnsupportedDesktop` with what is
planned for that desktop.

Backends:
- KDE Plasma on Wayland: :mod:`jarvis_stt.desktop.kde_wayland` (Klipper D-Bus + uinput Ctrl+V).
- Planned: X11 (Ubuntu on Xorg: xclip/xdotool), GNOME on Wayland (Ubuntu default: wl-copy +
  uinput), Windows (clipboard API + SendInput), macOS (NSPasteboard + CGEvent).
"""

import os
import sys
from dataclasses import dataclass

from jarvis_stt.desktop.base import TextInjector, UnsupportedDesktop

__all__ = ["Desktop", "TextInjector", "UnsupportedDesktop", "detect", "get_injector"]


@dataclass
class Desktop:
    os: str  # linux, windows, macos, other
    session: str  # wayland, x11, "" (not Linux or unknown)
    desktop: str  # KDE, GNOME, … ("" if unknown)

    def __str__(self) -> str:
        return " / ".join(part for part in (self.os, self.session, self.desktop) if part)


def detect() -> Desktop:
    if sys.platform == "win32":
        return Desktop("windows", "", "")
    if sys.platform == "darwin":
        return Desktop("macos", "", "")
    if sys.platform.startswith("linux"):
        session = os.environ.get("XDG_SESSION_TYPE", "").lower()
        if not session:
            session = "wayland" if os.environ.get("WAYLAND_DISPLAY") else ("x11" if os.environ.get("DISPLAY") else "")
        desktop = os.environ.get("XDG_CURRENT_DESKTOP", "").split(":")[0]
        return Desktop("linux", session, desktop)
    return Desktop("other", "", "")


def get_injector(desktop: Desktop | None = None) -> TextInjector:
    desktop = desktop or detect()
    if desktop.os == "linux" and desktop.session == "wayland" and desktop.desktop.upper() == "KDE":
        from jarvis_stt.desktop.kde_wayland import KdeWaylandInjector

        return KdeWaylandInjector()
    raise UnsupportedDesktop(f"no text injection for {desktop} yet (supported: linux / wayland / KDE)")
