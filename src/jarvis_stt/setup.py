"""
Prepare this machine for pasting the dictated text into the focused window.

    jarvis-stt setup paste            # show what is missing, ask, then fix it (runs sudo)
    jarvis-stt setup paste --check    # only report; exit code 1 when something is missing
    jarvis-stt setup paste --yes      # fix without asking

Pasting needs a system package for the clipboard (wl-clipboard on GNOME, qdbus on KDE) and write
access to /dev/uinput (the virtual keyboard that presses Ctrl+V). Both need root once: this command
installs the package with the distribution's package manager, adds a udev rule and the ``input``
group, and also grants the current user an ACL on /dev/uinput so it works right away, without
logging out. Every root command goes through ``sudo`` and is printed before it runs.

On GNOME it also installs jarvis-stt's own GNOME Shell extension (in your home, no root), which
tells jarvis-stt the focused window so paste-keys = auto uses Ctrl+Shift+V in terminals. GNOME on
Wayland loads it at the next login.
"""

import argparse
import getpass
import os
import shlex
import shutil
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass, field

UINPUT = "/dev/uinput"
UDEV_RULE_PATH = "/etc/udev/rules.d/60-uinput.rules"
UDEV_RULE = 'KERNEL=="uinput", GROUP="input", MODE="0660"'

# package manager -> (install command, {tool: package})
PACKAGE_MANAGERS = {
    "apt-get": (["apt-get", "install", "-y"], {"wl-copy": "wl-clipboard", "qdbus": "qdbus-qt6"}),
    "dnf": (["dnf", "install", "-y"], {"wl-copy": "wl-clipboard", "qdbus": "qt6-qttools"}),
    "pacman": (["pacman", "-S", "--needed", "--noconfirm"], {"wl-copy": "wl-clipboard", "qdbus": "qt6-tools"}),
    "zypper": (["zypper", "--non-interactive", "install"], {"wl-copy": "wl-clipboard", "qdbus": "qt6-tools-qdbus"}),
}
QDBUS_NAMES = ("qdbus6", "qdbus", "qdbus-qt6")


@dataclass
class Step:
    """One missing requirement and what fixes it: commands run as root, in order, or an action
    run as the current user."""
    title: str
    commands: list[list[str]] = field(default_factory=list)
    note: str = ""
    action: Callable[[], None] | None = None
    action_help: str = ""


def package_manager() -> str | None:
    return next((pm for pm in PACKAGE_MANAGERS if shutil.which(pm)), None)


def _package_step(tool: str, found: bool) -> Step | None:
    if found:
        return None
    pm = package_manager()
    if pm is None:
        return Step(f"{tool} is missing", note="install it with your package manager (no apt-get, dnf, pacman or zypper found)")
    install, packages = PACKAGE_MANAGERS[pm]
    return Step(f"{tool} is missing: install {packages[tool]}", [install + [packages[tool]]])


def uinput_writable() -> bool:
    return os.access(UINPUT, os.W_OK)


def _uinput_step(user: str) -> Step | None:
    if uinput_writable():
        return None
    commands = [
        ["sh", "-c", f"echo {shlex.quote(UDEV_RULE)} > {UDEV_RULE_PATH}"],
        ["groupadd", "-f", "input"],
        ["usermod", "-aG", "input", user],
        ["udevadm", "control", "--reload"],
        ["udevadm", "trigger", UINPUT],
    ]
    note = "the input group takes effect at the next login"
    if shutil.which("setfacl"):
        commands.append(["setfacl", "-m", f"u:{user}:rw", UINPUT])  # works now, until the next reboot
        note += "; an ACL gives access right away"
    return Step(f"{UINPUT} is not writable", commands, note)


def _gnome_extension_step() -> Step | None:
    from jarvis_stt.desktop import gnome_extension as ext

    current, enabled = ext.files_current(), ext.is_enabled()
    if current and enabled:
        return None
    if not ext.extension_dir().exists():
        title = "the jarvis-stt GNOME Shell extension is not installed"
    elif not current:
        title = "the jarvis-stt GNOME Shell extension is outdated"
    else:
        title = "the jarvis-stt GNOME Shell extension is not enabled"
    return Step(title, note="it tells jarvis-stt the focused window, for paste-keys = auto in terminals; "
                            "GNOME loads it at the next login",
                action=ext.install,
                action_help=f"write {ext.extension_dir()} and enable it (no root)")


