"""
jarvis-stt: local speech-to-text with faster-whisper (European Portuguese first, any Whisper language).

    jarvis-stt transcribe                      # record until Enter, detect the language, print the text
    jarvis-stt transcribe audio.wav --language pt
    jarvis-stt transcribe --model large-v3-turbo --compute-type int8_float16   # one model for all
    jarvis-stt record samples/pt-comando.wav   # record and save, no model
    jarvis-stt bench samples/*.wav             # compare models / devices / precisions
    jarvis-stt dictate                         # hotkey toggle: record / stop, transcribe, paste
    jarvis-stt paste --test                    # check pasting into the focused window
    jarvis-stt setup paste                     # install what pasting needs (sudo, once)
    jarvis-stt config list                     # settings of this machine (paste keys, terminal apps)
    jarvis-stt info                            # OS, desktop, GPU, text injection backend
    jarvis-stt serve                           # HTTP daemon on 127.0.0.1:8178 (see jarvis_stt.server)
    jarvis-stt service install                 # run the daemon at every login (systemd user unit)
"""

import argparse
import sys
import time

from jarvis_stt import __version__
from jarvis_stt.config import LANGUAGE_MODELS, SAMPLE_RATE

PASTE_TEST_TEXT = "Ação, coração, pão — ç ã é õ À. Commit no pipeline do README.md."


def _record_interactive(max_seconds: float):
    from jarvis_stt.audio import record_until_enter

    print(f"● Recording (up to {max_seconds:.0f} s). Press Enter to stop…", file=sys.stderr)
    audio = record_until_enter(max_seconds, on_limit=lambda: print(
        f"\n  time limit ({max_seconds:.0f} s) reached, press Enter", file=sys.stderr))
    print(f"■ Recorded {len(audio) / SAMPLE_RATE:.1f} s", file=sys.stderr)
    return audio


def cmd_transcribe(args: argparse.Namespace) -> int:
    from jarvis_stt.audio import load_audio, save_wav
    from jarvis_stt.engine import Transcriber

    if args.audio:
        audio = load_audio(args.audio)
    else:
        audio = _record_interactive(args.max_seconds)
        if audio.size == 0:
            print("Nothing recorded.", file=sys.stderr)
            return 1
        if args.save:
            save_wav(args.save, audio)
            print(f"Saved {args.save}", file=sys.stderr)

    models = {"*": args.model} if args.model else LANGUAGE_MODELS
    transcriber = Transcriber(models, device=args.device, compute_type=args.compute_type, vad=not args.no_vad)
    for i in range(max(1, args.repeat)):
        r = transcriber.transcribe(audio, args.language, args.prompt)
        rtf = r.transcribe_s / r.duration_s if r.duration_s else 0
        detected = (f" (detected, p={r.language_probability:.2f}, {r.detect_s:.2f} s)"
                    if r.language_probability is not None else "")
        print(f"[{i + 1}] {r.language}{detected} via {r.model}: {r.transcribe_s:.2f} s for "
              f"{r.duration_s:.1f} s of audio (RTF {rtf:.2f})", file=sys.stderr)
    print(r.text)
    return 0


def cmd_record(args: argparse.Namespace) -> int:
    from jarvis_stt.audio import save_wav

    audio = _record_interactive(args.max_seconds)
    if audio.size == 0:
        print("Nothing recorded.", file=sys.stderr)
        return 1
    save_wav(args.output, audio)
    print(f"Saved {args.output}", file=sys.stderr)
    return 0


def cmd_paste(args: argparse.Namespace) -> int:
    from jarvis_stt.desktop import UnsupportedDesktop, get_injector, resolve_paste_keys

    text = PASTE_TEST_TEXT if args.test else args.text
    if not text:
        print("give a text or --test", file=sys.stderr)
        return 2
    try:
        injector = get_injector()
    except UnsupportedDesktop as exc:
        print(f"Cannot paste: {exc}", file=sys.stderr)
        return 1
    with injector:
        print(f"Focus the target window: pasting in {args.delay:.0f} s…", file=sys.stderr)
        time.sleep(args.delay)
        keys = resolve_paste_keys(args.paste_keys, injector)
        injector.paste_text(text, keys=keys, restore_clipboard=not args.keep_clipboard)
    print(f"Done ({keys}).", file=sys.stderr)
    return 0


