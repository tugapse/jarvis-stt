# jarvis_stt/settings.py (`settings.py`)

This file manages the persistent, per-machine configuration settings for jarvis-stt, defining defaults, paths, and providing functions to load, save, and manipulate the configuration file.

## Look here to
- Where is the jarvis-stt configuration file located for my OS?
- How do I programmatically load or save the configuration settings?
- How can I ensure the configuration file is created with defaults on first run?
- What are the valid options for `paste_keys`?
- How do I programmatically reset the configuration file to all defaults?

## Not here
- The primary command-line interface logic for running configuration commands is in [cli.md](/cli.md).
- The logic for determining the active window and resolving paste keys is in [desktop/__init__.md](/desktop/__init__.md).
- The core application logic that uses these settings is in [dictate.md](/dictate.md).

## How it works
### Loading configuration values
1. `load()` is called, which determines the configuration file path using `config_path()`.
2. `_parse_toml()` reads the file content, handling both `tomllib` and `tomli` imports.
3. If `FileNotFoundError` occurs, an empty dictionary `{}` is returned.
4. If parsing succeeds, it iterates over the TOML data, calling `_key()` to normalize keys and `validate()` to check types and choices.
5. `get(name)` calls `load()` and returns the stored value or falls back to the `Setting` default.

### Saving configuration values
1. `save(values)` determines the path via `config_path()`.
2. It calls `render(values)` to generate the TOML string representation, which includes comments for defaults.
3. It writes this content to a temporary file (`.tmp`).
4. It atomically replaces the original file with the temporary file using `tmp.replace(path)`.

### Resetting configuration
1. `reset()` determines the path.
2. If the path exists, it renames the existing file to `config.toml.bak`.
3. It calls `save()` using a dictionary populated with every setting's `default` value.

## Changing it
### Changing the default list of terminal applications
1. Modify the `DEFAULT_TERMINAL_APPS` list in `settings.py`.
2. If this change affects CLI behavior, ensure `add_paste_keys_arguments` in `settings.py` is updated if necessary (though this function primarily uses `PASTE_KEYS`).

### Modifying a setting's default value or validation
1. Locate the relevant entry in the `SETTINGS` dictionary.
2. Update the `default` object, `help` string, or `choices` tuple within the `Setting` dataclass instance.
3. If the setting requires list parsing, ensure `is_list=True` is set correctly.

## Contracts & pitfalls
- Command-line flags always override values loaded from the configuration file.
- The configuration file is created on the first run of any jarvis-stt command if it does not exist.
- `validate()` enforces that list values must be strings that can be split by commas.
- `load()` silently ignores unknown keys or values that fail validation, printing a warning to `sys.stderr`.
- `reset()` preserves the previous configuration by renaming it to `config.toml.bak`.

## Configuration
No configuration.
