# jarvis_stt/desktop/__init__.py

This file is responsible for detecting the current operating system and desktop environment, and providing the mechanism to retrieve the correct text injection backend for that environment.

## Look here to
- How do I determine if the current system is running KDE Plasma on Wayland?
- Where is the logic to select the correct `TextInjector` based on OS and session?
- How can I force a specific desktop environment for testing injection?
- What are the fallback keys used for pasting if the active window cannot be determined?

## Not here
- The specific implementation details of KDE Wayland injection: see [desktop/kde_wayland.md](/jarvis_stt/desktop/kde_wayland.md).
- The specific implementation details of GNOME Wayland injection: see [desktop/gnome_wayland.md](/jarvis_stt/desktop/gnome_wayland.md).
- The definition of the `ActiveWindow` interface: see [desktop/base.md](/jarvis_stt/desktop/base.md).
- Global application settings like `paste_keys`: see [settings.md](/jarvis_stt/settings.md).

## How it works
### Detecting the Desktop Environment
1. `detect()` is called to determine the current environment.
2. If `sys.platform` is "win32" or "darwin", a basic `Desktop` object is returned immediately.
3. If `sys.platform` starts with "linux", it checks `XDG_SESSION_TYPE` or environment variables (`WAYLAND_DISPLAY`, `DISPLAY`) to determine the session.
4. It parses `XDG_CURRENT_DESKTOP` to find known desktops ("KDE", "GNOME") and constructs the `Desktop` object.
5. If none of the above match, a generic `Desktop("other", "", "")` is returned.

### Retrieving the TextInjector
1. `get_injector()` is called, optionally accepting a pre-detected `Desktop`.
2. If no `Desktop` is provided, `detect()` is called internally.
3. It checks if the environment matches "linux" + "wayland" + "KDE"; if so, it instantiates and returns `KdeWaylandInjector` from [desktop/kde_wayland.md](/jarvis_stt/desktop/kde_wayland.md).
4. It checks if the environment matches "linux" + "wayland" + "GNOME"; if so, it instantiates and returns `GnomeWaylandInjector` from [desktop/gnome_wayland.md](/jarvis_stt/desktop/gnome_wayland.md).
5. If no match is found, it raises `UnsupportedDesktop`.

### Resolving Paste Keys
1. `resolve_paste_keys()` is called, defaulting to the value from `settings.get("paste_keys")` if `mode` is None.
2. If `mode` is not "auto", the configured `mode` is returned.
3. If `mode` is "auto", it attempts to get the active window via `injector.active_window()`.
4. If getting the active window fails, it prints an error to `sys.stderr` and defaults to "ctrl+v".
5. If a window is successfully retrieved, it checks if the window belongs to any application listed in `settings.get("terminal_apps")` using `is_terminal()`.
6. It returns "ctrl+shift+v" if it is a terminal app, otherwise it returns "ctrl+v".

## Changing it
### Adding support for X11 injection
1. Implement a new backend class (e.g., `X11Injector`) inheriting from `TextInjector` in a new file.
2. Update `detect()` to recognize X11 sessions if necessary, or rely on the existing session detection logic.
3. Modify `get_injector()` to include a new conditional block checking for `desktop.os == "linux"` and `desktop.session == "x11"` to return the new injector instance.

### Changing the default paste key behavior
1. Modify `resolve_paste_keys()` to change the default value used when `mode` is None, potentially reading a new setting from [settings.md](/jarvis_stt/settings.md).
2. Update the logic within `resolve_paste_keys()` to change the fallback key from "ctrl+v" to a new default if window detection fails.

## Contracts & pitfalls
- `detect()` relies on specific environment variables (`XDG_SESSION_TYPE`, `WAYLAND_DISPLAY`, `DISPLAY`, `XDG_CURRENT_DESKTOP`) being present and correctly formatted for Linux detection.
- `get_injector()` strictly requires the environment to match one of the hardcoded supported combinations (KDE/Wayland or GNOME/Wayland) or it raises `UnsupportedDesktop`.
- `resolve_paste_keys()` assumes that if `injector.active_window()` fails, defaulting to "ctrl+v" is the desired safe fallback.
- The `is_terminal()` function relies on `window.ids()` returning a list of application identifiers that match the strings in `settings.get("terminal_apps")`.

## Configuration
No configuration.
