# jarvis-stt

Local speech-to-text with [faster-whisper](https://github.com/SYSTRAN/faster-whisper): European
Portuguese first (INESC-ID's [WhisperLv3-EP-X-CPP](https://huggingface.co/inesc-id/WhisperLv3-EP-X-CPP)),
English and any other Whisper language through a language → model map. A dictation tool for the
desktop and the voice input for Jarvis.

**How to use it: [docs/usage.md](docs/usage.md)** (first steps, dictation, languages,
troubleshooting). Dictation hotkey per desktop: [KDE Plasma 6 (Wayland)](docs/desktop/kde-plasma-wayland.md),
[GNOME (Wayland, Ubuntu)](docs/desktop/gnome-wayland.md).
Daemon options, models, GPU sharing and LAN setup: [Configuration](#configuration).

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

## Configuration

### Daemon options

Set them as flags of `jarvis-stt serve`, as environment variables, or in the service through
`jarvis-stt service install`. Flags win over the environment. To change the options of an
installed service, run `service install` again with the full set: it rewrites the unit and restarts
it.

| Flag | Environment / `service install` | Default | What it does |
|---|---|---|---|
| `--host` | `JARVIS_STT_HOST` / `--host` | `127.0.0.1` | Address to listen on. `0.0.0.0` serves the LAN. |
| `--port` | `JARVIS_STT_PORT` / `--port` | `8178` | TCP port. |
| `--token` | `JARVIS_STT_TOKEN` / `--token` | none | Requires `Authorization: Bearer TOKEN` on every endpoint except `/health`. Always set one on the LAN. |
| `--idle-unload` | `JARVIS_STT_IDLE_UNLOAD` / `--idle-unload` | `600` | Seconds without requests before the models are freed. `0` means never. |
| `--gpu-headroom` | `JARVIS_STT_GPU_HEADROOM` / `--gpu-headroom` | `1024` | Free GPU memory (MB) that must remain after loading a model; otherwise the model runs on the CPU. Lower it when the GPU is shared with an LLM (see below). |
| `--model` | (flag only) | language map | Uses this one model for every language, e.g. `large-v3-turbo`. |
| `--compute-type` | (flag only) | `int8_float16` on CUDA, `int8` on the CPU | Precision. `int8` and `int8_float16` take the same memory. `float16` takes about twice as much. |
| `--device` | (flag only) | `auto` | `cuda` or `cpu` forces a device. |
| `--warmup` | (flag only) | off | Loads the models at startup. |
| `--no-vad` | (flag only) | off | Does not cut silences with the Silero VAD. |

`service install` does not take the flag-only options. To add them, use a systemd drop-in. It
survives `service install`:

```bash
mkdir -p ~/.config/systemd/user/jarvis-stt.service.d
cat > ~/.config/systemd/user/jarvis-stt.service.d/options.conf <<'CONF'
[Service]
ExecStart=
ExecStart=/path/to/python -m jarvis_stt serve --compute-type int8
CONF
systemctl --user daemon-reload && systemctl --user restart jarvis-stt
```

Copy the `python` path from the `ExecStart` line of `~/.config/systemd/user/jarvis-stt.service`.

### Languages and models

| Language | Model | Notes |
|---|---|---|
| `pt` | `inesc-id/WhisperLv3-EP-X-CPP` | European Portuguese fine-tune. About 1.9 GB of GPU memory in int8. |
| everything else, and detection | `large-v3-turbo` | Multilingual. About 1.1 GB in int8. |

Clients choose the language per request with `?language=`:
- **A fixed language** (`?language=pt`) loads only that language's model and skips detection. Use
  it when you know the language: it is faster and needs less memory.
- **`auto`** (the default) detects the language with the turbo model, then uses the model for that
  language. Both models may be loaded.

`--model` replaces the map with a single model for every language.

### Sharing the GPU with an LLM

Before loading a model on the GPU, the daemon checks that its size plus `--gpu-headroom` is free.
If not, it first frees its other models. If that is still not enough, the model runs on the CPU
(int8), and `device` in the response says so.

The other program may free the GPU later, for example an LLM that unloads itself when idle. When
that happens, a model on the CPU moves back to the GPU on its next request. If the model failed on
the GPU while running, it only moves back once more memory is free than when it failed, so it is
not reloaded on every request.

Example: an 8 GB GPU with a ~6 GB LLM leaves ~2.1 GB free. The EP model (1.9 GB) runs on the CPU
while the LLM is loaded, and on the GPU once the LLM unloads. A headroom of about 400 MB is enough
room for a transcription. The daemon itself holds about 300 MB of CUDA context, even with no model
loaded.

### Serving the LAN

```bash
jarvis-stt service install --host 0.0.0.0 --token "$(openssl rand -base64 24)" --gpu-headroom 400
curl -s http://127.0.0.1:8178/health       # on the server
curl -s http://SERVER_IP:8178/health       # from another machine
```

If the server answers locally but not from another machine, open the port in its firewall. Allow
only your LAN:

```bash
# firewalld (Fedora, Arch with firewalld): find the zone with `firewall-cmd --get-active-zones`
sudo firewall-cmd --permanent --zone=public \
  --add-rich-rule='rule family="ipv4" source address="192.168.1.0/24" port port="8178" protocol="tcp" accept'
sudo firewall-cmd --reload
# ufw (Ubuntu)
sudo ufw allow from 192.168.1.0/24 to any port 8178 proto tcp
```

A client that gets "No route to host" while other ports on the same server answer is being
rejected by the server's firewall.

On Linux, the user service only runs while that user is logged in. To keep it running without a
login, enable lingering: `sudo loginctl enable-linger $USER`.

### Settings of this machine

The desktop dictation settings, such as the paste keys and terminal apps, live in
`~/.config/jarvis-stt/config.toml` (`%APPDATA%` on Windows). Manage them with
`jarvis-stt config list|get|set|unset|reset`: see [docs/usage.md](docs/usage.md#paste-keys-terminals).

## Use

```bash
jarvis-stt info                          # OS, desktop, GPU, microphone, paste backend
jarvis-stt transcribe                    # speak, press Enter, get the text (language detected)
jarvis-stt transcribe audio.wav --language pt
jarvis-stt record samples/pt-comando.wav # record a sample, no model
jarvis-stt bench samples/*.wav           # compare models / devices / precisions
jarvis-stt dictate                       # for a hotkey: 1st run records, 2nd run transcribes and pastes
jarvis-stt paste --test                  # paste a test string into the focused window
jarvis-stt setup paste                   # install what pasting needs on this desktop (sudo, once)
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

On Linux, `jarvis-stt service install` writes a systemd user unit that runs the daemon at login
(`service status`, `service uninstall`). For every option, its environment variable, and how to
change them, see [Configuration](#configuration).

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
  model, the other models are freed if less than `--gpu-headroom` (1 GB by default) would remain.
  If there is still not enough room, the model runs on the CPU, and `device` in the response says
  so. A model on the CPU moves back to the GPU once the GPU has room again. See
  [Sharing the GPU with an LLM](#sharing-the-gpu-with-an-llm).
- **Token:** with a token set, every endpoint except `GET /health` needs it.

```bash
curl -s -X POST --data-binary @audio.wav -H 'Content-Type: audio/wav' 'http://127.0.0.1:8178/transcribe?language=pt'
```

## Platforms

| | transcription | pasting into the active window |
|---|---|---|
| Linux, KDE Plasma (Wayland) | ✓ (CUDA or CPU) | ✓ Klipper D-Bus + `/dev/uinput` |
| Linux, GNOME (Wayland, Ubuntu) | ✓ (CUDA or CPU) | ✓ wl-clipboard + `/dev/uinput` (no terminal detection) |
| Linux, X11 | should work, untested | planned |
| Windows | should work, untested | planned |
| macOS | CPU only, untested | planned |

## Release

Every push to `master` runs `.github/workflows/publish_to_pypi_pages.yml`, which builds the sdist
and wheel and adds them to [tugapse/python-index](https://github.com/tugapse/python-index). **Never push to master with a version that is already published**: bump
`version` in `pyproject.toml` first (a republished version overwrites the wheel in the index).
