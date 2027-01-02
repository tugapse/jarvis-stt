# GnomeWaylandInjector (`jarvis_stt/desktop/gnome_wayland.py`)

This file implements text injection for GNOME environments running on Wayland, utilizing `wl-clipboard` for clipboard operations and `VirtualKeyboard` for simulating paste events.

## Look here to
- How do I get the clipboard content using `wl-paste` in this Wayland setup?
- Where is the logic to inject text into the clipboard using `wl-copy`?
- How is the `VirtualKeyboard` initialized and used to simulate Ctrl+V?
- What happens if `wl-copy` or `wl-paste` commands are not found on the system?

## Not here
- General desktop injection logic: handled by the base class ([desktop/base.md](/desktop/base.md)).
- Command-line argument parsing: handled by [cli.md](/cli.md).
- Global configuration settings: managed in [config.md](/config.md).

## How it works
### Initializing GnomeWaylandInjector
1. `GnomeWaylandInjector.__init__` calls `_require("wl-copy")` and `_require("wl-paste")` to locate the necessary executables.
2. It initializes `self.keyboard` either with a provided `VirtualKeyboard` instance or by creating a new one using `VirtualKeyboard(settle_s)`.

### Getting Clipboard Content
1. `get_clipboard` executes `subprocess.run([self.wl_paste, "--no-newline", "--type", "text"], ...)` to read the clipboard.
2. It handles `subprocess.TimeoutExpired` by returning `None`.
3. If the return code is non-zero, it returns `None`.
4. Otherwise, it decodes and returns the standard output.

### Setting Clipboard Content
1. `set_clipboard` executes `subprocess.run([self.wl_copy, "--type", "text/plain;charset=utf-8"], ...)` passing the text via `input`.
2. It ensures `stdout` and `stderr` are suppressed and the call succeeds (`check=True`).

### Sending Paste Event
1. `send_paste` delegates the action to `self.keyboard.send_paste(keys)`, using the default `"ctrl+v"` if no keys are provided.

## Changing it
### Changing the clipboard retrieval timeout
1. Modify the `timeout=2` argument within `get_clipboard`'s `subprocess.run` call.

### Changing the default paste key combination
1. Modify the default argument in `send_paste(self, keys: str = "ctrl+v")` to change the default key sequence sent to `VirtualKeyboard`.

## Contracts & pitfalls
- The system must have `wl-clipboard` installed and accessible in the system PATH for `_require` to succeed.
- If `wl-paste` times out, `get_clipboard` returns `None`, which downstream logic must handle as an empty clipboard.
- `set_clipboard` relies on `wl-copy` succeeding; failure will raise an exception due to `check=True`.
- The behavior of `active_window()` returning `None` in GNOME/Wayland causes `paste_keys=auto` to fall back to Ctrl+V, as noted in the file's docstring.

## Configuration
No configuration.
