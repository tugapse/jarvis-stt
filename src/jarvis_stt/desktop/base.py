from abc import ABC, abstractmethod


class UnsupportedDesktop(RuntimeError):
    pass


class TextInjector(ABC):
    """Puts text into the focused window. Create once and reuse (virtual input devices take a
    moment to be picked up), close when done."""

    name = "base"

    @abstractmethod
    def get_clipboard(self) -> str | None: ...

    @abstractmethod
    def set_clipboard(self, text: str) -> None: ...

    @abstractmethod
    def send_paste(self, terminal: bool = False) -> None:
        """Sends the paste shortcut (Ctrl+V, or Ctrl+Shift+V for terminals)."""

    def close(self) -> None:
        pass

    def paste_text(self, text: str, terminal: bool = False, restore_clipboard: bool = True) -> None:
        """Copies ``text``, pastes it into the focused window, then restores the old clipboard."""
        import time

        previous = self.get_clipboard() if restore_clipboard else None
        self.set_clipboard(text)
        time.sleep(0.05)
        self.send_paste(terminal)
        time.sleep(0.3)  # let the app read the clipboard before restoring it
        if previous is not None:
            self.set_clipboard(previous)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
