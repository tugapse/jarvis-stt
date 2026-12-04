# jarvis-stt

Local speech-to-text with [faster-whisper](https://github.com/SYSTRAN/faster-whisper): European
Portuguese first (INESC-ID's [WhisperLv3-EP-X-CPP](https://huggingface.co/inesc-id/WhisperLv3-EP-X-CPP)),
English and any other Whisper language through a language → model map. A dictation tool for the
desktop and the voice input for Jarvis. Early days: see `CLAUDE.md` for the plan.

## Install

From the package index (Python 3.10–3.13):

```bash
pip install --extra-index-url https://tugapse.github.io/python-index/ "jarvis-stt[cuda]"
```

Leave out `[cuda]` on a machine without an NVIDIA GPU (CPU only). `[cuda]` brings the CUDA 12
cuBLAS (and cuDNN 9 on Linux) as pip packages and loads them itself, whatever CUDA the system has.
On Linux, `evdev` is built from source: it needs a C compiler and the Python headers
(Ubuntu: `sudo apt install build-essential python3-dev`).

From a checkout, for development:

```bash
python3.13 -m venv .venv && source .venv/bin/activate
pip install -e ".[cuda,dev]"
pytest
```

## Use

```bash
jarvis-stt info                          # OS, desktop, GPU, microphone, paste backend
jarvis-stt transcribe                    # speak, press Enter, get the text (language detected)
jarvis-stt transcribe audio.wav --language pt
jarvis-stt record samples/pt-comando.wav # record a sample, no model
jarvis-stt bench samples/*.wav           # compare models / devices / precisions
jarvis-stt paste --test                  # paste a test string into the focused window
```

The first transcription downloads the models (~3 GB for the EP model) into the Hugging Face cache.

## Platforms

| | transcription | pasting into the active window |
|---|---|---|
| Linux, KDE Plasma (Wayland) | ✓ (CUDA or CPU) | ✓ Klipper D-Bus + `/dev/uinput` |
| Linux, GNOME / X11 (Ubuntu) | should work, untested | planned |
| Windows | should work, untested | planned |
| macOS | CPU only, untested | planned |

## Release

Every push to `master` runs `.github/workflows/publish_to_pypi_pages.yml`, which builds the sdist
and wheel and adds them to [tugapse/python-index](https://github.com/tugapse/python-index) (needs the
`GH_PAT_INDEX_REPO` secret). **Never push to master with a version that is already published**: bump
`version` in `pyproject.toml` first (a republished version overwrites the wheel in the index).
