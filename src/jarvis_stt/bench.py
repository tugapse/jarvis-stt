"""
Benchmark models, devices and precisions on the same recordings, per language.

Each configuration runs in a fresh subprocess, so its GPU memory is measured on its own. For each
file: load time, warm latency (RTF), peak GPU memory, the text, WER against samples/expected.txt
(if given) and whether language detection got the language right.

    jarvis-stt bench samples/*.wav
    jarvis-stt bench samples/*.wav --configs ep-f16,turbo-f16
    jarvis-stt bench samples/*.wav --out bench-results.md

The language of a file comes from its name: ``*_en.wav`` or ``en-*.wav`` is English (any two-letter
code works), everything else is Portuguese. samples/expected.txt holds one ``file.wav<TAB>text``
per line (file name without folder).
"""

import argparse
import json
import os
import re
import subprocess
import sys
import threading
import time

from jarvis_stt.config import EP_MODEL as EP, TURBO_MODEL as TURBO

CONFIGS = {
    "ep-f16": (EP, "cuda", "float16"),
    "ep-i8f16": (EP, "cuda", "int8_float16"),
    "ep-cpu-i8": (EP, "cpu", "int8"),
    "turbo-f16": (TURBO, "cuda", "float16"),
    "turbo-i8f16": (TURBO, "cuda", "int8_float16"),
}


def file_language(path: str) -> str:
    """Language from the file name: ``…_en.wav`` (suffix) or ``en-….wav`` (prefix); default pt."""
    stem = os.path.splitext(os.path.basename(path))[0]
    m = re.search(r"_([a-z]{2})$", stem) or re.match(r"([a-z]{2})-", stem)
    return m.group(1) if m else "pt"


def normalize(text: str) -> str:
    text = re.sub(r"[^\w\s']", " ", text.lower())
    return " ".join(text.split())


def wer(reference: str, hypothesis: str) -> float:
    """Word error rate after lowercasing and removing punctuation (word-level edit distance)."""
    ref, hyp = normalize(reference).split(), normalize(hypothesis).split()
    if not ref:
        return 0.0 if not hyp else 1.0
    row = list(range(len(hyp) + 1))
    for i, r in enumerate(ref, 1):
        prev, row[0] = row[0], i
        for j, h in enumerate(hyp, 1):
            prev, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, prev + (r != h))
    return row[-1] / len(ref)


class PeakGpu:
    """Polls nvidia-smi in the background and keeps the highest used memory."""

    def __init__(self):
        from jarvis_stt.gpu import gpu_memory_mb

        self.read = gpu_memory_mb
        self.peak = self.read() or 0
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.thread.start()

    def run(self):
        while not self.stop.wait(0.2):
            self.peak = max(self.peak, self.read() or 0)


def worker(config: str, files: list[str]) -> None:
    """Runs one configuration and prints one JSON object per line."""
    from jarvis_stt.audio import load_audio
    from jarvis_stt.engine import Transcriber
    from jarvis_stt.gpu import gpu_memory_mb

    model, device, compute_type = CONFIGS[config]
    baseline = gpu_memory_mb() if device != "cpu" else None
    peak = PeakGpu() if baseline is not None else None
    t = Transcriber({"*": model}, device=device, compute_type=compute_type, verbose=False)
    t.model(model)
    print(json.dumps({"type": "load", "load_s": t.load_times[model],
                      "vram_mb": (gpu_memory_mb() - baseline) if baseline is not None else None}), flush=True)
    for path in files:
        audio = load_audio(path)
        language = file_language(path)
        t.transcribe(audio, language)  # warm-up on this file
        r = t.transcribe(audio, language)
        t0 = time.monotonic()
        detected, probability = t.detect(audio)
        print(json.dumps({"type": "file", "file": os.path.basename(path), "language": language,
                          "text": r.text, "seconds": r.transcribe_s, "duration": r.duration_s,
                          "detected": detected, "probability": probability,
                          "detect_s": time.monotonic() - t0}), flush=True)
    if peak:
        print(json.dumps({"type": "peak", "vram_mb": peak.peak - baseline}), flush=True)


