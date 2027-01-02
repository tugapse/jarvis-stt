# VirtualKeyboard (`jarvis_stt/desktop/uinput.py`)

This file implements a `VirtualKeyboard` class that interacts with `/dev/uinput` to simulate keyboard shortcuts, specifically for pasting content.

## Look here to
- How to configure permissions for `/dev/uinput` to allow this component to run?
- What are the specific key combinations supported for the `send_paste` method?
- How to change the delay applied after device initialization?
- Where is the dependency check for `python-evdev` located?

## Not here
- The definition of `UnsupportedDesktop` is in [desktop/base.md](/desktop/base.md).
- The setup command to configure udev rules is documented in [setup.md](/setup.md).

## How it works
### Initialization Flow
1. The `VirtualKeyboard` constructor attempts to import `UInput` and `ecodes` from `evdev`. If this fails, it raises `UnsupportedDesktop`.
2. It attempts to instantiate `UInput` targeting `/dev/uinput` with specific key codes (Ctrl, Shift, V, Insert). If this fails due to `OSError` or `PermissionError`, it raises `UnsupportedDesktop` detailing the required setup command.
3. `time.sleep(settle_s)` pauses execution to allow the compositor to recognize the new input device.

### Sending a Paste Shortcut
1. `send_paste` takes a string like `"ctrl+v"` and looks up the corresponding keycode tuple in the `combos` dictionary.
2. If the string is unknown, it raises a `ValueError`.
3. It calls `_combo` with the retrieved keycodes.
4. `_combo` iterates through the provided keys, sending them down (value 1) and calling `self.ui.syn()` followed by a 0.01s sleep.
5. It then iterates through the keys in reverse, sending them up (value 0) and calling `self.ui.syn()` followed by a 0.01s sleep.

## Changing it
### Modifying supported paste shortcuts
1. Update the `combos` dictionary within `send_paste` to include new key string mappings.
2. Ensure the new keycodes used in the tuple match the `ecodes` available in the `evdev` library.

### Changing the device initialization delay
1. Modify the `settle_s` argument in the `VirtualKeyboard.__init__` call or its default value.

## Contracts & pitfalls
- Requires write access to `/dev/uinput`, which must be granted via the setup command referenced in `UINPUT_HELP`.
- The `time.sleep(settle_s)` duration is a heuristic; if the compositor is slow, the device might not be recognized.
- The `_combo` method relies on precise timing (0.01s sleeps) between key down and key up events for reliable shortcut registration.
- The `send_paste` method strictly enforces the keys provided must match one of the hardcoded strings in `combos`.

## Configuration
No configuration.
