"""
Run the daemon as a background service that starts with the session.

    jarvis-stt service install [--host H --port P --token T --idle-unload S --gpu-headroom MB]   # write, enable, start
    jarvis-stt service status
    jarvis-stt service uninstall

Linux: a systemd user unit (~/.config/systemd/user/jarvis-stt.service). It runs this same Python
(``sys.executable -m jarvis_stt serve``), so it works from a venv, pipx or a user install. Other
systems are not supported yet.
"""

import argparse
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

UNIT_NAME = "jarvis-stt.service"


class ServiceError(Exception):
    pass


def unit_path() -> Path:
    config = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return config / "systemd" / "user" / UNIT_NAME


def unit_text(host=None, port=None, token=None, idle_unload=None, python=None, gpu_headroom=None) -> str:
    python = python or sys.executable
    env = {"JARVIS_STT_HOST": host, "JARVIS_STT_PORT": port, "JARVIS_STT_TOKEN": token,
           "JARVIS_STT_IDLE_UNLOAD": idle_unload, "JARVIS_STT_GPU_HEADROOM": gpu_headroom}
    env_lines = "".join(f'Environment="{k}={v}"\n' for k, v in env.items() if v not in (None, ""))
    return (
        "# Written by `jarvis-stt service install`; rerun it to change the options.\n"
        "[Unit]\n"
        "Description=jarvis-stt speech-to-text daemon\n"
        "After=network.target\n"
        "\n"
        "[Service]\n"
        f"ExecStart={shlex.quote(python)} -m jarvis_stt serve\n"
        f"{env_lines}"
        "Environment=PYTHONUNBUFFERED=1\n"
        "Restart=on-failure\n"
        "RestartSec=5\n"
        "\n"
        "[Install]\n"
        "WantedBy=default.target\n"
    )


def _check_supported() -> None:
    if not sys.platform.startswith("linux"):
        raise ServiceError(f"service install is Linux only for now (this is {sys.platform}): "
                           "run `jarvis-stt serve` yourself")
    if not shutil.which("systemctl"):
        raise ServiceError("systemctl not found: run `jarvis-stt serve` yourself")


def _systemctl(*args: str, check: bool = True) -> subprocess.CompletedProcess:
    proc = subprocess.run(["systemctl", "--user", *args], capture_output=True, text=True)
    if check and proc.returncode != 0:
        raise ServiceError(f"systemctl --user {' '.join(args)} failed: {(proc.stderr or proc.stdout).strip()}")
    return proc


def install(host=None, port=None, token=None, idle_unload=None, start=True, gpu_headroom=None) -> Path:
    _check_supported()
    path = unit_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(unit_text(host, port, token, idle_unload, gpu_headroom=gpu_headroom))
    path.chmod(0o600 if token else 0o644)  # the token is a secret
    _systemctl("daemon-reload")
    if start:
        _systemctl("enable", UNIT_NAME)
        _systemctl("restart", UNIT_NAME)  # restart, not start: pick up a changed unit
    return path


def uninstall() -> Path | None:
    _check_supported()
    path = unit_path()
    _systemctl("disable", "--now", UNIT_NAME, check=False)
    if not path.exists():
        return None
    path.unlink()
    _systemctl("daemon-reload")
    return path


def status() -> str:
    _check_supported()
    return _systemctl("status", "--no-pager", "--lines=5", UNIT_NAME, check=False).stdout.strip() \
        or f"{UNIT_NAME} is not installed"


def add_arguments(parser: argparse.ArgumentParser) -> None:
    sub = parser.add_subparsers(dest="action", required=True)
    p = sub.add_parser("install", help="write the service, enable it at login and (re)start it")
    p.add_argument("--host", help="address to listen on (default 127.0.0.1)")
    p.add_argument("--port", type=int, help="default 8178")
    p.add_argument("--token", help="require 'Authorization: Bearer TOKEN'")
    p.add_argument("--idle-unload", type=float, metavar="SECONDS", help="default 600, 0 = never")
    p.add_argument("--gpu-headroom", type=int, metavar="MB",
                   help="free GPU memory a model must leave, else it runs on the CPU (default 1024)")
    p.add_argument("--no-start", action="store_true", help="only write the unit")
    sub.add_parser("uninstall", help="stop, disable and remove the service")
    sub.add_parser("status", help="show the service status")


def run(args: argparse.Namespace) -> int:
    try:
        if args.action == "install":
            path = install(args.host, args.port, args.token, args.idle_unload, start=not args.no_start,
                           gpu_headroom=args.gpu_headroom)
            print(f"Wrote {path}")
            print("Started; it starts at every login. Logs: journalctl --user -u jarvis-stt -f"
                  if not args.no_start else f"Start it with: systemctl --user enable --now {UNIT_NAME}")
        elif args.action == "uninstall":
            path = uninstall()
            print(f"Removed {path}" if path else "Not installed.")
        else:
            print(status())
    except ServiceError as exc:
        print(exc, file=sys.stderr)
        return 1
    return 0