def cmd_info(args: argparse.Namespace) -> int:
    import platform

    from jarvis_stt.desktop import UnsupportedDesktop, detect, get_injector
    from jarvis_stt.gpu import cuda_device_count, gpu_memory_mb

    desktop = detect()
    print(f"jarvis-stt {__version__}, Python {platform.python_version()} ({sys.executable})")
    print(f"OS/desktop: {desktop}")
    count = cuda_device_count()
    used = gpu_memory_mb()
    print(f"CUDA devices (ctranslate2): {count}" + (f", GPU memory used {used} MB" if used is not None else ""))
    try:
        import ctranslate2

        print(f"ctranslate2 {ctranslate2.__version__}, compute types: "
              f"cuda={sorted(ctranslate2.get_supported_compute_types('cuda')) if count else '-'}, "
              f"cpu={sorted(ctranslate2.get_supported_compute_types('cpu'))}")
    except Exception as exc:
        print(f"ctranslate2: {exc}")
    try:
        import sounddevice as sd

        print(f"Microphone: {sd.query_devices(kind='input')['name']}")
    except Exception as exc:
        print(f"Microphone: {exc}")
    try:
        with get_injector(desktop) as injector:
            print(f"Text injection: {injector.name}")
        from jarvis_stt import settings

        print(f"Paste keys: {settings.get('paste_keys')} (jarvis-stt config list; {settings.config_path()})")
    except UnsupportedDesktop as exc:
        print(f"Text injection: unavailable — {exc}")
    print("Language models: " + ", ".join(f"{k} → {v}" for k, v in LANGUAGE_MODELS.items()))
    from jarvis_stt.dictate import DaemonClient, default_url

    url = default_url()
    try:
        health = DaemonClient(url, None)._request("GET", "/health", timeout=1)
        loaded = ", ".join(health.get("models") or []) or "no models loaded"
        print(f"Daemon: {url} running ({health.get('version')}, {loaded})")
    except Exception:
        print(f"Daemon: not running at {url} (start it: jarvis-stt serve, or jarvis-stt service install)")
    return 0


def cmd_serve(args: argparse.Namespace) -> int:
    from jarvis_stt.engine import Transcriber
    from jarvis_stt.server import serve

    models = {"*": args.model} if args.model else LANGUAGE_MODELS
    extra = {} if args.gpu_headroom is None else {"gpu_headroom_mb": args.gpu_headroom}
    transcriber = Transcriber(models, device=args.device, compute_type=args.compute_type, vad=not args.no_vad,
                              **extra)
    try:
        serve(transcriber, host=args.host, port=args.port, token=args.token,
              idle_unload=args.idle_unload, warmup=args.warmup)
    except OSError as exc:  # port in use, bad address…
        print(f"Cannot listen on {args.host}:{args.port}: {exc}", file=sys.stderr)
        return 1
    return 0