def run_config(config: str, files: list[str]) -> dict:
    proc = subprocess.run([sys.executable, "-m", "jarvis_stt.bench", "--worker", config, *files],
                          capture_output=True, text=True)
    result = {"config": config, "files": [], "error": None}
    for line in proc.stdout.splitlines():
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        if item["type"] == "file":
            result["files"].append(item)
        else:
            result[item["type"]] = item
    if proc.returncode != 0:
        result["error"] = proc.stderr.strip().splitlines()[-1] if proc.stderr.strip() else f"exit {proc.returncode}"
    return result


def load_expected(files: list[str]) -> dict[str, str]:
    expected = {}
    for folder in {os.path.dirname(f) or "." for f in files}:
        path = os.path.join(folder, "expected.txt")
        if os.path.exists(path):
            with open(path, encoding="utf-8") as fh:
                for line in fh:
                    if "\t" in line:
                        name, text = line.rstrip("\n").split("\t", 1)
                        expected[name.strip()] = text.strip()
    return expected


def report(results: list[dict], expected: dict[str, str]) -> str:
    out = ["## Summary", "",
           "| config | load s | VRAM MB (loaded / peak) | language | RTF (warm) | WER | detection ok | detect s |",
           "|---|---|---|---|---|---|---|---|"]
    for res in results:
        load = res.get("load", {})
        vram = "/".join(str(v) for v in (load.get("vram_mb"), res.get("peak", {}).get("vram_mb")) if v is not None) or "cpu"
        if res["error"]:
            out.append(f"| {res['config']} | error: {res['error']} | | | | | | |")
            continue
        for language in sorted({f["language"] for f in res["files"]}):
            files = [f for f in res["files"] if f["language"] == language]
            rtf = sum(f["seconds"] for f in files) / max(sum(f["duration"] for f in files), 1e-9)
            scored = [wer(expected[f["file"]], f["text"]) for f in files if f["file"] in expected]
            wer_s = f"{100 * sum(scored) / len(scored):.1f}%" if scored else "-"
            ok = sum(f["detected"] == language for f in files)
            detect_s = sum(f["detect_s"] for f in files) / len(files)
            out.append(f"| {res['config']} | {load.get('load_s', 0):.1f} | {vram} | {language} | {rtf:.3f} | "
                       f"{wer_s} | {ok}/{len(files)} | {detect_s:.2f} |")
    out += ["", "## Texts", ""]
    names = sorted({f["file"] for res in results for f in res["files"]})
    for name in names:
        out.append(f"### {name}")
        if name in expected:
            out.append(f"- **expected**: {expected[name]}")
        for res in results:
            for f in res["files"]:
                if f["file"] == name:
                    out.append(f"- **{res['config']}** ({f['seconds']:.2f} s, detected {f['detected']} "
                               f"p={f['probability']:.2f}): {f['text']}")
        out.append("")
    return "\n".join(out)


def add_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("files", nargs="+")
    parser.add_argument("--configs", default=",".join(CONFIGS), help=f"comma-separated, from: {', '.join(CONFIGS)}")
    parser.add_argument("--out", default="bench-results.md")


def run(args: argparse.Namespace) -> int:
    configs = [c.strip() for c in args.configs.split(",") if c.strip()]
    unknown = [c for c in configs if c not in CONFIGS]
    if unknown:
        print(f"unknown configs: {', '.join(unknown)} (known: {', '.join(CONFIGS)})", file=sys.stderr)
        return 2
    results = []
    for config in configs:
        print(f"→ {config} …", file=sys.stderr, flush=True)
        t0 = time.monotonic()
        results.append(run_config(config, args.files))
        print(f"  done in {time.monotonic() - t0:.0f} s" + (f" — {results[-1]['error']}" if results[-1]["error"] else ""),
              file=sys.stderr)
    text = report(results, load_expected(args.files))
    print(text)
    with open(args.out, "w", encoding="utf-8") as fh:
        fh.write(f"# Benchmark {time.strftime('%Y-%m-%d %H:%M')}\n\n{text}\n")
    print(f"\nWritten to {args.out}", file=sys.stderr)
    return 0


if __name__ == "__main__":  # worker mode: python -m jarvis_stt.bench --worker CONFIG FILES…
    _parser = argparse.ArgumentParser()
    _parser.add_argument("--worker", required=True)
    _parser.add_argument("files", nargs="+")
    _args = _parser.parse_args()
    worker(_args.worker, _args.files)
