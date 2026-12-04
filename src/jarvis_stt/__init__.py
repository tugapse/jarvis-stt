"""Local speech-to-text with faster-whisper: desktop dictation and voice input for Jarvis."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("jarvis-stt")
except PackageNotFoundError:  # running from a source tree that is not installed
    __version__ = "0.0.0"
