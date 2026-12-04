"""Defaults. A user config file (per-OS config folder) comes with the daemon."""

SAMPLE_RATE = 16000  # what Whisper expects: 16 kHz mono

EP_MODEL = "inesc-id/WhisperLv3-EP-X-CPP"  # INESC-ID, fine-tuned on 425 h of PT-PT, CTranslate2
TURBO_MODEL = "large-v3-turbo"  # generic multilingual (faster-whisper alias)

# Precision when no --compute-type is given. int8_float16 on the GPU (provisional, until the
# benchmark): next to Jarvis' LLM (~2.3 GB) both models fit only like this (EP 1.8 GB + turbo 1.1 GB
# vs 3.7 + 2.05 GB in float16, which forces swapping models on every auto request).
DEFAULT_COMPUTE_CUDA = "int8_float16"
DEFAULT_COMPUTE_CPU = "int8"

# Language code -> model. "*" is used for every other language and to detect the language.
# Adding a language = adding a line (any language Whisper knows, or a dedicated fine-tune).
# Provisional: the benchmark decides whether "en" (and "*") stays on turbo or uses EP_MODEL too.
LANGUAGE_MODELS = {
    "pt": EP_MODEL,
    "*": TURBO_MODEL,
}
