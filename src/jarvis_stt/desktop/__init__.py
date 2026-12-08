"""Putting text into the active window, per OS and desktop.

Each backend implements :class:`TextInjector`. ``detect()`` describes the current desktop and
``get_injector()`` returns the backend for it, or raises :class:`UnsupportedDesktop` with what is
planned for that desktop.

Backends:
- KDE Plasma on Wayland: :mod:`jarvis_stt.desktop.kde_wayland` (Klipper D-Bus + uinput Ctrl+V).
- GNOME on Wayland (Ubuntu's default): :mod:`jarvis_stt.desktop.gnome_wayland` (wl-clipboard +
  uinput Ctrl+V; focused window from jarvis-stt's own GNOME Shell extension,
  :mod:`jarvis_stt.desktop.gnome_extension`).
- Planned: X11 (Ubuntu on Xorg: xclip/xdotool), Windows (clipboard API + SendInput), macOS
  (NSPasteboard + CGEvent).
"""

import os
import sys
from dataclasses import dataclass

from jarvis_stt.desktop.base import ActiveWindow, TextInjector, UnsupportedDesktop

__all__ = ["ActiveWindow", "Desktop", "TextInjector", "UnsupportedDesktop", "detect", "get_injector",
           "resolve_paste_keys"]


KNOWN_DESKTOPS = ("KDE", "GNOME")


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
        # a colon-separated list, most specific first (Ubuntu: "ubuntu:GNOME"): prefer a known desktop
        parts = [p for p in os.environ.get("XDG_CURRENT_DESKTOP", "").split(":") if p]
        known = [p for p in parts if p.upper() in KNOWN_DESKTOPS]
        desktop = (known or parts or [""])[0]
        return Desktop("linux", session, desktop)
    return Desktop("other", "", "")


def get_injector(desktop: Desktop | None = None) -> TextInjector:
    desktop = desktop or detect()
    if desktop.os == "linux" and desktop.session == "wayland" and desktop.desktop.upper() == "KDE":
        from jarvis_stt.desktop.kde_wayland import KdeWaylandInjector

        return KdeWaylandInjector()
    if desktop.os == "linux" and desktop.session == "wayland" and desktop.desktop.upper() == "GNOME":
        from jarvis_stt.desktop.gnome_wayland import GnomeWaylandInjector

        return GnomeWaylandInjector()
    raise UnsupportedDesktop(f"no text injection for {desktop} yet (supported: linux / wayland / KDE, GNOME)")


def is_terminal(window: ActiveWindow, terminal_apps: list[str]) -> bool:
    ids = window.ids()
    return any(app.strip().lower() in ids for app in terminal_apps)


def resolve_paste_keys(mode: str | None, injector: TextInjector, terminal_apps: list[str] | None = None,
                       window: ActiveWindow | None = None) -> str:
    """The keys to press for ``mode`` (None = the configured paste_keys). ``auto``: Ctrl+Shift+V
    when the focused window is one of ``terminal_apps`` (default: the configured list), else
    Ctrl+V (also when the desktop cannot tell the focused window)."""
    from jarvis_stt import settings

    mode = mode or settings.get("paste_keys")
    if mode != "auto":
        return mode
    if window is None:
        try:
            window = injector.active_window()
        except Exception as exc:  # never fail a paste because of the detection
            print(f"jarvis-stt: cannot read the active window ({exc}); pasting with Ctrl+V", file=sys.stderr)
            window = None
    if window is None:
        return "ctrl+v"
    apps = terminal_apps if terminal_apps is not None else settings.get("terminal_apps")
    return "ctrl+shift+v" if is_terminal(window, apps) else "ctrl+v"
