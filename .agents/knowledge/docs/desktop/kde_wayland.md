# KdeWaylandInjector (`jarvis_stt/desktop/kde_wayland.py`)

This file implements clipboard interaction and active window detection specifically for KDE Plasma running on Wayland, utilizing Klipper's D-Bus API and virtual keyboard injection.

## Look here to
- How do I get the currently focused window on KDE Wayland?
- Where is the logic for reading/writing the clipboard using Klipper?
- How do I inject a paste action (Ctrl+V) on KDE Wayland?
- What is the process for finding the correct `qdbus` executable?

## Not here
- General desktop abstraction: handled by [desktop/base.md](/desktop/base.md).
- Virtual keyboard implementation: detailed in [desktop/uinput.md](/desktop/uinput.md).
- Core application entry points: found in [cli.md](/cli.md).

## How it works
### Getting the active window
1. `kwin_active_window` connects to the SESSION D-Bus bus.
2. It dynamically loads a JavaScript script via KWin's D-Bus API (`org.kde.KWin`) to query the active window information.
3. The script runs, and the result is received via a filtered queue.
4. The script is unloaded, and the window details are parsed into an `ActiveWindow` object.

### Clipboard interaction
1. `get_clipboard` executes `qdbus` to call `org.kde.klipper`'s `getClipboardContents` method.
2. `set_clipboard` executes `qdbus` to call `org.kde.klipper`'s `setClipboardContents` method.

### Sending paste command
1. `send_paste` delegates the action to the `VirtualKeyboard` instance, calling `self.keyboard.send_paste(keys)`.

## Changing it
### Changing the window detection mechanism
1. Modify the `_WINDOW_SCRIPT` string to alter the D-Bus query parameters sent to KWin.
2. Update the `kwin_active_window` function if the expected D-Bus response structure changes.

### Changing the clipboard service
1. Modify the command arguments passed to `subprocess.run` in `get_clipboard` and `set_clipboard` to target a different clipboard service or method.
2. Ensure the `qdbus` detection logic in `_qdbus` supports the new executable if necessary.

## Contracts & pitfalls
- The active window detection relies on a specific KWin D-Bus scripting API structure; changes to KWin may break `kwin_active_window`.
- Clipboard operations depend on `qdbus` successfully finding and executing the correct KDE D-Bus tools.
- The `kwin_active_window` function assumes the window information returned by the script can be mapped to `ActiveWindow` fields (app_class, name, desktop_file).
- The `VirtualKeyboard` instance must be properly initialized and closed via `close()` to prevent resource leaks.

## Configuration
No configuration.