def build_parser() -> argparse.ArgumentParser:
    from jarvis_stt import bench

    parser = argparse.ArgumentParser(prog="jarvis-stt", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--version", action="version", version=f"jarvis-stt {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("transcribe", help="record (or read a file) and print the text")
    p.add_argument("audio", nargs="?", help="audio file to transcribe (default: record from the microphone)")
    p.add_argument("--language", default="auto", help="pt, en, … or auto (default: auto)")
    p.add_argument("--model", help="use this model for every language (Hugging Face repo or faster-whisper size)")
    p.add_argument("--device", default="auto", choices=["auto", "cuda", "cpu"])
    p.add_argument("--compute-type", help="float16, int8_float16, int8… (default: int8_float16 on cuda, int8 on cpu)")
    p.add_argument("--max-seconds", type=float, default=60)
    p.add_argument("--save", metavar="WAV", help="also save the recorded audio")
    p.add_argument("--repeat", type=int, default=1, help="transcribe the same audio N times (warm timings)")
    p.add_argument("--prompt", help='Whisper initial prompt: names or words to expect, e.g. "Jarvis"')
    p.add_argument("--no-vad", action="store_true", help="do not cut silences with the Silero VAD")
    p.set_defaults(func=cmd_transcribe)

    p = sub.add_parser("record", help="record from the microphone into a WAV (no model)")
    p.add_argument("output")
    p.add_argument("--max-seconds", type=float, default=120)
    p.set_defaults(func=cmd_record)

    p = sub.add_parser("bench", help="benchmark models, devices and precisions",
                       description=bench.__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    bench.add_arguments(p)
    p.set_defaults(func=bench.run)

    from jarvis_stt import dictate

    p = sub.add_parser("dictate", help="toggle dictation for a hotkey: record / stop, transcribe, paste",
                       description=dictate.__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    dictate.add_arguments(p)
    p.set_defaults(func=dictate.run)

    from jarvis_stt import settings

    p = sub.add_parser("paste", help="paste text into the focused window")
    p.add_argument("text", nargs="?")
    p.add_argument("--test", action="store_true", help=f"paste {PASTE_TEST_TEXT!r}")
    settings.add_paste_keys_arguments(p)
    p.add_argument("--delay", type=float, default=3, help="seconds to focus the target window")
    p.add_argument("--keep-clipboard", action="store_true", help="leave the text in the clipboard")
    p.set_defaults(func=cmd_paste)

    from jarvis_stt.server import settings_from_env

    env = settings_from_env()
    p = sub.add_parser("serve", help="run the HTTP daemon (POST /transcribe, /warmup; GET /health)")
    p.add_argument("--host", default=env["host"],
                   help=f"address to listen on (default {env['host']}; 0.0.0.0 for the LAN) [JARVIS_STT_HOST]")
    p.add_argument("--port", type=int, default=env["port"], help=f"default {env['port']} [JARVIS_STT_PORT]")
    p.add_argument("--token", default=env["token"],
                   help="require 'Authorization: Bearer TOKEN' (except GET /health) [JARVIS_STT_TOKEN]")
    p.add_argument("--idle-unload", type=float, default=env["idle_unload"], metavar="SECONDS",
                   help=f"free the models after this long without requests, 0 = never "
                        f"(default {env['idle_unload']:.0f}) [JARVIS_STT_IDLE_UNLOAD]")
    p.add_argument("--gpu-headroom", type=int, default=env["gpu_headroom"], metavar="MB",
                   help="free GPU memory a model must leave after loading, else it runs on the CPU "
                        "and moves to the GPU once there is room (default 1024) [JARVIS_STT_GPU_HEADROOM]")
    p.add_argument("--warmup", action="store_true", help="load the models at startup")
    p.add_argument("--model", help="use this model for every language")
    p.add_argument("--device", default="auto", choices=["auto", "cuda", "cpu"])
    p.add_argument("--compute-type", help="float16, int8_float16, int8… (default: int8_float16 on cuda, int8 on cpu)")
    p.add_argument("--no-vad", action="store_true", help="do not cut silences with the Silero VAD")
    p.set_defaults(func=cmd_serve)

    from jarvis_stt import service

    p = sub.add_parser("service", help="install the daemon as a service that starts at login (Linux)",
                       description=service.__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    service.add_arguments(p)
    p.set_defaults(func=service.run)

    from jarvis_stt import setup

    p = sub.add_parser("setup", help="prepare this machine for pasting (packages, /dev/uinput access)",
                       description=setup.__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    setup.add_arguments(p)
    p.set_defaults(func=setup.run)

    p = sub.add_parser("config", help="show or change the settings of this machine (paste keys…)",
                       description=settings.__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    settings.add_arguments(p)
    p.set_defaults(func=settings.run)

    p = sub.add_parser("info", help="show OS, desktop, GPU and text injection backend")
    p.set_defaults(func=cmd_info)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    from jarvis_stt import settings

    resetting = args.func is settings.run and args.action == "reset"
    created = None if resetting else settings.ensure_file()
    if created:
        print(f"Created the settings file {created} (jarvis-stt config list)", file=sys.stderr)
    try:
        return args.func(args)
    except KeyboardInterrupt:
        print("\nCancelled.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
