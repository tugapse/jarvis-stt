# Using jarvis-stt

This guide covers what works on any machine. Desktop-specific setup (the dictation hotkey, what
pasting into other apps needs) is in [`docs/desktop/`](desktop/):

- [KDE Plasma 6 on Wayland](desktop/kde-plasma-wayland.md)
- [GNOME on Wayland (Ubuntu)](desktop/gnome-wayland.md)
- X11, Windows, macOS: not yet

## 1. Check the installation

```bash
jarvis-stt info
```

Example (KDE Plasma on Wayland, NVIDIA GPU, daemon not started yet):

```
jarvis-stt 0.1.1, Python 3.13.14 (/home/me/.local/share/tools/jarvis-stt/.venv/bin/python)
OS/desktop: linux / wayland / KDE
CUDA devices (ctranslate2): 1, GPU memory used 284 MB
ctranslate2 4.9.2, compute types: cuda=[...], cpu=[...]
Microphone: default
Text injection: kde-wayland (klipper + uinput)
Language models: pt → inesc-id/WhisperLv3-EP-X-CPP, * → large-v3-turbo
Daemon: not running at http://127.0.0.1:8178 (start it: jarvis-stt serve, or jarvis-stt service install)
```

What to look for:

| Line | Good | If not |
|---|---|---|
| `CUDA devices` | `1` or more | `0`: CPU only (slower). Installed without `[cuda]`, or no NVIDIA driver |
| `Microphone` | a device name (`default` is fine with PipeWire/PulseAudio) | an error: no input device, check the sound settings |
| `Text injection` | a backend name | `unavailable — …`: transcription still works, but dictation cannot paste; see the desktop guide |
| `Daemon` | `running` | start it (next step) |

## 2. Start the daemon

The daemon keeps the models in memory, so a dictation takes about a second instead of loading
~3 GB every time. Run it once at login:

```bash
jarvis-stt service install     # Linux: systemd user service, starts now and at every login
jarvis-stt service status
journalctl --user -u jarvis-stt -f    # its log
```

Or by hand, in a terminal you leave open: `jarvis-stt serve`.

The first transcription downloads the models into the Hugging Face cache
(`~/.cache/huggingface`): ~3 GB for the Portuguese model and ~1.6 GB for `large-v3-turbo` (used
for the other languages and for language detection). If the download stalls, run it again with
`HF_HUB_DISABLE_XET=1`.

The models are freed after 10 minutes without use (GPU memory back to other programs, such as an
LLM) and reloaded on the next request (~2 s, done while you speak).

## 3. Try it in the terminal

```bash
jarvis-stt transcribe                  # speak, press Enter, the text is printed
jarvis-stt transcribe --language pt    # skip language detection
jarvis-stt transcribe audio.wav        # a file (wav, mp3, ogg, flac…)
```

`transcribe` loads the models itself (it does not use the daemon): good for a test, slow for
everyday use.

## 4. Dictate into any app

```bash
jarvis-stt dictate
```

`dictate` is a toggle, made to be bound to a global keyboard shortcut:

1. **First press**: starts recording. A notification says "Recording…".
2. Speak.
3. **Second press** (or a click on the "Recording…" notification): stops, transcribes (through the
   daemon) and pastes the text into the focused window. A notification shows the text. The
   notification's **Cancel** button throws the recording away.

With `--auto-stop` it also stops on its own once you stop talking: after 2 s of silence
(`--auto-stop 3` for 3 s). It only starts counting after it heard you speak, and gives up after
10 s if you say nothing. Natural pauses in dictation (breathing, thinking of the next word) are
usually under 1.5 s: 2 s suits short messages and commands, 3 s longer dictation where you stop
to think. Without `--auto-stop`, it stops after 120 s at the latest (`--max-seconds`).

Options (given to the first press):

| Option | What it does |
|---|---|
| `--language pt` | force the language (faster, and no wrong guesses on short phrases). Default `auto` |
| `--auto-stop [SECONDS]` | also stop after this much silence once you have spoken (default 2 s) |
| `--paste-keys KEYS` | `auto`, `ctrl+v`, `ctrl+shift+v` or `shift+insert`; default: the `paste-keys` setting (see below) |
| `--terminal` | same as `--paste-keys ctrl+shift+v` |
| `--trailing-space` | add a space after the text, to dictate a long text in several goes |
| `--prompt "Jarvis, Kubernetes"` | words to expect (names, jargon): Whisper spells them better |
| `--keep-clipboard` | leave the text in the clipboard (by default the old clipboard is restored) |
| `--no-paste` | only print the text on stdout |
| `--cancel` | stop the recording in progress and throw it away |

