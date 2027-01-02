# jarvis_stt/service.py (`service.py`)

This file manages the installation, uninstallation, and status checking of the `jarvis-stt` daemon as a systemd user service on Linux.

## Look here to
- How do I install or uninstall the `jarvis-stt` daemon service?
- Where is the systemd unit file written when using `jarvis-stt service install`?
- How can I check the current running status of the `jarvis-stt` service?
- What are the required environment variables for the service to run correctly?

## Not here
- The actual logic for the speech-to-text serving process itself: this is handled by `jarvis_stt serve`.
- Configuration defaults for the service parameters: these are passed via command-line arguments to `install`.
- GPU memory management logic: this is referenced via `gpu_headroom` which relates to settings in [gpu.md](/jarvis_stt/gpu.md).

## How it works
### Installing the service
1. `install()` is called, which first calls `_check_supported()` to verify the environment is Linux and `systemctl` exists.
2. `unit_path()` determines the location for the systemd unit file.
3. `unit_text()` constructs the service file content, incorporating provided host, port, token, idle_unload, and gpu_headroom values into environment variables.
4. The unit file is written to disk at the path returned by `unit_path()`, and permissions are set (0o600 if a token is provided).
5. `_systemctl("daemon-reload")` is called to make the systemd manager aware of the new file.
6. If `start` is true, `_systemctl("enable", UNIT_NAME)` and `_systemctl("restart", UNIT_NAME)` are called.

### Uninstalling the service
1. `uninstall()` is called, which first calls `_check_supported()`.
2. `_systemctl("disable", "--now", UNIT_NAME, check=False)` stops and disables the service.
3. The unit file is deleted from the path returned by `unit_path()`.
4. `_systemctl("daemon-reload")` is called.

### Checking service status
1. `status()` calls `_systemctl("status", "--no-pager", "--lines=5", UNIT_NAME, check=False)` to retrieve the status output.
2. If the command succeeds, the stripped output is returned; otherwise, a message indicating the service is not installed is returned.

## Changing it
### Modifying service startup parameters
1. Update the command-line arguments accepted by `add_arguments` in `service.py`.
2. Update the logic within `unit_text` to correctly incorporate the new argument into the `env` dictionary.
3. Ensure any necessary defaults are handled in `unit_text` or `install` to maintain backward compatibility.

### Changing the service execution command
1. Modify the `ExecStart` line within `unit_text` to point to a different executable or script.
2. If the new executable requires different environment variables, update the `env` dictionary construction in `unit_text`.

## Contracts & pitfalls
- The service installation is strictly limited to Linux systems where `systemctl` is available.
- The unit file permissions are set to 0o600 if a `--token` is provided, as the token is treated as a secret.
- `_systemctl` calls will raise `ServiceError` if `check=True` and the systemctl command fails, halting the installation/operation.
- The `install` function calls `_systemctl("restart", UNIT_NAME)` to ensure the service picks up configuration changes immediately after writing the unit file.

## Configuration
No configuration.
