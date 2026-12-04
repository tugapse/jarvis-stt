#!/usr/bin/env bash
# Runs jarvis-stt from .venv (./build.sh) with the given arguments; works through a symlink or a
# wrapper on the PATH.
set -u

ROOT=$(dirname -- "$(realpath -- "$0")")
BIN="$ROOT/.venv/bin/jarvis-stt"

if [ ! -x "$BIN" ]; then
  echo -e "\033[31m❌ jarvis-stt is not built ($ROOT/.venv). Run $ROOT/build.sh first.\033[0m" >&2
  exit 1
fi

export PYTHONUNBUFFERED=1
exec "$BIN" "$@"