A useful set of shortcuts: one for `dictate --language pt`, one for `dictate --language en` and
one for `dictate --cancel`. The desktop guide shows how to create them.

### Paste keys (terminals)

Terminals do not paste on Ctrl+V: they send it to the program (a shell, or a prompt_toolkit app such
as the Jarvis agent, takes it as "insert the next key literally", so nothing appears). They paste
on Ctrl+Shift+V instead, which most other apps do not treat as a plain paste (LibreOffice opens
"Paste Special", the VS Code editor does nothing).

So by default (`paste-keys = auto`) `dictate` looks at the focused window when it pastes:
Ctrl+Shift+V when it is a terminal (one of `terminal-apps`), Ctrl+V anywhere else. One shortcut
works everywhere. The setting is kept per machine:

```bash
jarvis-stt config list                            # settings, values, and the file they live in
jarvis-stt config set paste-keys ctrl+shift+v     # always Ctrl+Shift+V (or ctrl+v, shift+insert)
jarvis-stt config unset paste-keys                # back to auto
jarvis-stt config active-window                   # focus a window within 3 s: shows its class
jarvis-stt config set terminal-apps konsole,kitty,my-terminal   # replaces the list
jarvis-stt config reset                           # every setting back to its default (keeps a .bak)
```

The file (`~/.config/jarvis-stt/config.toml`, `%APPDATA%\jarvis-stt\config.toml` on Windows) is
created with the defaults the first time any `jarvis-stt` command runs. Each setting has a comment
that explains it. A commented-out key uses its default. You can edit the file by hand or with
`config set`/`unset`, which keep the comments.

A terminal that is not recognised: run `config active-window`, focus it, and add the `class` it
prints to `terminal-apps` (`config get terminal-apps` gives the current list to copy). Finding the
focused window needs desktop support: KDE Plasma on Wayland, and GNOME on Wayland with jarvis-stt's
GNOME Shell extension (`jarvis-stt setup paste` installs it); elsewhere `auto` means Ctrl+V.

**Terminals inside an editor** (VS Code, …) share the window with the editor, so `auto` cannot
tell them apart and uses Ctrl+V. Make the editor paste on Ctrl+V in its terminal too. In VS Code,
add to `keybindings.json` (Ctrl+Shift+P → "Preferences: Open Keyboard Shortcuts (JSON)"):

```json
{ "key": "ctrl+v", "command": "workbench.action.terminal.paste", "when": "terminalFocus" }
```

Without a running daemon, `dictate` loads the models itself on every use (a few seconds more).

Try it from a terminal first: run `jarvis-stt dictate --no-paste`, speak, then run
`jarvis-stt dictate` again from a second terminal (or press Ctrl+C in the first to cancel).

## 5. Languages

Default: `auto`. The language is detected with `large-v3-turbo`, then:

- Portuguese → `inesc-id/WhisperLv3-EP-X-CPP` (European Portuguese, punctuated)
- anything else → `large-v3-turbo`

Forcing the language (`--language pt`, `?language=pt`) skips the detection and loads only the
model it needs.

## 6. Other programs (Jarvis, scripts, another machine)

Anything that can send an HTTP request can use the daemon: see the API in the
[README](../README.md#daemon-http-api).

```bash
curl -s -X POST --data-binary @audio.wav -H 'Content-Type: audio/wav' \
  'http://127.0.0.1:8178/transcribe?language=pt'
```

To serve other machines on the LAN, listen on all addresses and set a token:

```bash
jarvis-stt service install --host 0.0.0.0 --token "$(openssl rand -hex 16)"
```

## Troubleshooting

| Symptom | Check |
|---|---|
| Nothing happens on the shortcut | run the same command in a terminal and read the error; use the full path to `jarvis-stt` in the shortcut (`command -v jarvis-stt`) |
| "Recording…" never goes away | a press was lost: click the notification, or run `jarvis-stt dictate --cancel` |
| "No speech recognised" | microphone muted or the wrong input device: `jarvis-stt record test.wav` and listen to it |
| The text appears in the notification but not in the app | pasting failed: `jarvis-stt paste --test` and the desktop guide; in a terminal see [Paste keys](#paste-keys-terminals) (`jarvis-stt config active-window`) |
| Slow (several seconds) | the daemon is not running (`jarvis-stt info`), or it fell back to the CPU because the GPU is full (`journalctl --user -u jarvis-stt`) |
| `CUDA devices: 0` with an NVIDIA GPU | reinstall with the extra: `"jarvis-stt[cuda]"` (or `./build.sh --cuda`) |
