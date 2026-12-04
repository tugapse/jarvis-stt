#!/usr/bin/env bash
# Creates .venv and installs jarvis-stt into it (editable: a `git pull` needs no rebuild unless the
# dependencies change). Run ./run.sh afterwards, or link it as `jarvis-stt` on the PATH.
set -euo pipefail

RESET='\033[0m'
BOLD='\033[1m'
RED='\033[31m'
GREEN='\033[32m'
YELLOW='\033[33m'
BLUE='\033[34m'
CYAN='\033[36m'

show_help() {
  echo -e "${BOLD}${BLUE}jarvis-stt - Build${RESET}"
  echo -e "Creates .venv and installs jarvis-stt (faster-whisper) into it."
  echo -e ""
  echo -e "Usage: ${GREEN}./build.sh${RESET} [OPTIONS]"
  echo -e ""
  echo -e "${BOLD}Options:${RESET}"
  echo -e "  ${CYAN}--cpu${RESET}        No CUDA libraries (default: installed when nvidia-smi finds a GPU)."
  echo -e "  ${CYAN}--cuda${RESET}       Install the CUDA 12 libraries even without nvidia-smi."
  echo -e "  ${CYAN}--dev${RESET}        Also install pytest and build."
  echo -e "  ${CYAN}--clean${RESET}      Delete .venv first."
  echo -e "  ${CYAN}-h, --help${RESET}   Shows this help message and exits."
  echo -e ""
  echo -e "${BOLD}Environment Variables:${RESET}"
  echo -e "  ${YELLOW}PYTHON${RESET}       Interpreter for the venv (default: python3.13 if present, else python3)"
}

CUDA=auto
DEV=0
CLEAN=0
while [[ "$#" -gt 0 ]]; do
  case $1 in
    --cpu) CUDA=no ;;
    --cuda) CUDA=yes ;;
    --dev) DEV=1 ;;
    --clean) CLEAN=1 ;;
    -h|--help) show_help; exit 0 ;;
    *)
      echo -e "${RED}❌ Unknown parameter: $1${RESET}" >&2
      echo -e "Use ${CYAN}./build.sh --help${RESET} to see available options." >&2
      exit 1
      ;;
  esac
  shift
done

ROOT=$(dirname -- "$(realpath -- "$0")")
cd "$ROOT"

# ctranslate2 and onnxruntime wheels lag behind new Python releases: prefer 3.13.
PYTHON=${PYTHON:-$(command -v python3.13 || command -v python3 || true)}
if [ -z "$PYTHON" ]; then
  echo -e "${RED}❌ python3 is not installed.${RESET}" >&2
  exit 1
fi
if ! "$PYTHON" -m venv -h &> /dev/null; then
  echo -e "${RED}❌ The venv module is missing (Ubuntu: sudo apt install python3-venv).${RESET}" >&2
  exit 1
fi

if [ "$CUDA" = auto ]; then
  if command -v nvidia-smi &> /dev/null && nvidia-smi -L &> /dev/null; then CUDA=yes; else CUDA=no; fi
fi
EXTRAS=()
[ "$CUDA" = yes ] && EXTRAS+=(cuda)
[ "$DEV" = 1 ] && EXTRAS+=(dev)
TARGET="."
if [ "${#EXTRAS[@]}" -gt 0 ]; then
  TARGET=".[$(IFS=,; echo "${EXTRAS[*]}")]"
fi

if [ "$CLEAN" = 1 ] && [ -d .venv ]; then
  echo -e "${CYAN}○${RESET} Deleting .venv..."
  rm -rf .venv
fi
if [ ! -d .venv ]; then
  echo -e "${CYAN}○${RESET} Creating the virtual environment ($("$PYTHON" -V))..."
  "$PYTHON" -m venv .venv
fi

echo -e "${CYAN}○${RESET} Installing jarvis-stt ${TARGET#.} (CUDA: $CUDA)..."
.venv/bin/python -m pip install --quiet --upgrade pip
if [[ "$(uname -s)" == Linux ]] && ! .venv/bin/python -c "import evdev" &> /dev/null; then
  echo -e "  ${YELLOW}evdev is compiled from source: it needs a C compiler and the Python headers"
  echo -e "  (Ubuntu: sudo apt install build-essential python3-dev).${RESET}"
fi
.venv/bin/python -m pip install --quiet -e "$TARGET"

echo -e "${GREEN}✔${RESET} Built: $(.venv/bin/jarvis-stt --version)"
echo ""
echo "======================================================"
echo "Run it with ./run.sh (same arguments as jarvis-stt), e.g.:"
echo "  ./run.sh info"
echo "  ./run.sh serve                 # daemon on 127.0.0.1:8178"
echo "  ./run.sh service install       # daemon at every login (systemd user unit)"
echo "Models (~3 GB) download on first use into the Hugging Face cache."
echo "======================================================"
