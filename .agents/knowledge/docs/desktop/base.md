# JarvisStt/Desktop/Base.py

This file defines the abstract interface for desktop interaction, including structures to identify active windows and a base class for injecting text into focused applications.

## Look here to
- How do I identify the active window by its class, name, or desktop file?
- What is the contract for a concrete implementation of `TextInjector`?
- How should I handle the lifecycle (setup/teardown) of a text injection mechanism?
- Where is the logic for automatically restoring the clipboard after pasting?

## Not here
- The main entry point for desktop operations is likely in `desktop/__init__.md`.
- Command-line argument parsing is handled in `cli.md`.

## How it works
### Text Injection Flow
1. The user calls `paste_text(text, keys, restore_clipboard)` on an instance of `TextInjector`.
2. If `restore_clipboard` is true, `self.get_clipboard()` is called to save the `previous` clipboard content.
3. `self.set_clipboard(text)` is called to place the new text onto the clipboard.
4. A short delay (`time.sleep(0.05)`) occurs.
5. `self.send_paste(keys)` is called to trigger the paste action in the focused window.
6. A longer delay (`time.sleep(0.3)`) allows the application time to process the clipboard change.
7. If `previous` was saved, `self.set_clipboard(previous)` restores the original content.
8. Context management (`__enter__`/`__exit__`) ensures `self.close()` is called upon exiting the context.

## Changing it
### Modifying Paste Timing
1. Adjust the `time.sleep(0.05)` delay within `paste_text` if the application requires faster clipboard updates.
2. Adjust the `time.sleep(0.3)` delay within `paste_text` if the target application is slow to read the clipboard.

### Changing Clipboard Restoration Behavior
1. Modify the `paste_text` signature or logic to change the default behavior of `restore_clipboard`.
2. If the default behavior needs to change, ensure the calling code respects the `restore_clipboard` parameter.

## Contracts & pitfalls
- Implementations of `TextInjector` must correctly implement `get_clipboard`, `set_clipboard`, and `send_paste`.
- The `paste_text` method relies on specific timing delays (`0.05s` and `0.3s`); changing these without testing may break functionality.
- `ActiveWindow.ids()` relies on stripping `.desktop` and using `rsplit(".", 1)` to generate identifiers; this logic must be respected when matching windows.
- The `TextInjector` should be created once and reused due to potential delays in virtual input device recognition.

## Configuration
No configuration.
