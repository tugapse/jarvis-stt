# GPU Helpers (`jarvis_stt/gpu.py`)

This file provides utilities for loading CUDA libraries dynamically and querying GPU memory statistics using `nvidia-smi`.

## Look here to
- How do I ensure CUDA 12 libraries are loaded correctly for `ctranslate2`?
- Where can I find the used and total memory of the first GPU?
- How do I check if any CUDA devices are available via `ctranslate2`?
- What is the process for loading CUDA libraries on Windows versus Linux?

## Not here
- The specific implementation details of `ctranslate2`'s CUDA interaction are handled within the `ctranslate2` library itself.
- The definition of the `nvidia` namespace package structure is external to this file.

## How it works
### Preloading CUDA Libraries
1. Check the global flag `_preloaded`. If true, exit immediately.
2. Attempt to import the `nvidia` namespace package. If this fails, exit.
3. Determine if the system is Windows (`sys.platform == "win32"`).
4. Iterate through paths found in `nvidia.__path__` for subdirectories "cuda_nvrtc", "cublas", and "cudnn".
5. If Windows, add the `bin` folder to the DLL search path using `os.add_dll_directory` and collect all `.dll` files.
6. If not Windows, collect all `.so.*` files from the `lib` subdirectory.
7. Initialize the loading mode (`ctypes.RTLD_GLOBAL` for Linux, `0` for Windows).
8. Enter a loop that continues as long as there are pending libraries:
    a. Attempt to load every pending path using `ctypes.CDLL(path, mode=mode)`.
    b. Collect paths that raise an `OSError` into a `failed` list.
    c. If `failed` contains all pending paths, break the loop.
    d. Otherwise, set `pending = failed` and continue.

### Querying GPU Memory
1. Call `preload_cuda_libs()` to ensure libraries are loaded before querying.
2. Execute the external command `nvidia-smi --query-gpu=memory.used,memory.total --format=csv,noheader,nounits`.
3. If the command returns a non-zero exit code, return `None`.
4. Parse the output string to extract `used` and `total` memory values as integers.
5. Return the tuple `(used, total)`.

## Changing it
### Modifying the CUDA Library Loading Strategy
1. Modify the logic within `preload_cuda_libs` to change the collection of library paths (e.g., changing `sub` values or directory structures).
2. If changing the loading mode, update the `mode` variable assignment based on `sys.platform`.
3. If changing the retry mechanism, alter the loop condition or the way `failed` paths are handled in `preload_cuda_libs`.

### Changing the `nvidia-smi` Query Parameters
1. Modify the arguments passed to `subprocess.run` in `gpu_memory_info` to change the queried metrics (e.g., changing `memory.used,memory.total` to something else).
2. Update the parsing logic in `gpu_memory_info` to correctly handle the new CSV format returned by `nvidia-smi`.

## Contracts & pitfalls
- `preload_cuda_libs` relies on the `nvidia` namespace package being present in the environment if CUDA libraries are to be loaded.
- The library loading loop in `preload_cuda_libs` is designed to retry failed loads until a stable state is reached; breaking this loop prematurely can lead to missing dependencies.
- `gpu_memory_info` assumes `nvidia-smi` is available in the system PATH and that the output format remains consistent (CSV, no header, no units).
- `gpu_memory_mb` and `gpu_free_mb` rely on `gpu_memory_info` returning a non-None tuple; if it returns `None`, the corresponding function returns `None`.

## Configuration
No configuration.
