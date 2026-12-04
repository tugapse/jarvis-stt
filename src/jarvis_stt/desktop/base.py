from abc import ABC, abstractmethod
from dataclasses import dataclass


class UnsupportedDesktop(RuntimeError):
    pass


@dataclass
class ActiveWindow:
    app_class: str = ""  # window class / app id (org.kde.konsole, firefox…)
    name: str = ""  # resource name (konsole)
    desktop_file: str = ""  # desktop file name (org.kde.konsole, code…)
    title: str = ""

    def ids(self) -> set[str]:
        """Lower-case names to match against terminal_apps, with the last dotted part of each."""
        out = set()
        for value in (self.app_class, self.name, self.desktop_file):
            value = value.strip().lower().removesuffix(".desktop")
            if value:
                out.add(value)
                out.add(value.rsplit(".", 1)[-1])
        return out


class TextInjector(ABC):
    """Puts text into the focused window. Create once and reuse (virtual input devices take a
    moment to be picked up), close when done."""

    name = "base"

    @abstractmethod
    def get_clipboard(self) -> str | None: ...

    @abstractmethod
    def set_clipboard(self, text: str) -> None: ...

    @abstractmethod
    def send_paste(self, keys: str = "ctrl+v") -> None:
        """Presses the paste shortcut: ``ctrl+v``, ``ctrl+shift+v`` (terminals) or ``shift+insert``."""

    def active_window(self) -> ActiveWindow | None:
        """The focused window, or None when this desktop cannot tell."""
        return None

    def close(self) -> None:
        pass

    def paste_text(self, text: str, keys: str = "ctrl+v", restore_clipboard: bool = True) -> None:
        """Copies ``text``, pastes it into the focused window, then restores the old clipboard."""
        import time

        previous = self.get_clipboard() if restore_clipboard else None
        self.set_clipboard(text)
        time.sleep(0.05)
        self.send_paste(keys)
        time.sleep(0.3)  # let the app read the clipboard before restoring it
        if previous is not None:
            self.set_clipboard(previous)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
