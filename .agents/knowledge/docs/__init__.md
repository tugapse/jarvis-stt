# jarvis_stt (`jarvis_stt/__init__.py`)

This file defines the package version for `jarvis-stt`, providing a fallback version if the package is not installed in the current environment.

## Look here to
- How do I check the installed version of `jarvis-stt`?
- Where is the package version defined for `jarvis_stt`?
- What is the default version if the package is not installed?

## Not here
- Speech-to-text functionality: handled by modules within the package.
- Desktop dictation logic: likely in `desktop/__init__.py`.

## How it works
1. The code attempts to retrieve the version of the "jarvis-stt" package using `importlib.metadata.version("jarvis-stt")`.
2. If `PackageNotFoundError` is raised (indicating execution from a source tree), `__version__` is explicitly set to `"0.0.0"`.

### Determining Package Version
The primary flow checks for the installed package version; if not found, it defaults to "0.0.0".

## Changing it
No extension points: change the code directly.

## Contracts & pitfalls
- The package version relies on `importlib.metadata` being available and correctly resolving the installed package name "jarvis-stt".
- If running from a source tree, the version will always be `"0.0.0"` unless the package is installed via pip.

## Configuration
No configuration.
