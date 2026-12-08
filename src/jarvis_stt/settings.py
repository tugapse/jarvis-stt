"""
Per-machine user settings, kept in a small TOML file:

- Linux/macOS: ``$XDG_CONFIG_HOME/jarvis-stt/config.toml`` (``~/.config/jarvis-stt/config.toml``)
- Windows: ``%APPDATA%\\jarvis-stt\\config.toml``

Change them with the CLI (or by hand):

    jarvis-stt config list                           # every setting, its value and where it comes from
    jarvis-stt config set paste-keys ctrl+shift+v
    jarvis-stt config set terminal-apps konsole,kitty,code
    jarvis-stt config unset paste-keys               # back to the default
    jarvis-stt config reset                          # rewrite the file with all defaults (keeps a .bak)
    jarvis-stt config path

The file is created with the defaults on the first run of any jarvis-stt command.
A command-line flag wins over the file, the file wins over the default.
"""

import argparse
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path

PASTE_KEYS = ("auto", "ctrl+v", "ctrl+shift+v", "shift+insert")

# Window classes / app ids that get Ctrl+Shift+V in paste-keys=auto. An entry matches the window's
# class, its name, its desktop file name, or the last dotted part of them (org.kde.konsole → konsole).
DEFAULT_TERMINAL_APPS = [
    "konsole", "yakuake", "kitty", "alacritty", "foot", "footclient", "wezterm", "ghostty",
    "gnome-terminal", "gnome-terminal-server", "kgx", "org.gnome.console", "ptyxis", "tilix",
    "terminator", "xterm", "urxvt", "st", "xfce4-terminal", "lxterminal", "qterminal", "mate-terminal",
    "terminology", "cool-retro-term", "tabby", "warp", "rio", "contour", "blackbox",
]


@dataclass
class Setting:
    default: object
    help: str
    choices: tuple[str, ...] | None = None
    is_list: bool = False


SETTINGS: dict[str, Setting] = {
    "paste_keys": Setting(
        "auto", "keys that paste the dictated text: auto = Ctrl+Shift+V in terminals (terminal_apps), "
                "Ctrl+V elsewhere", choices=PASTE_KEYS),
    "terminal_apps": Setting(
        DEFAULT_TERMINAL_APPS, "apps that get Ctrl+Shift+V with paste_keys=auto (comma-separated window "
                               "classes; see `jarvis-stt config active-window`)", is_list=True),
}


def config_path() -> Path:
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return base / "jarvis-stt" / "config.toml"


def _key(name: str) -> str:
    key = name.strip().lower().replace("-", "_")
    if key not in SETTINGS:
        raise KeyError(f"unknown setting {name!r} (known: {', '.join(k.replace('_', '-') for k in SETTINGS)})")
    return key


def _parse_toml(text: str) -> dict:
    try:
        import tomllib
    except ModuleNotFoundError:  # Python 3.10
        import tomli as tomllib
    return tomllib.loads(text)


