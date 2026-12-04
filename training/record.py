"""
Record the benchmark/training phrases from training/prompts.tsv.

    python training/record.py              # list the exercises and which are recorded
    python training/record.py ex_3_pt      # show the text, record until Enter, save
    python training/record.py --next       # the next exercise not recorded yet

Saves training/recordings/<id>.wav (16 kHz mono) and keeps training/recordings/expected.txt in
step, so `jarvis-stt bench training/recordings/*.wav` scores the recordings. Ctrl+C cancels at any
point without saving. Works from any folder.
"""

import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROMPTS = os.path.join(HERE, "prompts.tsv")
RECORDINGS = os.path.join(HERE, "recordings")
EXPECTED = os.path.join(RECORDINGS, "expected.txt")
MAX_SECONDS = 120

try:
    import jarvis_stt  # noqa: F401
except ImportError:  # not installed: use the source tree next to this folder
    sys.path.insert(0, os.path.join(HERE, "..", "src"))


def load_prompts() -> dict[str, tuple[str, str]]:
    prompts = {}
    with open(PROMPTS, encoding="utf-8") as fh:
        for line in fh:
            if line.strip() and not line.startswith("#"):
                ex_id, kind, text = line.rstrip("\n").split("\t", 2)
                prompts[ex_id.strip()] = (kind.strip(), text.strip())
    return prompts


def wav_path(ex_id: str) -> str:
    return os.path.join(RECORDINGS, f"{ex_id}.wav")


def update_expected(ex_id: str, text: str) -> None:
    lines = {}
    if os.path.exists(EXPECTED):
        with open(EXPECTED, encoding="utf-8") as fh:
            for line in fh:
                if "\t" in line:
                    name, ref = line.rstrip("\n").split("\t", 1)
                    lines[name] = ref
    lines[f"{ex_id}.wav"] = text
    with open(EXPECTED, "w", encoding="utf-8") as fh:
        for name in sorted(lines, key=lambda n: [int(p) if p.isdigit() else p for p in n.replace(".", "_").split("_")]):
            fh.write(f"{name}\t{lines[name]}\n")


def list_exercises(prompts: dict) -> None:
    done = 0
    for ex_id, (kind, text) in prompts.items():
        recorded = os.path.exists(wav_path(ex_id))
        done += recorded
        short = text if len(text) <= 60 else text[:57] + "…"
        print(f"  {'✓' if recorded else '·'} {ex_id:<9} {kind:<18} {short}")
    print(f"\n{done}/{len(prompts)} recorded. Next: python training/record.py --next")


def record_exercise(ex_id: str, kind: str, text: str) -> int:
    from jarvis_stt.audio import level_stats, record_until_enter, save_wav, speech_seconds
    from jarvis_stt.config import SAMPLE_RATE

    path = wav_path(ex_id)
    if os.path.exists(path):
        if input(f"{ex_id} is already recorded. Replace it? [y/N] ").strip().lower() not in ("y", "yes", "s", "sim"):
            print("Kept the old recording.")
            return 0
    language = ex_id.rsplit("_", 1)[-1]
    print(f"\n{ex_id} ({kind}, {language}) — read this naturally:\n")
    print(f"    {text}\n")
    input("Press Enter to START recording…")
    print(f"● Recording (up to {MAX_SECONDS} s). Press Enter to STOP.  Ctrl+C cancels.")
    audio = record_until_enter(MAX_SECONDS, on_limit=lambda: print(
        f"\n  time limit ({MAX_SECONDS} s) reached, press Enter"))
    duration = len(audio) / SAMPLE_RATE
    if duration < 0.3:
        print("Nothing recorded, not saved.")
        return 1

    peak_db, rms_db = level_stats(audio)
    speech = speech_seconds(audio)
    print(f"■ {duration:.1f} s, peak {peak_db:.0f} dBFS, RMS {rms_db:.0f} dBFS, speech found {speech:.1f} s")
    if speech < 0.3:
        print("  ! The voice detector found no speech: microphone muted, wrong input or too quiet.")
        if input("  Save anyway? [y/N] ").strip().lower() not in ("y", "yes", "s", "sim"):
            print("Not saved.")
            return 1
    elif peak_db < -20:
        print("  ! Quite quiet: raise the microphone gain if you can (peak below -20 dBFS).")
    elif peak_db > -0.5:
        print("  ! It may have clipped (peak at 0 dBFS): lower the microphone gain a bit.")

    os.makedirs(RECORDINGS, exist_ok=True)
    save_wav(path, audio)
    update_expected(ex_id, text)
    print(f"Saved {os.path.relpath(path)}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("exercise", nargs="?", help="exercise id from prompts.tsv, e.g. ex_3_pt")
    parser.add_argument("--next", action="store_true", help="record the next exercise not recorded yet")
    args = parser.parse_args()
    prompts = load_prompts()

    if args.next:
        pending = [ex_id for ex_id in prompts if not os.path.exists(wav_path(ex_id))]
        if not pending:
            print("All exercises are recorded.")
            return 0
        args.exercise = pending[0]
    if not args.exercise:
        list_exercises(prompts)
        return 0
    if args.exercise not in prompts:
        print(f"Unknown exercise {args.exercise!r}. Known: {', '.join(prompts)}")
        return 2
    kind, text = prompts[args.exercise]
    return record_exercise(args.exercise, kind, text)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (KeyboardInterrupt, EOFError):
        print("\nCancelled, nothing saved.")
        sys.exit(130)
