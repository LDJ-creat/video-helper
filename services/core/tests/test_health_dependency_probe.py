import subprocess
from threading import Event
from time import monotonic, sleep

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from core.app.api import health as health_api
from core.app.diagnostics import executables
from core.contracts.health import DependencyProbe


def test_health_returns_pending_and_reuses_one_yt_dlp_probe(monkeypatch):
    app = FastAPI()
    app.include_router(health_api.router, prefix="/api/v1")
    started = Event()
    release = Event()
    calls = []

    def check_yt_dlp():
        calls.append(1)
        started.set()
        assert release.wait(timeout=5)
        return DependencyProbe(ok=True, version="2026.07.04")

    monkeypatch.setattr(health_api, "check_yt_dlp", check_yt_dlp)
    monkeypatch.setattr(health_api, "check_ffmpeg", lambda: DependencyProbe(ok=True))

    with TestClient(app) as client:
        try:
            response = client.get("/api/v1/health")
            assert response.status_code == 200
            assert response.json()["ready"] is False
            assert response.json()["dependencies"]["ytDlp"]["state"] == "pending"
            assert started.wait(timeout=2)
            assert client.get("/api/v1/health").json()["dependencies"]["ytDlp"]["state"] == "pending"
        finally:
            release.set()

        deadline = monotonic() + 2
        while monotonic() < deadline:
            response = client.get("/api/v1/health").json()
            if response["ready"]:
                break
            sleep(0.01)

        assert response["status"] == "ok"
        assert response["dependencies"]["ytDlp"]["version"] == "2026.07.04"
        assert client.get("/api/v1/health").json()["ready"] is True
        assert len(calls) == 1


@pytest.mark.parametrize(
    ("resolved", "error", "state"),
    [
        (None, None, "missing"),
        ("/bundle/yt-dlp", subprocess.TimeoutExpired("yt-dlp", 30), "timeout"),
        ("/bundle/yt-dlp", subprocess.CalledProcessError(1, "yt-dlp"), "failed"),
    ],
)
def test_yt_dlp_probe_distinguishes_missing_timeout_and_failed(monkeypatch, resolved, error, state):
    monkeypatch.setattr(executables.importlib.util, "find_spec", lambda _: None)
    monkeypatch.setattr(executables, "_resolve_executable", lambda _: resolved)

    def run(args, *, timeout_s):
        assert args == [resolved, "--version"]
        assert timeout_s == 30
        raise error

    monkeypatch.setattr(executables, "_run_version_command", run)
    probe = executables.check_yt_dlp().to_payload()

    assert probe["ok"] is False
    assert probe["state"] == state
