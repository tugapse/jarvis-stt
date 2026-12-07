import pytest

from jarvis_stt import bench, desktop
from jarvis_stt.cli import build_parser
from jarvis_stt.engine import Transcriber


def test_wer():
    assert bench.wer("Olá, mundo.", "Olá mundo") == 0
    assert bench.wer("a b c", "a x c d") == pytest.approx(2 / 3)
    assert bench.wer("", "") == 0


def test_file_language():
    assert bench.file_language("samples/en-command.wav") == "en"
    assert bench.file_language("pt-ditado.wav") == "pt"
    assert bench.file_language("sample.wav") == "pt"
    assert bench.file_language("training/recordings/ex_8_en.wav") == "en"
    assert bench.file_language("ex_1_pt.wav") == "pt"


def test_model_routing_without_loading():
    t = Transcriber({"pt": "ep", "*": "turbo"}, device="cpu", verbose=False)
    assert t.model_for("pt") == "ep"
    assert t.model_for("en") == "turbo"
    assert t.compute_type == "int8"
    with pytest.raises(ValueError):
        Transcriber({"pt": "ep"}, device="cpu")


@pytest.mark.parametrize("platform, env, expected", [
    ("win32", {}, ("windows", "", "")),
    ("linux", {"XDG_SESSION_TYPE": "wayland", "XDG_CURRENT_DESKTOP": "KDE"}, ("linux", "wayland", "KDE")),
    ("linux", {"XDG_SESSION_TYPE": "x11", "XDG_CURRENT_DESKTOP": "ubuntu:GNOME"}, ("linux", "x11", "GNOME")),
    ("linux", {"XDG_SESSION_TYPE": "wayland", "XDG_CURRENT_DESKTOP": "pop:COSMIC"}, ("linux", "wayland", "pop")),
    ("linux", {"WAYLAND_DISPLAY": "wayland-0"}, ("linux", "wayland", "")),
])
def test_detect(monkeypatch, platform, env, expected):
    for var in ("XDG_SESSION_TYPE", "XDG_CURRENT_DESKTOP", "WAYLAND_DISPLAY", "DISPLAY"):
        monkeypatch.delenv(var, raising=False)
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    monkeypatch.setattr(desktop.sys, "platform", platform)
    d = desktop.detect()
    assert (d.os, d.session, d.desktop) == expected


def test_unsupported_desktop():
    with pytest.raises(desktop.UnsupportedDesktop):
        desktop.get_injector(desktop.Desktop("windows", "", ""))


def test_cli_parses():
    args = build_parser().parse_args(["transcribe", "x.wav", "--language", "en"])
    assert args.audio == "x.wav" and args.language == "en" and args.device == "auto"
    args = build_parser().parse_args(["bench", "a.wav", "--configs", "ep-f16"])
    assert args.configs == "ep-f16"
