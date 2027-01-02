# Benchmark Runner (`bench.py`)

This file orchestrates the benchmarking of different STT models, devices, and precisions against a set of audio files, generating a detailed Markdown report.

## Look here to
- How to specify which model configurations (e.g., `ep-f16`, `turbo-i8f16`) to test.
- Where to find the logic for calculating Word Error Rate (WER) between reference and hypothesis texts.
- How to run the benchmark in a separate worker subprocess for isolated GPU memory measurement.
- How to load expected text transcriptions from `expected.txt` files associated with the input audio files.

## Not here
- The specific implementation details of the STT models or the `Transcriber` class ([engine.md](/jarvis_stt/engine.md)).
- The low-level GPU memory polling mechanism ([gpu.md](/jarvis_stt/gpu.md)).
- The audio loading mechanism ([audio.md](/jarvis_stt/audio.md)).

## How it works
### Running the main benchmark flow
1. `run(args)` is called, parsing command-line arguments for files and configurations.
2. It iterates through each requested `config`, calling `run_config(config, args.files)`.
3. `run_config` executes the benchmark worker via `subprocess.run`, passing the configuration and files to `worker`.
4. The `worker` function runs the specified model configuration, performing load time measurement, transcribing each file, and reporting results as JSON lines.
5. `run_config` collects these JSON lines, handling potential errors.
6. After all configurations run, `load_expected(args.files)` gathers reference texts from local `expected.txt` files.
7. `report(results, expected)` compiles all collected results and expected texts into the final Markdown string.
8. `run` writes this Markdown string to the file specified by `args.out`.

### Worker execution flow
1. `worker(config, files)` is executed, which retrieves the model, device, and compute type from `CONFIGS`.
2. It initializes a `Transcriber` instance and a `PeakGpu` monitor if running on CUDA.
3. It prints a JSON object indicating model load time and initial VRAM usage.
4. For each `path` in `files`:
    a. `load_audio(path)` loads the audio.
    b. `file_language(path)` determines the language from the filename.
    c. `t.transcribe(audio, language)` performs a warm-up transcription.
    d. `t.transcribe(audio, language)` performs the actual transcription, capturing results.
    e. `t.detect(audio)` runs language detection, and the results are printed as a JSON object.
5. If a `PeakGpu` monitor was active, a final JSON object reporting peak VRAM usage is printed.

## Changing it
### Adding a new model configuration
1. Define the new model/device/compute_type tuple.
2. Add an entry to the `CONFIGS` dictionary in `bench.py`.
3. Update the help string in `add_arguments` to reflect the new configuration name.

### Changing how language is determined
1. Modify the regular expressions within `file_language(path)` to match new naming conventions.
2. Ensure the fallback language ("pt") is appropriate for the new naming scheme.

## Contracts & pitfalls
- The language detection relies strictly on filename patterns (`*_en.wav` or `en-*.wav`); anything else defaults to Portuguese ("pt").
- The `wer` function assumes that if a reference text is provided in `expected.txt`, the corresponding hypothesis text from the transcription will be available for comparison.
- The `PeakGpu` class relies on the external `nvidia-smi` command being available and accessible by the subprocesses.
- The `run_config` function assumes that the worker subprocess will print valid JSON objects for every relevant event (`load`, `file`, `peak`).

## Configuration
No configuration.
