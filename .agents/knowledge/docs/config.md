# jarvis_stt/config.py

This file defines default configuration constants for the Speech-to-Text (STT) component, including model names, sample rates, and compute precision settings.

## Look here to
- change the default audio sample rate expected by Whisper
- specify a different default model for Portuguese (`pt`)
- set a new default compute precision when running on CUDA or CPU
- override the default model used for languages not explicitly listed in `LANGUAGE_MODELS`

## Not here
- The specific implementation details of the Whisper models: these are referenced by names like `EP_MODEL` and `TURBO_MODEL`.
- Benchmarking procedures: these are handled in `[bench.py](/bench.md)`.

## How it works
Definitions only: no runtime flow. This file defines static configuration constants used by the STT process.

## Changing it
### Changing the default model for a specific language
1. Modify the `LANGUAGE_MODELS` dictionary in `config.py`.
2. Add or update the language code key (e.g., `"es"`).
3. Assign the desired model string (e.g., `"new-model-name"`) as the value.

### Changing the default compute precision
1. Modify `DEFAULT_COMPUTE_CUDA` or `DEFAULT_COMPUTE_CPU` in `config.py`.
2. Set the new precision string (e.g., `"float16"`).
3. Ensure any downstream code expecting these values handles the change correctly.

## Contracts & pitfalls
- `LANGUAGE_MODELS["*"]` acts as a catch-all for any language not explicitly defined.
- The choice between `EP_MODEL` and `TURBO_MODEL` is provisional and depends on benchmarking results.
- The `SAMPLE_RATE` is hardcoded to 16000, which is what Whisper expects.

## Configuration
No configuration.
