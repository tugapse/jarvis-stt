"""GPU helpers: make the CUDA 12 libraries from the nvidia-* pip packages loadable, read GPU memory."""

import ctypes
import glob
import os
import subprocess
import sys

_preloaded = False


def preload_cuda_libs() -> None:
    """Loads cuBLAS/cuDNN for CUDA 12 from the ``nvidia-*-cu12`` pip packages, if installed.

    The ctranslate2 wheels load ``libcublas.so.12`` / ``cublas64_12.dll`` (and cuDNN 9 on Linux) at
    run time; the system may have another CUDA version or none. Linux: load the .so files by path
    with RTLD_GLOBAL, so the later dlopen by soname finds them. Windows: add the DLL folders to the
    search path and load them. Either way nobody has to set LD_LIBRARY_PATH or PATH.
    """
    global _preloaded
    if _preloaded:
        return
    _preloaded = True
    try:
        import nvidia  # namespace package of nvidia-cublas-cu12 / nvidia-cudnn-cu12
    except ImportError:
        return
    windows = sys.platform == "win32"
    pending = []
    for root in nvidia.__path__:
        for sub in ("cuda_nvrtc", "cublas", "cudnn"):
            if windows:
                folder = os.path.join(root, sub, "bin")
                if os.path.isdir(folder):
                    os.add_dll_directory(folder)
                    pending += sorted(glob.glob(os.path.join(folder, "*.dll")))
            else:
                pending += sorted(glob.glob(os.path.join(root, sub, "lib", "lib*.so.*")))
    mode = 0 if windows else ctypes.RTLD_GLOBAL
    # The libraries depend on each other: retry the ones that failed until nothing more loads.
    while pending:
        failed = []
        for path in pending:
            try:
                ctypes.CDLL(path, mode=mode)
            except OSError:
                failed.append(path)
        if len(failed) == len(pending):
            break
        pending = failed


def cuda_device_count() -> int:
    preload_cuda_libs()
    try:
        import ctranslate2

        return ctranslate2.get_cuda_device_count()
    except Exception:
        return 0


def gpu_memory_info() -> tuple[int, int] | None:
    """(used, total) memory of the first GPU in MB from nvidia-smi (whole GPU, all processes)."""
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=memory.used,memory.total", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=5)
        if out.returncode != 0:
            return None
        used, total = (int(x) for x in out.stdout.splitlines()[0].split(","))
        return used, total
    except (OSError, ValueError, IndexError, subprocess.TimeoutExpired):
        return None


def gpu_memory_mb() -> int | None:
    """Used memory of the first GPU in MB (whole GPU, not just this process)."""
    info = gpu_memory_info()
    return info[0] if info else None


def gpu_free_mb() -> int | None:
    info = gpu_memory_info()
    return info[1] - info[0] if info else None
