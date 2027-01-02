# jarvis_stt/setup.py (`setup.py`)

This file manages the prerequisites required for the text pasting functionality, checking for necessary system packages and file permissions for `/dev/uinput`.

## Look here to
- check if the system has the necessary clipboard tools (wl-clipboard or qdbus) installed for pasting
- determine if the current user has write access to `/dev/uinput`
- run the setup process to install missing dependencies or configure udev rules
- see the command-line interface arguments for running the setup check or applying fixes

## Not here
- The specific desktop environment detection logic: handled by [desktop/__init__.md](/desktop/__init__.md).
- The main command execution logic: handled by [cli.md](/cli.md).
- The core dictation functionality: handled by [dictate.md](/dictate.md).

## How it works
### Checking for setup requirements
1. `paste_steps()` is called, which first calls `detect()` from `jarvis_stt.desktop` to determine the current desktop environment.
2. It validates that the environment is Linux, running Wayland, and is either KDE or GNOME.
3. Based on the desktop, it calls `_package_step` to check for the required clipboard tool (`wl-copy` for GNOME, `qdbus` for KDE).
4. It calls `_uinput_step(user)` to check for `/dev/uinput` writability.
5. `paste_steps` returns a list of `Step` objects detailing all missing requirements.

### Running the setup application
1. `cmd_paste(args)` is the entry point, calling `paste_steps(desktop)` to get the requirements.
2. If steps are found, it prints the required actions.
3. If `args.check` is set, it returns 1 immediately.
4. If `args.yes` is not set, it prompts the user for confirmation unless stdin is not a TTY.
5. `apply(steps)` iterates through the steps, prepending `sudo` if not already root (`_as_root`), and executes the commands using `subprocess.run`.
6. If `apply` succeeds, it calls `paste_steps(desktop)` again to check for any remaining issues and returns 0 or 1 accordingly.

## Changing it
### Changing supported desktop environments
1. Modify the check within `paste_steps` to include new desktop environment strings.
2. Update the logic inside `paste_steps` to determine which tool check (`_package_step`) to run for the new environment.

### Modifying package manager support
1. Add a new entry to the `PACKAGE_MANAGERS` dictionary, including the correct installation command and package mapping.
2. Ensure the new package manager is discoverable by `shutil.which()` or update `package_manager()` if necessary.

## Contracts & pitfalls
- The setup relies on `jarvis_stt.desktop.detect()` returning a valid desktop object matching the expected OS/Session/Desktop types.
- The `_uinput_step` notes that ACL changes are temporary until rebooting, and the group membership change requires a user relogin to take full effect.
- `apply` assumes that if a command fails (non-zero return code), the setup process should halt for that step.
- The `cmd_paste` function requires interactive input unless `--yes` is provided, and it will exit with 1 if input is not available and `--yes` is absent.

## Configuration
No configuration.