def paste_steps(desktop=None, user: str | None = None) -> list[Step]:
    """What is missing for pasting on this desktop; [] when ready."""
    from jarvis_stt.desktop import detect

    desktop = desktop or detect()
    user = user or getpass.getuser()
    if desktop.os != "linux" or desktop.session != "wayland" or desktop.desktop.upper() not in ("KDE", "GNOME"):
        raise SystemExit(f"jarvis-stt setup paste: nothing to set up for {desktop} (supported: linux / wayland / KDE, GNOME)")
    extension_step = None
    if desktop.desktop.upper() == "GNOME":
        tool_step = _package_step("wl-copy", bool(shutil.which("wl-copy") and shutil.which("wl-paste")))
        extension_step = _gnome_extension_step()
    else:
        tool_step = _package_step("qdbus", any(shutil.which(n) for n in QDBUS_NAMES))
    return [s for s in (tool_step, _uinput_step(user), extension_step) if s]


def gnome_extension_hint(desktop) -> str:
    """What to do when the GNOME extension is installed but GNOME Shell has not loaded it."""
    from jarvis_stt.desktop import gnome_extension as ext

    if desktop.desktop.upper() != "GNOME" or not (ext.files_current() and ext.is_enabled()):
        return ""
    if ext.user_extensions_disabled():
        return "GNOME has user extensions turned off: turn them on in the Extensions app."
    try:
        ext.shell_active_window()
    except Exception:
        return ("Log out and in so GNOME Shell loads the jarvis-stt extension (until then, "
                "paste-keys = auto pastes with Ctrl+V everywhere).")
    return ""


def _as_root(cmd: list[str]) -> list[str]:
    return cmd if os.geteuid() == 0 else ["sudo"] + cmd


def apply(steps: list[Step], run=subprocess.run) -> bool:
    ok = True
    for step in steps:
        if step.action:
            print(f"* {step.action_help or step.title}", file=sys.stderr)
            try:
                step.action()
            except Exception as exc:
                print(f"Failed: {step.title}: {exc}", file=sys.stderr)
                ok = False
        for cmd in step.commands:
            full = _as_root(cmd)
            print(f"$ {shlex.join(full)}", file=sys.stderr)
            if run(full).returncode != 0:
                print(f"Failed: {step.title}", file=sys.stderr)
                ok = False
                break
    return ok


def cmd_paste(args: argparse.Namespace) -> int:
    from jarvis_stt.desktop import detect

    desktop = detect()
    steps = paste_steps(desktop)
    if not steps:
        print(f"Pasting is ready on {desktop}. Test it: jarvis-stt paste --test")
        if hint := gnome_extension_hint(desktop):
            print(hint)
        return 0
    print(f"Pasting on {desktop} needs:")
    for step in steps:
        print(f"  - {step.title}" + (f" ({step.note})" if step.note else ""))
        for cmd in step.commands:
            print(f"      {shlex.join(_as_root(cmd))}")
        if step.action_help:
            print(f"      -> {step.action_help}")
    if args.check:
        return 1
    if any(not s.commands and not s.action for s in steps):
        print("Some steps must be done by hand (see above).", file=sys.stderr)
    if not args.yes:
        if not sys.stdin.isatty():
            print("Run it again with --yes to apply, or in a terminal to be asked.", file=sys.stderr)
            return 1
        if input("Apply now? [y/N] ").strip().lower() not in ("y", "yes", "s", "sim"):
            return 1
    if not apply(steps):
        return 1
    remaining = paste_steps(desktop)
    if remaining:
        print("Still missing: " + "; ".join(s.title for s in remaining), file=sys.stderr)
        return 1
    print("Done. Test it: jarvis-stt paste --test")
    if hint := gnome_extension_hint(desktop):
        print(hint)
    return 0


def add_arguments(parser: argparse.ArgumentParser) -> None:
    sub = parser.add_subparsers(dest="what", required=True)
    p = sub.add_parser("paste", help="install what pasting needs (clipboard tool, /dev/uinput access, "
                                       "GNOME's active-window extension)")
    p.add_argument("--check", action="store_true", help="only report what is missing (exit code 1 if anything)")
    p.add_argument("--yes", "-y", action="store_true", help="apply without asking")
    p.set_defaults(setup_func=cmd_paste)


def run(args: argparse.Namespace) -> int:
    return args.setup_func(args)
