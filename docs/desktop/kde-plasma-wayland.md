# KDE Plasma 6 on Wayland

Checked on Arch Linux, Plasma 6.7, Wayland session.

## How pasting works

`dictate` and `paste` do not type the text key by key (that breaks accents with a Portuguese
layout). They:

1. put the text in the clipboard through Klipper's D-Bus API (`qdbus6 org.kde.klipper …`);
2. press Ctrl+V on a virtual keyboard created on `/dev/uinput`, or Ctrl+Shift+V when the focused
   window is a terminal (`paste-keys = auto`, see [usage](../usage.md#paste-keys-terminals));
3. put the previous clipboard back.

To find the focused window, jarvis-stt loads a one-line KWin script through KWin's D-Bus scripting
API (`org.kde.KWin /Scripting`) that reports the window class back over the session bus, then
unloads it. Nothing to install or enable; `jarvis-stt config active-window` shows what it sees.

Requirements (`jarvis-stt setup paste` checks and installs them):

- **Klipper** running (the Plasma clipboard, on by default) and `qdbus6` (package `qt6-tools`
  on Arch, `qdbus-qt6` on Debian/Ubuntu).
- **Write access to `/dev/uinput`**. Check:

  ```bash
  ls -l /dev/uinput         # a "+" at the end means an ACL
  getfacl -p /dev/uinput    # look for user:<you>:rw-
  ```

  On Arch with systemd-logind the logged-in user often has the ACL already. Otherwise:

  ```bash
  echo 'KERNEL=="uinput", GROUP="input", MODE="0660"' | sudo tee /etc/udev/rules.d/60-uinput.rules
  sudo usermod -aG input "$USER"
  sudo udevadm control --reload && sudo udevadm trigger /dev/uinput
  # log out and in again (new group)
  ```

Test it: run the command below, click into a text editor (Kate) within 3 seconds, and the
sentence appears with its accents:

```bash
jarvis-stt paste --test                # into Konsole too: Ctrl+Shift+V is picked by itself
jarvis-stt paste --test --terminal     # force Ctrl+Shift+V
```

## Create the dictation shortcut

First find the full path of the command (the shortcut does not always get your shell's PATH):

```bash
command -v jarvis-stt      # e.g. /home/me/.local/bin/jarvis-stt
```

Then, in **System Settings → Keyboard → Shortcuts**:

1. Click **Add New** (bottom of the list) → **Command or Script…**
2. Command: `/home/me/.local/bin/jarvis-stt dictate --language pt` (your path from above).
   Name: `Dictate (PT)`. Click **Add**. Type the command on one line: a line break pasted along
   with it becomes part of the program name, and the shortcut fails with "Could not find the
   program '…/jarvis-stt'".
3. The new entry is selected: click **Add custom shortcut** and press the keys, e.g. **Meta+D**.
4. **Apply**.

Repeat for the variants you want, for example:

| Name | Command | Shortcut (suggestion) |
|---|---|---|
| Dictate (PT) | `…/jarvis-stt dictate --language pt` | Meta+D |
| Dictate (EN) | `…/jarvis-stt dictate --language en` | Meta+Alt+D |
| Dictate, stop on silence | `…/jarvis-stt dictate --language pt --auto-stop` | Meta+Alt+S |
| Cancel dictation | `…/jarvis-stt dictate --cancel` | Meta+Ctrl+D |

Any of the dictate shortcuts stops a recording in progress: the second press only signals the
first one, so the options of the **first** press (language, auto-stop) are the ones used. No separate shortcut
is needed for terminals: Konsole and the other known terminals get Ctrl+Shift+V by themselves. Check
that the keys are not already taken (the dialog warns you).

Plasma keeps these shortcuts as `.desktop` files in `~/.local/share/applications/`
(`net.local.*.desktop`) with the keys in `~/.config/kglobalshortcutsrc`: to change a command
later, edit it in the same Shortcuts page. Editing the `.desktop` file by hand is not enough:
KWin keeps the command it registered until you log out and in again.

## Use

1. Click where the text should go.
2. Press **Meta+D**: notification "Recording (pt)…".
3. Speak, then press **Meta+D** again (or click the notification): "Transcribing…", then the text
   is pasted and shown in a notification. With `--auto-stop` it stops by itself when you go quiet.

The output of commands started by shortcuts goes to the user journal:

```bash
journalctl --user -f | grep -i jarvis
```
