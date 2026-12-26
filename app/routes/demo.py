"""The public demonstration at /demo/: the app's own measuring, for a sound that nobody signs in for.

The sound is measured in memory and dropped.  No account, no record and no Sarvam call is involved.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool

from .. import acoustics
from .context import Ctx, Overload, Processing, sound

api = APIRouter(prefix="/api/demo")

MOST_SECONDS = 24


@api.post("/measure")
async def measure(request: Request, ctx: Ctx, processing: Processing = "unknown", clipped: Overload = 0):
    if not ctx.settings.demo:
        raise HTTPException(404, "not_found")
    ctx.limit("demo", request.state.client, 150, 600)
    _, samples = await sound(ctx, request)
    if len(samples) > MOST_SECONDS * acoustics.RATE:
        raise HTTPException(413, "too_long")
    result = await run_in_threadpool(acoustics.measure, samples, task="speech", processing=processing, clipped=clipped)
    return {"values": result.values, "problems": result.problems}
