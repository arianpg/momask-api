from __future__ import annotations

import asyncio
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

from momask_api import main
from momask_api.duration import duration_to_frames


class FakeMomaskService:
    def __init__(self, *args, **kwargs) -> None:
        self.loaded = True
        self.actual_device = "cpu"
        self.calls: list[dict[str, object]] = []

    def startup(self) -> None:
        self.loaded = True

    def generate(self, payload, output_dir: Path, seed: int):
        frames, duration_ms = duration_to_frames(payload.duration_ms)
        bvh_path = output_dir / "motion.bvh"
        bvh_path.write_bytes(b"HIERARCHY\n")
        self.calls.append(
            {
                "prompt": payload.prompt,
                "duration_ms": payload.duration_ms,
                "foot_ik": payload.foot_ik,
                "seed": seed,
            }
        )
        return SimpleNamespace(
            path=bvh_path,
            frames=frames,
            duration_ms=duration_ms,
            seed=seed,
            foot_ik=payload.foot_ik,
            device=self.actual_device,
        )


class DummyGenerationLock:
    def __init__(self, locked: bool = False) -> None:
        self._locked = locked

    def locked(self) -> bool:
        return self._locked

    async def __aenter__(self):
        self._locked = True
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        self._locked = False

    async def acquire(self) -> None:
        self._locked = True

    def release(self) -> None:
        self._locked = False


@pytest.fixture()
def api_client(tmp_path, monkeypatch):
    settings = replace(main.settings, tmp_root=tmp_path / "momask-tmp", generation_timeout_sec=5)
    monkeypatch.setattr(main, "settings", settings)

    async def immediate_to_thread(func, /, *args, **kwargs):
        return func(*args, **kwargs)

    monkeypatch.setattr(main.asyncio, "to_thread", immediate_to_thread)
    main.app.state.service = FakeMomaskService()
    main.app.state.generation_lock = DummyGenerationLock()
    transport = httpx.ASGITransport(app=main.app)
    return httpx.AsyncClient(transport=transport, base_url="http://testserver")


@pytest.mark.anyio
async def test_health(api_client: httpx.AsyncClient) -> None:
    response = await api_client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.anyio
async def test_ready_returns_loaded_state(api_client: httpx.AsyncClient) -> None:
    response = await api_client.get("/ready")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ready"
    assert body["device"] == "cpu"
    assert body["models_loaded"] is True


@pytest.mark.anyio
async def test_ready_returns_503_when_models_are_not_loaded(api_client: httpx.AsyncClient) -> None:
    main.app.state.service.loaded = False

    response = await api_client.get("/ready")

    assert response.status_code == 503
    assert response.json() == {"status": "not_ready", "reason": "model_unavailable"}


@pytest.mark.anyio
async def test_generate_returns_bvh_with_headers(api_client: httpx.AsyncClient, tmp_path: Path) -> None:
    response = await api_client.post(
        "/generate",
        headers={"X-Request-Id": "req-1"},
        json={
            "prompt": "  walk forward  ",
            "duration_ms": 300,
            "seed": 123,
            "foot_ik": False,
        },
    )

    assert response.status_code == 200
    assert response.content == b"HIERARCHY\n"
    assert response.headers["content-type"] == "application/octet-stream"
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-request-id"] == "req-1"
    assert response.headers["x-momask-output-type"] == "bvh"
    assert response.headers["x-momask-frames"] == "8"
    assert response.headers["x-momask-duration-ms"] == "400"
    assert response.headers["x-momask-requested-duration-ms"] == "300.0"
    assert response.headers["x-momask-seed"] == "123"
    assert response.headers["x-momask-foot-ik"] == "false"
    assert response.headers["x-momask-device"] == "cpu"
    assert not (main.settings.tmp_root / "req-1").exists()
    assert main.app.state.service.calls[0]["prompt"] == "walk forward"


@pytest.mark.anyio
async def test_generate_rejects_unknown_fields(api_client: httpx.AsyncClient) -> None:
    response = await api_client.post(
        "/generate",
        json={
            "prompt": "walk",
            "duration_ms": 300,
            "output_type": "bvh",
        },
    )

    assert response.status_code == 400
    body = response.json()
    assert body["error"]["code"] == "validation_error"
    assert body["error"]["request_id"]


@pytest.mark.anyio
async def test_generate_rejects_non_json_content_type(api_client: httpx.AsyncClient) -> None:
    response = await api_client.post("/generate", content=b"not-json", headers={"Content-Type": "text/plain"})

    assert response.status_code == 415
    assert response.json()["error"]["code"] == "unsupported_media_type"


@pytest.mark.anyio
async def test_generate_rejects_when_another_request_is_running(api_client: httpx.AsyncClient) -> None:
    await main.app.state.generation_lock.acquire()
    try:
        response = await api_client.post("/generate", json={"prompt": "walk", "duration_ms": 300})
    finally:
        main.app.state.generation_lock.release()

    assert response.status_code == 429
    assert response.json()["error"]["code"] == "concurrent_generation_limit"
