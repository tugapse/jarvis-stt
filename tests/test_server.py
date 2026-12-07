"""Daemon tests with a fake faster-whisper model: no GPU, no download."""

import io
import json
import threading
import time
import urllib.error
import urllib.request
import wave
from concurrent.futures import ThreadPoolExecutor
from http.server import ThreadingHTTPServer
from types import SimpleNamespace

import numpy as np
import pytest

from jarvis_stt.engine import Transcriber
from jarvis_stt.server import Service, make_handler


class FakeModel:
    oom_once = False  # the next detect_language raises a CUDA out of memory error once
    gpu_run_errors = []  # raised one by one by transcribe() on GPU instances
    active = 0
    max_active = 0
    lock = threading.Lock()

    def __init__(self, name, device="cpu"):
        self.name = name
        self.device = device

    def detect_language(self, audio, vad_filter=True):
        if FakeModel.oom_once:
            FakeModel.oom_once = False
            raise RuntimeError("CUDA failed with error out of memory")
        return ("en" if audio.mean() > 0 else "pt"), 0.93, []

    def transcribe(self, audio, language, task, vad_filter, beam_size, initial_prompt=None):
        if self.device != "cpu" and FakeModel.gpu_run_errors:
            raise RuntimeError(FakeModel.gpu_run_errors.pop(0))
        with FakeModel.lock:
            FakeModel.active += 1
            FakeModel.max_active = max(FakeModel.max_active, FakeModel.active)
        time.sleep(0.05)
        with FakeModel.lock:
            FakeModel.active -= 1
        text = f" {language} via {self.name}" + (f" [{initial_prompt}]" if initial_prompt else "") + " "
        return iter([SimpleNamespace(text=text)]), SimpleNamespace(duration=len(audio) / 16000)


class FakeTranscriber(Transcriber):
    """The real Transcriber with a fake loader. ``gpu_room`` = how many models fit on the "GPU"."""

    load_delay = 0.2
    gpu_room = 99

    def _load(self, name, device, compute_type):
        time.sleep(self.load_delay)
        on_gpu = [n for n, d in self.devices.items() if d != "cpu"]
        if device != "cpu" and len(on_gpu) >= self.gpu_room:
            raise RuntimeError("CUDA failed with error out of memory")
        return FakeModel(name, device)


def wav_bytes(seconds=1.0, value=0.0, rate=16000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes((np.full(int(seconds * rate), value) * 32767).astype("<i2").tobytes())
    return buf.getvalue()


@pytest.fixture
def daemon(request, monkeypatch):
    opts = getattr(request, "param", {})
    import jarvis_stt.engine as engine

    free = opts.get("gpu_free_mb")  # not the real GPU: a number, or a function of the transcriber
    monkeypatch.setattr(engine, "gpu_free_mb", lambda: free(transcriber) if callable(free) else free)
    monkeypatch.setattr(engine, "gpu_memory_mb", lambda: None)
    transcriber = FakeTranscriber({"pt": "ep", "*": "turbo"}, device=opts.get("device", "cpu"), verbose=False)
    transcriber.gpu_room = opts.get("gpu_room", 99)
    service = Service(transcriber, idle_unload=opts.get("idle_unload", 0), log=lambda msg: None)
    server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(service, opts.get("token")))
    server.daemon_threads = True
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    url = f"http://127.0.0.1:{server.server_address[1]}"
    yield SimpleNamespace(url=url, service=service, transcriber=transcriber)
    server.shutdown()
    server.server_close()
    service.close()


