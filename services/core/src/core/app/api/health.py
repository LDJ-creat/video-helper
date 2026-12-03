from __future__ import annotations

import asyncio
import logging
import time

from fastapi import APIRouter, Request
from starlette.concurrency import run_in_threadpool

from core.app.diagnostics.executables import check_ffmpeg, check_yt_dlp
from core.contracts.health import DependencyProbe, HealthResponse


router = APIRouter(tags=["health"])
logger = logging.getLogger(__name__)
_FAILED_YT_DLP_PROBE_RETRY_S = 30


async def _run_yt_dlp_probe() -> tuple[DependencyProbe, float]:
    started = time.monotonic()
    try:
        probe = await run_in_threadpool(check_yt_dlp)
    except Exception:
        logger.exception("Unexpected error while checking yt-dlp")
        probe = DependencyProbe(ok=False, message="yt-dlp probe failed", state="failed")
    finished = time.monotonic()
    logger.info("yt-dlp dependency probe state=%s elapsed_ms=%d", probe.state or "ready", (finished - started) * 1000)
    return probe, finished


def _get_yt_dlp_probe(request: Request) -> DependencyProbe:
    # This runs on the request event loop without awaiting between lookup and creation.
    state = request.app.state
    task: asyncio.Task[tuple[DependencyProbe, float]] | None = getattr(state, "yt_dlp_probe", None)
    if task is not None and task.done() and not task.cancelled():
        probe, finished = task.result()
        if probe.ok or time.monotonic() - finished < _FAILED_YT_DLP_PROBE_RETRY_S:
            return probe

    if task is None or task.done():
        state.yt_dlp_probe = asyncio.create_task(_run_yt_dlp_probe())

    return DependencyProbe(ok=False, state="pending")


@router.get("/health")
async def health(request: Request) -> HealthResponse:
    ytdlp = _get_yt_dlp_probe(request)
    ffmpeg = await run_in_threadpool(check_ffmpeg)

    dependencies = {
        "ffmpeg": ffmpeg.to_payload(),
        "ytDlp": ytdlp.to_payload(),
    }

    ready = all(dep["ok"] for dep in dependencies.values())
    status = "ok" if ready else "degraded"

    return {
        "status": status,
        "ready": ready,
        "tsMs": int(time.time() * 1000),
        "dependencies": dependencies,
    }
