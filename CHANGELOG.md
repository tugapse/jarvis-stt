# Changelog

## 0.8.0 - 2026-12-08

### Added
- GNOME on Wayland: a small GNOME Shell extension tells jarvis-stt which window has the focus, so `paste-keys = auto` also works in terminals. `jarvis-stt setup paste` installs and updates it; GNOME loads it at the next login.

## 0.7.2 - 2026-12-07

### Fixed
- On GNOME, the shortcut and auto-stop could not end a recording until its notification was clicked.
- The Recording notification stays on screen on GNOME.
- A clipboard owner that does not answer no longer crashes the paste on GNOME.

## 0.7.1 - 2026-12-07

### Fixed
- Recording starts at once: the virtual keyboard used to paste, which can take about 2 s to create, is now created in the background.

### Changed
- The log says why a recording stopped (shortcut, silence, notification or time limit).

## 0.7.0 - 2026-12-07

### Added
- Pasting on GNOME with Wayland, through wl-clipboard and a virtual keyboard.
- `jarvis-stt setup paste` installs what pasting needs, after asking (`--check` only reports, `--yes` does not ask).

## 0.6.0 - 2026-12-07

### Added
- `serve --gpu-headroom MB` (`JARVIS_STT_GPU_HEADROOM`): the GPU memory a model must leave free.
- A model that fell back to the CPU returns to the GPU once there is room for it.
- A Configuration section in the README, with every option of the daemon.

## 0.5.0 - 2026-12-05

### Added
- The settings file is created on the first run, with a comment for each setting.
- `jarvis-stt config reset` restores the defaults and keeps the old file as `config.toml.bak`.

## 0.4.0 - 2026-12-04

### Added
- `paste-keys = auto` (the default) pastes with Ctrl+Shift+V in terminals and Ctrl+V elsewhere. On KDE Wayland it detects the focused window.
- `jarvis-stt config` lists, reads and changes the settings in `~/.config/jarvis-stt/config.toml`.
- `--paste-keys` for `dictate` and `paste`; `--terminal` is now short for `ctrl+shift+v`.

## 0.3.0 - 2026-12-04

### Added
- `dictate --auto-stop [SECONDS]` stops after a silence (2 s by default).
- Stop and Cancel buttons in the Recording notification.

## 0.2.0 - 2026-12-04

### Added
- `jarvis-stt dictate`, for a keyboard shortcut: the first run records, the next one stops, transcribes and pastes into the focused window.
- `jarvis-stt info` shows whether the daemon is running.
- Usage guide and KDE Plasma guide.

## 0.1.1 - 2026-12-04

### Added
- `build.sh` creates a `.venv` and installs jarvis-stt into it, with the CUDA libraries when there is a GPU; `run.sh` runs it from there.

## 0.1.0 - 2026-12-04

### Added
- Local transcription with faster-whisper: European Portuguese, English and the other Whisper languages.
- Commands `transcribe`, `record`, `bench`, `paste` and `info`.
- `jarvis-stt serve`, an HTTP daemon that keeps the models in memory, shares the GPU with other programs and falls back to the CPU when it does not fit or fails. Optional token for use over the LAN.
- `jarvis-stt service install` runs the daemon at every login (Linux, systemd).
- An initial prompt for Whisper (`transcribe --prompt`).
