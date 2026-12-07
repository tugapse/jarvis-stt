# GNOME on Wayland (Ubuntu)

Checked on Ubuntu 24.04, GNOME 46, Wayland session (Ubuntu's default).

## How pasting works

`dictate` and `paste` do not type the text key by key (that breaks accents with a Portuguese
layout). They:

1. put the text in the clipboard with `wl-copy` (wl-clipboard);
2. press Ctrl+V on a virtual keyboard created on `/dev/uinput`;
3. put the previous clipboard back (`wl-paste`).

GNOME does not tell Wayland clients which window has the focus, so `paste-keys = auto` always
means **Ctrl+V** here. Terminals (GNOME Terminal, Ptyxis, Console) paste with Ctrl+Shift+V: for
them, make a separate shortcut with `--terminal` (see below), or set `paste-keys` once:

```bash
jarvis-stt config set paste-keys ctrl+shift+v   # every paste uses Ctrl+Shift+V
```

## Requirements

- **wl-clipboard**:

  ```bash
  sudo apt install wl-clipboard
  ```

- **Write access to `/dev/uinput`**. On Ubuntu it belongs to root only (`crw------- root root`).
  Allow the `input` group and join it:

  ```bash
  echo 'KERNEL=="uinput", GROUP="input", MODE="0660"' | sudo tee /etc/udev/rules.d/60-uinput.rules
  sudo usermod -aG input "$USER"
  sudo udevadm control --reload && sudo udevadm trigger /dev/uinput
  # log out and in again (new group)
  ```

  Check: `ls -l /dev/uinput` shows `crw-rw---- root input` and `id -nG` lists `input`.

`jarvis-stt info` then shows `Text injection: gnome-wayland (wl-clipboard + uinput)`.

Test it: run the command below, click into a text editor within 3 seconds, and the sentence
appears with its accents:

```bash
jarvis-stt paste --test                # Ctrl+V
jarvis-stt paste --test --terminal     # Ctrl+Shift+V, for a terminal
```

## Create the dictation shortcut

First find the full path of the command (the shortcut does not get your shell's PATH):

```bash
command -v jarvis-stt      # e.g. /home/me/.local/bin/jarvis-stt
```

Then, in **Settings → Keyboard → Keyboard Shortcuts → View and Customize Shortcuts → Custom
Shortcuts**, click **+** (or **Add Shortcut**), give it a name, the command (full path, one line)
and the keys.

Or from a terminal, with `gsettings` (this replaces the list of custom shortcuts: add your
existing ones to it, `gsettings get org.gnome.settings-daemon.plugins.media-keys custom-keybindings`):

```bash
base=/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings
gsettings set org.gnome.settings-daemon.plugins.media-keys custom-keybindings "['$base/dictate-pt/']"
schema=org.gnome.settings-daemon.plugins.media-keys.custom-keybinding:$base/dictate-pt/
gsettings set "$schema" name 'Dictate (PT)'
gsettings set "$schema" command "$HOME/.local/bin/jarvis-stt dictate --language pt"
gsettings set "$schema" binding '<Super><Alt>d'
```

Suggested shortcuts (Super+D is taken by GNOME: it hides all windows):

| Name | Command | Shortcut (suggestion) |
|---|---|---|
| Dictate (PT) | `…/jarvis-stt dictate --language pt` | Super+Alt+D |
| Dictate into a terminal | `…/jarvis-stt dictate --language pt --terminal` | Super+Alt+T |
| Dictate (EN) | `…/jarvis-stt dictate --language en` | Super+Alt+E |
| Cancel dictation | `…/jarvis-stt dictate --cancel` | Super+Alt+C |

Any of the dictate shortcuts stops a recording in progress: the second press only signals the
first one, so the options of the **first** press are the ones used.

## Use

1. Click where the text should go.
2. Press **Super+Alt+D**: notification "Recording (pt)…".
3. Speak, then press **Super+Alt+D** again: "Transcribing…", then the text is pasted.

The output of commands started by shortcuts goes to the user journal:

```bash
journalctl --user -f | grep -i jarvis
```

## Troubleshooting

- *Text injection: unavailable … cannot open /dev/uinput*: the udev rule or the `input` group is
  missing, or you have not logged in again since joining it.
- *wl-copy not found*: `sudo apt install wl-clipboard`.
- The notification shows the text but nothing is pasted: the window lost the focus while
  recording, or it is a terminal (use the `--terminal` shortcut).
