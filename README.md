# jarvis-stt

Local speech-to-text with [faster-whisper](https://github.com/SYSTRAN/faster-whisper): European
Portuguese first (INESC-ID's [WhisperLv3-EP-X-CPP](https://huggingface.co/inesc-id/WhisperLv3-EP-X-CPP)),
English and any other Whisper language through a language → model map. A dictation tool for the
desktop and the voice input for Jarvis.

**How to use it: [docs/usage.md](docs/usage.md)** (first steps, dictation, languages,
troubleshooting). Dictation hotkey per desktop: [KDE Plasma 6 (Wayland)](docs/desktop/kde-plasma-wayland.md).

## Install

From the package index (Python 3.10–3.13):

```bash
pip install --extra-index-url https://tugapse.github.io/python-index/ "jarvis-stt[cuda]"
```

As a standalone app (its own venv, `jarvis-stt` on the PATH), with pipx:

```bash
pipx install --pip-args="--extra-index-url https://tugapse.github.io/python-index/" "jarvis-stt[cuda]"
jarvis-stt service install     # Linux: systemd user service, starts now and at every login
```

Leave out `[cuda]` on a machine without an NVIDIA GPU (CPU only). `[cuda]` brings the CUDA 12
cuBLAS (and cuDNN 9 on Linux) as pip packages and loads them itself, whatever CUDA the system has.
On Linux, `evdev` is built from source: it needs a C compiler and the Python headers
(Ubuntu: `sudo apt install build-essential python3-dev`).

From a checkout, with the scripts (a `.venv` in the folder; CUDA when `nvidia-smi` finds a GPU):

```bash
./build.sh            # --cpu, --cuda, --dev, --clean; --help
./run.sh info         # run.sh = jarvis-stt with the same arguments, also through a symlink
```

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
jarvis-stt dictate                       # for a hotkey: 1st run records, 2nd run transcribes and pastes
jarvis-stt paste --test                  # paste a test string into the focused window
jarvis-stt config list                   # settings of this machine (paste keys: auto = Ctrl+Shift+V in terminals)
jarvis-stt serve                         # HTTP daemon on 127.0.0.1:8178 (see below)
jarvis-stt service install               # run the daemon at every login (Linux, systemd)
```

The first transcription downloads the models (~3 GB for the EP model) into the Hugging Face cache.
For desktop dictation, bind `jarvis-stt dictate` to a global shortcut: see [docs/usage.md](docs/usage.md#4-dictate-into-any-app)
and the guide for your desktop in [docs/desktop/](docs/desktop/).

## Daemon (HTTP API)

`jarvis-stt serve` keeps the models in memory and serves clients such as Jarvis, `jarvis-wake` and
the desktop dictation, on this machine or over the LAN. It uses only the standard library.

```bash
jarvis-stt serve                                   # http://127.0.0.1:8178
jarvis-stt serve --host 0.0.0.0 --token SECRET     # LAN; clients send "Authorization: Bearer SECRET"
```

Options can also come from `JARVIS_STT_HOST`, `JARVIS_STT_PORT`, `JARVIS_STT_TOKEN` and
`JARVIS_STT_IDLE_UNLOAD`; command-line flags win. On Linux, `jarvis-stt service install [--host … --port …
--token … --idle-unload …]` writes a systemd user unit that runs it at login (`service status`,
`service uninstall`); rerun it to change the options.

| Endpoint | Body / query | Response |
|---|---|---|
| `POST /transcribe` | the audio (`audio/wav` 16 kHz mono int16 is the fast path; other rates, mp3, ogg, flac, webm work too, decoded with PyAV); `?language=auto\|pt\|en\|…` (default `auto`); `&prompt=…` (optional, ≤ 500 chars: Whisper's initial prompt, names or words to expect, e.g. `Jarvis`) | `{"text", "language", "language_probability", "duration", "model", "device", "queue_ms", "load_ms", "detect_ms", "transcribe_ms"}` |
| `POST /warmup` | `?language=…` (optional) | `202 {"status": "loading"\|"loaded", "models": [...]}`: loads in the background and returns at once |
| `POST /unload` | | `{"unloaded": [...]}`: frees the GPU memory now |
| `GET /health` | | `{"status": "ok", "version", "loaded": [languages], "models", "devices", "busy", "queued", "loading", "device", "compute_type", "idle_unload_s"}` |

Behaviour:
- **Errors:** always `{"error": "..."}` with a status code: 400 bad request or empty audio, 401
  token, 404, 405, 413 if over 50 MB, 415 audio that can't be decoded, 500, 503 if out of memory
  even on the CPU.
- **Queuing:** requests are served one at a time; concurrent ones wait in the queue instead of
  being refused. `queue_ms` is the time spent waiting, including a warmup in progress.
- **Idle unload:** the models are freed after 10 minutes without requests (`--idle-unload`, 0 means
  never). Call `/warmup` as soon as you know a request is coming, so the load (~2 s per model)
  overlaps with the user speaking.
- **Sharing the GPU:** the GPU is shared with other programs, such as an LLM. Before loading a
  model, the other models are freed if there wouldn't be ~1 GB left. If the GPU still runs out, the
  model runs on the CPU, and `device` in the response says so.
- **Token:** with a token set, every endpoint except `GET /health` needs it.

```bash
curl -s -X POST --data-binary @audio.wav -H 'Content-Type: audio/wav' 'http://127.0.0.1:8178/transcribe?language=pt'
```

## Platforms

| | transcription | pasting into the active window |
|---|---|---|
| Linux, KDE Plasma (Wayland) | ✓ (CUDA or CPU) | ✓ Klipper D-Bus + `/dev/uinput` |
| Linux, GNOME / X11 (Ubuntu) | should work, untested | planned |
| Windows | should work, untested | planned |
| macOS | CPU only, untested | planned |

## Release

Every push to `master` runs `.github/workflows/publish_to_pypi_pages.yml`, which builds the sdist
and wheel and adds them to [tugapse/python-index](https://github.com/tugapse/python-index). **Never push to master with a version that is already published**: bump
`version` in `pyproject.toml` first (a republished version overwrites the wheel in the index).
