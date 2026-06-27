from __future__ import annotations

import asyncio
import logging
import secrets
import shutil
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response

from .config import Settings, get_settings
from .errors import ApiError, ErrorDetail, error_body
from .momask_service import MomaskService
from .schemas import GenerateRequest


MAX_BODY_BYTES = 64 * 1024


def configure_logging(settings: Settings) -> None:
    logging.basicConfig(
        level=getattr(logging, settings.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )


settings = get_settings()
configure_logging(settings)
logger = logging.getLogger("momask_api")


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("event=server_start")
    service = MomaskService(settings)
    try:
        service.startup()
    except Exception:
        logger.exception("event=startup_failed")
        raise
    app.state.service = service
    app.state.generation_lock = asyncio.Lock()
    logger.info("event=startup_complete device=%s", service.actual_device)
    try:
        yield
    finally:
        logger.info("event=server_stop")


app = FastAPI(title="Momask API", version="0.1.0", lifespan=lifespan)


def _request_id_from_headers(request: Request) -> str:
    supplied = request.headers.get("X-Request-Id")
    if supplied and len(supplied) <= 128 and all(ord(ch) >= 32 and ord(ch) != 127 for ch in supplied):
        return supplied
    return uuid4().hex


@app.middleware("http")
async def request_context_middleware(request: Request, call_next):
    request_id = _request_id_from_headers(request)
    request.state.request_id = request_id
    if request.url.path == "/generate":
        content_type = request.headers.get("content-type", "").split(";")[0].strip().lower()
        if content_type != "application/json":
            error = ApiError(
                415,
                "unsupported_media_type",
                "Content-Type must be application/json.",
                [ErrorDetail("Content-Type", "Expected application/json.")],
            )
            return JSONResponse(
                status_code=error.status_code,
                content=error_body(error, request_id),
                headers={"X-Request-Id": request_id},
            )
    content_length = request.headers.get("content-length")
    if request.url.path == "/generate" and content_length is not None:
        try:
            if int(content_length) > MAX_BODY_BYTES:
                error = ApiError(
                    413,
                    "request_body_too_large",
                    "Request body is too large.",
                    [ErrorDetail("body", f"Request body must be {MAX_BODY_BYTES} bytes or less.")],
                )
                return JSONResponse(
                    status_code=error.status_code,
                    content=error_body(error, request_id),
                    headers={"X-Request-Id": request_id},
                )
        except ValueError:
            pass
    response = await call_next(request)
    response.headers["X-Request-Id"] = request_id
    return response


def _request_id(request: Request) -> str:
    return getattr(request.state, "request_id", uuid4().hex)


@app.exception_handler(ApiError)
async def api_error_handler(request: Request, exc: ApiError):
    request_id = _request_id(request)
    logger.info("event=request_error request_id=%s code=%s", request_id, exc.code)
    return JSONResponse(
        status_code=exc.status_code,
        content=error_body(exc, request_id),
        headers={"X-Request-Id": request_id},
    )


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, exc: RequestValidationError):
    details = []
    code = "validation_error"
    message = "Request validation failed."
    for error in exc.errors():
        error_type = str(error.get("type", ""))
        loc = ".".join(str(part) for part in error.get("loc", []) if part != "body")
        if error_type == "json_invalid":
            code = "json_parse_error"
            message = "Request body is not valid JSON."
        details.append(
            ErrorDetail(
                loc or "body",
                str(error.get("msg", "Invalid value.")),
            )
        )
    api_error = ApiError(400, code, message, details)
    return await api_error_handler(request, api_error)


@app.exception_handler(Exception)
async def unexpected_error_handler(request: Request, exc: Exception):
    request_id = _request_id(request)
    logger.exception("event=unexpected_error request_id=%s", request_id)
    error = ApiError(500, "internal_error", "Internal server error.")
    return JSONResponse(
        status_code=500,
        content=error_body(error, request_id),
        headers={"X-Request-Id": request_id},
    )


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/ready")
async def ready(request: Request):
    service: MomaskService | None = getattr(request.app.state, "service", None)
    if service is None or not service.loaded:
        return JSONResponse(
            status_code=503,
            content={"status": "not_ready", "reason": "model_unavailable"},
        )
    return {
        "status": "ready",
        "device": service.actual_device,
        "models_dir": str(settings.models_dir),
        "cache_dir": str(settings.cache_dir),
        "models_loaded": True,
    }


@app.post("/generate")
async def generate(request: Request, payload: GenerateRequest):
    request_id = _request_id(request)
    lock: asyncio.Lock = request.app.state.generation_lock
    if lock.locked():
        raise ApiError(429, "concurrent_generation_limit", "Another generation request is already running.")

    service: MomaskService = request.app.state.service
    if not service.loaded:
        raise ApiError(503, "model_unavailable", "MoMask models are not loaded.")

    seed = secrets.randbits(32) if payload.random_seed else payload.seed
    if seed is None:
        seed = settings.default_seed

    tmp_dir = settings.tmp_root / request_id
    if tmp_dir.exists():
        shutil.rmtree(tmp_dir, ignore_errors=True)
    tmp_dir.mkdir(parents=True, exist_ok=False)

    async with lock:
        start = asyncio.get_running_loop().time()
        logger.info(
            "event=generation_start request_id=%s duration_ms=%s foot_ik=%s device=%s",
            request_id,
            payload.duration_ms,
            payload.foot_ik,
            service.actual_device,
        )
        try:
            result = await asyncio.wait_for(
                asyncio.to_thread(service.generate, payload, tmp_dir, int(seed)),
                timeout=settings.generation_timeout_sec,
            )
            content = result.path.read_bytes()
            elapsed_ms = int((asyncio.get_running_loop().time() - start) * 1000)
            logger.info(
                "event=generation_end request_id=%s frames=%s actual_duration_ms=%s foot_ik=%s device=%s elapsed_ms=%s",
                request_id,
                result.frames,
                result.duration_ms,
                result.foot_ik,
                result.device,
                elapsed_ms,
            )
            headers = {
                "Content-Disposition": 'attachment; filename="motion.bvh"',
                "Content-Length": str(len(content)),
                "Cache-Control": "no-store",
                "X-Request-Id": request_id,
                "X-Momask-Output-Type": "bvh",
                "X-Momask-Frames": str(result.frames),
                "X-Momask-Duration-Ms": str(result.duration_ms),
                "X-Momask-Requested-Duration-Ms": str(payload.duration_ms),
                "X-Momask-Seed": str(result.seed),
                "X-Momask-Foot-Ik": str(result.foot_ik).lower(),
                "X-Momask-Device": result.device,
            }
            return Response(content=content, media_type="application/octet-stream", headers=headers)
        except asyncio.TimeoutError as exc:
            raise ApiError(408, "generation_timeout", "Generation timed out.") from exc
        except ApiError:
            raise
        except Exception as exc:
            raise ApiError(422, "generation_failed", "MoMask generation failed.") from exc
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)
