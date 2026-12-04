"""Defaults. A user config file (per-OS config folder) comes with the daemon."""

SAMPLE_RATE = 16000  # what Whisper expects: 16 kHz mono

EP_MODEL = "inesc-id/WhisperLv3-EP-X-CPP"  # INESC-ID, fine-tuned on 425 h of PT-PT, CTranslate2
TURBO_MODEL = "large-v3-turbo"  # generic multilingual (faster-whisper alias)

# Language code -> model. "*" is used for every other language and to detect the language.
# Adding a language = adding a line (any language Whisper knows, or a dedicated fine-tune).
# Provisional: the benchmark decides whether "en" (and "*") stays on turbo or uses EP_MODEL too.
LANGUAGE_MODELS = {
    "pt": EP_MODEL,
    "*": TURBO_MODEL,
}