def load(path: Path | None = None) -> dict:
    """The values stored in the file (unknown keys and bad values are ignored, with a warning)."""
    path = path or config_path()
    try:
        data = _parse_toml(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except Exception as exc:
        print(f"jarvis-stt: ignoring {path}: {exc}", file=sys.stderr)
        return {}
    values = {}
    for key, value in data.items():
        try:
            values[_key(key)] = validate(key, value)
        except (KeyError, ValueError) as exc:
            print(f"jarvis-stt: {path}: {exc}", file=sys.stderr)
    return values


def get(name: str, path: Path | None = None):
    key = _key(name)
    return load(path).get(key, SETTINGS[key].default)


def validate(name: str, value):
    """Checks (and normalises) a value; strings are accepted for lists ("a, b")."""
    key = _key(name)
    setting = SETTINGS[key]
    if setting.is_list:
        if isinstance(value, str):
            value = [v for v in (part.strip() for part in value.split(",")) if v]
        if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
            raise ValueError(f"{key}: expected a list of strings")
        return value
    if not isinstance(value, str):
        raise ValueError(f"{key}: expected a string")
    value = value.strip().lower()
    if setting.choices and value not in setting.choices:
        raise ValueError(f"{key}: {value!r} is not one of {', '.join(setting.choices)}")
    return value


def _toml_value(value) -> str:
    import json

    if isinstance(value, list):
        return "[" + ", ".join(json.dumps(v, ensure_ascii=False) for v in value) + "]"
    return json.dumps(value, ensure_ascii=False)  # a JSON string is a valid TOML basic string


def render(values: dict) -> str:
    """The whole file: every setting with its help; unset ones commented out at their default."""
    lines = [
        "# jarvis-stt settings for this machine.",
        "# `jarvis-stt config list` shows the values in use; `jarvis-stt config reset` restores this file",
        "# with the defaults. A commented-out key uses its default. Command-line flags win over this file.",
    ]
    for key, setting in SETTINGS.items():
        lines.append("")
        lines.append(f"# {setting.help}")
        if setting.choices:
            lines.append(f"# One of: {', '.join(setting.choices)}. Default: {_toml_value(setting.default)}")
        prefix = "" if key in values else "# "
        value = values.get(key, setting.default)
        if isinstance(value, list) and len(value) > 4:
            lines.append(f"{prefix}{key} = [")
            lines += [f"{prefix}    {_toml_value(v)}," for v in value]
            lines.append(f"{prefix}]")
        else:
            lines.append(f"{prefix}{key} = {_toml_value(value)}")
    return "\n".join(lines) + "\n"


def save(values: dict, path: Path | None = None) -> Path:
    path = path or config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(render(values), encoding="utf-8")
    tmp.replace(path)
    return path


def reset(path: Path | None = None) -> tuple[Path, Path | None]:
    """Writes the file with every setting at its default; an existing file is kept as config.toml.bak."""
    path = path or config_path()
    backup = None
    if path.exists():
        backup = path.with_suffix(".toml.bak")
        path.replace(backup)
    return save({key: setting.default for key, setting in SETTINGS.items()}, path), backup


def ensure_file(path: Path | None = None) -> Path | None:
    """Creates the file with the defaults on the first run; returns its path when it was created."""
    path = path or config_path()
    if path.exists():
        return None
    try:
        save({key: setting.default for key, setting in SETTINGS.items()}, path)
    except OSError:  # read-only home, etc.: the defaults still apply
        return None
    return path


def set_value(name: str, value, path: Path | None = None) -> Path:
    key = _key(name)
    values = load(path)
    values[key] = validate(key, value)
    return save(values, path)


def unset(name: str, path: Path | None = None) -> Path:
    key = _key(name)
    values = load(path)
    values.pop(key, None)
    return save(values, path)


# --- CLI -------------------------------------------------------------------------------------------

def _show(value) -> str:
    return ",".join(value) if isinstance(value, list) else str(value)


def run(args: argparse.Namespace) -> int:
    path = config_path()
    try:
        if args.action == "path":
            print(path)
        elif args.action == "list":
            stored = load()
            for key, setting in SETTINGS.items():
                source = "config" if key in stored else "default"
                print(f"{key.replace('_', '-')} = {_show(stored.get(key, setting.default))}   ({source})")
                print(f"    {setting.help}" + (f" [{', '.join(setting.choices)}]" if setting.choices else ""))
            print(f"\nFile: {path}" + ("" if path.exists() else " (not created yet)"))
        elif args.action == "get":
            print(_show(get(args.key)))
        elif args.action == "set":
            set_value(args.key, args.value)
            print(f"{_key(args.key).replace('_', '-')} = {_show(get(args.key))}  (saved in {path})")
        elif args.action == "unset":
            unset(args.key)
            print(f"{_key(args.key).replace('_', '-')} = {_show(get(args.key))}  (default)")
        elif args.action == "reset":
            _, backup = reset()
            print(f"Settings reset to the defaults in {path}" + (f" (old file: {backup})" if backup else ""))
        elif args.action == "active-window":
            return _active_window(args.delay)
    except (KeyError, ValueError) as exc:
        print(f"jarvis-stt config: {exc.args[0] if exc.args else exc}", file=sys.stderr)
        return 2
    return 0


def _active_window(delay: float) -> int:
    import time

    from jarvis_stt.desktop import UnsupportedDesktop, get_injector, resolve_paste_keys

    try:
        injector = get_injector()
    except UnsupportedDesktop as exc:
        print(f"Unavailable: {exc}", file=sys.stderr)
        return 1
    with injector:
        print(f"Focus the window to check: reading it in {delay:.0f} s…", file=sys.stderr)
        time.sleep(delay)
        try:
            window = injector.active_window()
        except Exception as exc:
            print(f"Cannot read the active window: {exc}", file=sys.stderr)
            return 1
        if window is None:
            print("No window has the focus, or this desktop cannot tell.", file=sys.stderr)
            return 1
        print(f"class: {window.app_class}\nname: {window.name}\ndesktop file: {window.desktop_file}\n"
              f"title: {window.title}")
        print(f"paste keys (auto): {resolve_paste_keys('auto', injector, window=window)}")
    return 0


def add_paste_keys_arguments(p: argparse.ArgumentParser) -> None:
    p.add_argument("--paste-keys", choices=PASTE_KEYS, default=None,
                   help="keys that paste: auto = Ctrl+Shift+V in terminals, Ctrl+V elsewhere "
                        "(default: the paste-keys setting, see `jarvis-stt config list`)")
    p.add_argument("--terminal", dest="paste_keys", action="store_const", const="ctrl+shift+v",
                   help="same as --paste-keys ctrl+shift+v")


def add_arguments(p: argparse.ArgumentParser) -> None:
    sub = p.add_subparsers(dest="action", required=True)
    sub.add_parser("list", help="every setting, its value and its source")
    sub.add_parser("path", help="print the config file path")
    q = sub.add_parser("get", help="print one setting")
    q.add_argument("key")
    q = sub.add_parser("set", help="change one setting (lists: comma-separated)")
    q.add_argument("key")
    q.add_argument("value")
    q = sub.add_parser("unset", help="back to the default")
    q.add_argument("key")
    sub.add_parser("reset", help="rewrite the file with every setting at its default (keeps a .bak)")
    q = sub.add_parser("active-window", help="show the focused window's class (for terminal-apps)")
    q.add_argument("--delay", type=float, default=3, help="seconds to focus the window (default 3)")
