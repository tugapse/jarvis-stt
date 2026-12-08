# GNOME on Wayland (Ubuntu)

Checked on Ubuntu 24.04, GNOME 46, Wayland session (Ubuntu's default).

## How pasting works

`dictate` and `paste` do not type the text key by key (that breaks accents with a Portuguese
layout). They:

1. put the text in the clipboard with `wl-copy` (wl-clipboard);
2. press Ctrl+V on a virtual keyboard created on `/dev/uinput`;
3. put the previous clipboard back (`wl-paste`).

Terminals (GNOME Terminal, Ptyxis, Console) paste with Ctrl+Shift+V. With `paste-keys = auto`
(the default) jarvis-stt picks the keys from the focused window, but GNOME does not tell Wayland
clients which window has the focus. jarvis-stt therefore brings its own small GNOME Shell
extension, **jarvis-stt active window** (`jarvis-stt@tugapse.github.io`), that answers that one
question over D-Bus. `jarvis-stt setup paste` installs and enables it (see below); GNOME loads it
at the **next login**.

Check it: run the command below and focus a terminal within 3 seconds; it prints the window's
class and `paste keys (auto): ctrl+shift+v`:

```bash
jarvis-stt config active-window
```

Without the extension (not installed yet, before logging in again, or user extensions turned off
in the Extensions app) `auto` means **Ctrl+V**, and the journal says the extension does not answer.
Then make a separate shortcut with `--terminal` (see below), or set `paste-keys` once:

```bash
jarvis-stt config set paste-keys ctrl+shift+v   # every paste uses Ctrl+Shift+V
```

## Requirements

Pasting needs **wl-clipboard** and **write access to `/dev/uinput`** (on Ubuntu it belongs to
root only); spotting terminals needs the **jarvis-stt GNOME Shell extension**. One command sets up
all three; it shows the root commands, asks, and runs them with sudo:

```bash
jarvis-stt setup paste            # --check: only report; --yes: do not ask
```

It installs `wl-clipboard`, adds the udev rule `KERNEL=="uinput", GROUP="input", MODE="0660"`,
adds you to the `input` group (effective at the next login) and gives you an ACL on
`/dev/uinput`, so pasting works right away without logging out. It also writes the extension to
`~/.local/share/gnome-shell/extensions/jarvis-stt@tugapse.github.io` and adds it to GNOME's
enabled extensions (no root); log out and in once so GNOME loads it. After an upgrade, run it
again: it updates the extension when it changed.

To remove the extension: `gnome-extensions uninstall jarvis-stt@tugapse.github.io`.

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

- *Text injection: unavailable … cannot open /dev/uinput* or *wl-copy not found*: run
  `jarvis-stt setup paste`.
- The notification shows the text but nothing is pasted: the window lost the focus while
  recording, or it is a terminal and the extension does not answer (`jarvis-stt config
  active-window`; `jarvis-stt setup paste`, then log out and in; or the `--terminal` shortcut).
- A terminal gets Ctrl+V although the extension answers: add the `class` that
  `jarvis-stt config active-window` prints to `terminal-apps`.