def call(url, path, method="GET", body=None, headers=None):
    req = urllib.request.Request(url + path, data=body, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as err:
        return err.code, json.loads(err.read())


def test_health(daemon):
    status, body = call(daemon.url, "/health")
    assert status == 200
    assert body["status"] == "ok" and body["loaded"] == [] and body["busy"] is False
    assert body["device"] == "cpu" and "version" in body


def test_transcribe_auto_then_warm(daemon):
    status, body = call(daemon.url, "/transcribe", "POST", wav_bytes(), {"Content-Type": "audio/wav"})
    assert status == 200
    assert body["text"] == "pt via ep" and body["language"] == "pt" and body["model"] == "ep"
    assert body["language_probability"] == 0.93 and body["duration"] == 1.0
    assert body["load_ms"] >= 300  # detector (turbo) + ep, 0.2 s each
    assert set(body) >= {"queue_ms", "detect_ms", "transcribe_ms"}
    status, body = call(daemon.url, "/transcribe", "POST", wav_bytes())
    assert body["load_ms"] == 0
    assert call(daemon.url, "/health")[1]["loaded"] == ["pt", "*"]


def test_transcribe_forced_language_and_other_rate(daemon):
    status, body = call(daemon.url, "/transcribe?language=en", "POST", wav_bytes(rate=44100))
    assert status == 200
    assert body["language"] == "en" and body["model"] == "turbo" and body["language_probability"] is None
    assert body["duration"] == pytest.approx(1.0, abs=0.01)  # resampled to 16 kHz


@pytest.mark.parametrize("path, method, body, status", [
    ("/transcribe", "POST", b"", 400),
    ("/transcribe", "POST", b"not audio at all", 415),
    ("/transcribe?language=english!", "POST", b"x", 400),
    ("/transcribe?prompt=" + "x" * 501, "POST", b"x", 400),
    ("/transcribe", "GET", None, 405),
    ("/nope", "GET", None, 404),
    ("/nope", "POST", b"x", 404),
])
def test_errors_are_json(daemon, path, method, body, status):
    got, payload = call(daemon.url, path, method, body)
    assert got == status and "error" in payload


def test_warmup_loads_in_background(daemon):
    status, body = call(daemon.url, "/warmup", "POST", b"")
    assert status == 202 and body["status"] == "loading" and body["models"] == ["turbo", "ep"]
    assert call(daemon.url, "/health")[1]["loading"] is True
    time.sleep(0.6)
    health = call(daemon.url, "/health")[1]
    assert health["loading"] is False and health["models"] == ["turbo", "ep"]
    assert call(daemon.url, "/warmup?language=pt", "POST", b"")[1]["status"] == "loaded"
    # a request right after warmup does not pay for loading
    assert call(daemon.url, "/transcribe", "POST", wav_bytes())[1]["load_ms"] == 0


def test_transcribe_during_warmup_waits(daemon):
    call(daemon.url, "/warmup", "POST", b"")
    status, body = call(daemon.url, "/transcribe", "POST", wav_bytes())
    assert status == 200 and body["queue_ms"] > 100 and body["load_ms"] == 0


def test_requests_are_queued_not_refused(daemon):
    FakeModel.max_active = 0
    with ThreadPoolExecutor(5) as pool:
        results = list(pool.map(lambda _: call(daemon.url, "/transcribe", "POST", wav_bytes()), range(5)))
    assert all(status == 200 for status, _ in results)
    assert FakeModel.max_active == 1
    assert max(body["queue_ms"] for _, body in results) > 0


def test_unload(daemon):
    call(daemon.url, "/transcribe?language=pt", "POST", wav_bytes())
    status, body = call(daemon.url, "/unload", "POST", b"")
    assert status == 200 and body["unloaded"] == ["ep"]
    assert call(daemon.url, "/health")[1]["loaded"] == []


@pytest.mark.parametrize("daemon", [{"idle_unload": 0.3}], indirect=True)
def test_idle_unload(daemon):
    call(daemon.url, "/transcribe?language=pt", "POST", wav_bytes())
    assert daemon.transcriber.loaded
    time.sleep(2.5)  # checked every second
    assert not daemon.transcriber.loaded


@pytest.mark.parametrize("daemon", [{"token": "s3cret"}], indirect=True)
def test_token(daemon):
    assert call(daemon.url, "/health")[0] == 200  # health stays open
    assert call(daemon.url, "/transcribe", "POST", wav_bytes())[0] == 401
    assert call(daemon.url, "/warmup", "POST", b"", {"Authorization": "Bearer wrong"})[0] == 401
    status, body = call(daemon.url, "/transcribe", "POST", wav_bytes(), {"Authorization": "Bearer s3cret"})
    assert status == 200 and body["text"]


def test_post_without_content_length_and_chunked(daemon):
    import http.client

    host, port = daemon.url.split("//")[1].split(":")
    conn = http.client.HTTPConnection(host, int(port), timeout=10)
    conn.putrequest("POST", "/warmup")  # no body, no Content-Length
    conn.endheaders()
    resp = conn.getresponse()
    assert resp.status == 202
    resp.read()
    data = wav_bytes()
    conn.putrequest("POST", "/transcribe?language=pt")
    conn.putheader("Transfer-Encoding", "chunked")
    conn.endheaders()
    for i in range(0, len(data), 7000):
        chunk = data[i:i + 7000]
        conn.send(f"{len(chunk):x}\r\n".encode() + chunk + b"\r\n")
    conn.send(b"0\r\n\r\n")
    resp = conn.getresponse()
    body = json.loads(resp.read())
    assert resp.status == 200 and body["text"] == "pt via ep"
    conn.close()


@pytest.mark.parametrize("daemon", [{"device": "cuda", "gpu_room": 1}], indirect=True)
def test_gpu_full_frees_the_other_model(daemon):
    status, body = call(daemon.url, "/transcribe", "POST", wav_bytes())  # auto: turbo detects, then ep
    assert status == 200 and body["model"] == "ep" and body["device"] == "cuda"
    assert call(daemon.url, "/health")[1]["devices"] == {"ep": "cuda"}  # turbo was freed


@pytest.mark.parametrize("daemon", [{"device": "cuda", "gpu_room": 0}], indirect=True)
def test_gpu_full_falls_back_to_cpu(daemon):
    status, body = call(daemon.url, "/transcribe?language=pt", "POST", wav_bytes())
    assert status == 200 and body["device"] == "cpu"
    assert call(daemon.url, "/health")[1]["devices"] == {"ep": "cpu"}


@pytest.mark.parametrize("daemon", [{"device": "cuda"}], indirect=True)
def test_out_of_memory_while_detecting_frees_and_retries(daemon):
    call(daemon.url, "/warmup", "POST", b"")
    time.sleep(0.6)
    FakeModel.oom_once = True
    status, body = call(daemon.url, "/transcribe", "POST", wav_bytes())
    assert status == 200 and body["model"] == "ep" and body["device"] == "cuda"
    assert body["load_ms"] >= 200  # ep was freed to make room for detection, then loaded again


def _free_6000_minus_3000_per_gpu_model(t):
    return 6000 - 3000 * sum(d != "cpu" for d in t.devices.values())  # unknown models need ~4.8 GB


@pytest.mark.parametrize("daemon", [{"device": "cuda", "gpu_free_mb": _free_6000_minus_3000_per_gpu_model}],
                         indirect=True)
def test_low_free_gpu_memory_frees_before_loading(daemon):
    call(daemon.url, "/transcribe?language=en", "POST", wav_bytes())  # loads turbo
    status, body = call(daemon.url, "/transcribe?language=pt", "POST", wav_bytes())
    assert status == 200 and body["device"] == "cuda"
    assert call(daemon.url, "/health")[1]["models"] == ["ep"]  # turbo freed first: no headroom left


def test_prompt_reaches_whisper(daemon):
    status, body = call(daemon.url, "/transcribe?language=pt&prompt=Jarvis%2C%20Klipper", "POST", wav_bytes())
    assert status == 200 and body["text"] == "pt via ep [Jarvis, Klipper]"


def test_service_unit(tmp_path, monkeypatch):
    from jarvis_stt import service

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    assert service.unit_path() == tmp_path / "systemd/user/jarvis-stt.service"
    text = service.unit_text(port=8179, token="s3cret", python="/opt/my venv/bin/python")
    assert "ExecStart='/opt/my venv/bin/python' -m jarvis_stt serve" in text
    assert 'Environment="JARVIS_STT_PORT=8179"' in text and "JARVIS_STT_HOST" not in text


@pytest.mark.parametrize("daemon", [{"device": "cuda", "gpu_free_mb": 500}], indirect=True)
def test_gpu_too_full_for_one_model_loads_on_cpu(daemon):
    status, body = call(daemon.url, "/transcribe?language=pt", "POST", wav_bytes())
    assert status == 200 and body["device"] == "cpu"


@pytest.mark.parametrize("daemon", [{"device": "cuda"}], indirect=True)
def test_gpu_error_while_transcribing_falls_back_to_cpu(daemon):
    FakeModel.gpu_run_errors = ["CUDA failed with error out of memory"]
    status, body = call(daemon.url, "/transcribe?language=pt", "POST", wav_bytes())
    assert status == 200 and body["device"] == "cpu" and body["text"] == "pt via ep"
    assert call(daemon.url, "/health")[1]["devices"] == {"ep": "cpu"}  # the GPU instance was dropped
    status, body = call(daemon.url, "/transcribe?language=pt", "POST", wav_bytes())
    assert status == 200 and body["device"] == "cpu" and body["load_ms"] == 0


@pytest.mark.parametrize("daemon", [{"device": "cuda"}], indirect=True)
def test_oom_then_cuda_error_frees_others_then_cpu(daemon):
    call(daemon.url, "/transcribe?language=en", "POST", wav_bytes())  # turbo on the GPU
    FakeModel.gpu_run_errors = ["CUDA failed with error out of memory",
                                "parallel_for failed: cudaErrorInvalidDevice: invalid device ordinal"]
    status, body = call(daemon.url, "/transcribe?language=pt", "POST", wav_bytes())
    assert status == 200 and body["device"] == "cpu"
    assert call(daemon.url, "/health")[1]["devices"] == {"ep": "cpu"}  # turbo freed, ep moved
    assert FakeModel.gpu_run_errors == []


@pytest.mark.parametrize("daemon", [{"device": "cuda"}], indirect=True)
def test_gpu_is_tried_again_after_unload(daemon):
    FakeModel.gpu_run_errors = ["CUDA failed with error out of memory"]
    call(daemon.url, "/transcribe?language=pt", "POST", wav_bytes())
    call(daemon.url, "/unload", "POST", b"")
    assert call(daemon.url, "/transcribe?language=pt", "POST", wav_bytes())[1]["device"] == "cuda"


class _Free:
    """A settable free GPU memory (MB) for the daemon fixture."""

    def __init__(self, mb):
        self.mb = mb

    def __call__(self, transcriber):
        return self.mb


_free_gpu = _Free(500)


@pytest.mark.parametrize("daemon", [{"device": "cuda", "gpu_free_mb": _free_gpu}], indirect=True)
def test_model_moves_back_to_gpu_when_it_has_room(daemon):
    _free_gpu.mb = 500  # unknown model needs ~3.8 GB + headroom: CPU
    assert call(daemon.url, "/transcribe?language=pt", "POST", wav_bytes())[1]["device"] == "cpu"
    _free_gpu.mb = 6000  # the LLM unloaded itself
    status, body = call(daemon.url, "/transcribe?language=pt", "POST", wav_bytes())
    assert status == 200 and body["device"] == "cuda" and body["load_ms"] >= 200
    assert call(daemon.url, "/health")[1]["devices"] == {"ep": "cuda"}


_free_after_error = _Free(6000)


@pytest.mark.parametrize("daemon", [{"device": "cuda", "gpu_free_mb": _free_after_error}], indirect=True)
def test_after_gpu_error_only_more_free_memory_moves_back(daemon):
    _free_after_error.mb = 6000
    FakeModel.gpu_run_errors = ["CUDA failed with error out of memory"]
    assert call(daemon.url, "/transcribe?language=pt", "POST", wav_bytes())[1]["device"] == "cpu"
    status, body = call(daemon.url, "/transcribe?language=pt", "POST", wav_bytes())
    assert body["device"] == "cpu" and body["load_ms"] == 0  # same free memory as when it failed: stay
    _free_after_error.mb = 7000
    assert call(daemon.url, "/transcribe?language=pt", "POST", wav_bytes())[1]["device"] == "cuda"


@pytest.mark.parametrize("daemon", [{"device": "cuda", "gpu_free_mb": 2400}], indirect=True)
def test_gpu_headroom_is_configurable(daemon, monkeypatch):
    import jarvis_stt.engine as engine

    monkeypatch.setattr(engine, "estimate_gpu_mb", lambda name, compute_type: 1900)
    assert daemon.transcriber.gpu_headroom_mb == engine.GPU_HEADROOM_MB  # 1900 + 1024 > 2400: CPU
    assert call(daemon.url, "/transcribe?language=pt", "POST", wav_bytes())[1]["device"] == "cpu"
    daemon.transcriber.gpu_headroom_mb = 400  # 1900 + 400 <= 2400: moves to the GPU
    assert call(daemon.url, "/transcribe?language=pt", "POST", wav_bytes())[1]["device"] == "cuda"


def test_service_unit_gpu_headroom():
    from jarvis_stt import service

    assert 'Environment="JARVIS_STT_GPU_HEADROOM=400"' in service.unit_text(gpu_headroom=400, python="/p")


def test_serve_gpu_headroom_from_env(monkeypatch):
    from jarvis_stt.server import settings_from_env

    monkeypatch.setenv("JARVIS_STT_GPU_HEADROOM", "400")
    assert settings_from_env()["gpu_headroom"] == 400
    monkeypatch.delenv("JARVIS_STT_GPU_HEADROOM")
    assert settings_from_env()["gpu_headroom"] is None
