"""Kuhu's web server, put together from its parts."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import mimetypes
import sqlite3

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.requests import ClientDisconnect

from . import acoustics
from .config import ROOT, VERSION, Settings, load
from .routes import accounts, demo, talk, therapist, visits
from .routes.context import Context
from .sarvam import Sarvam
from .security import Guard, Limiter
from .store import Store

log = logging.getLogger("kuhu")
# not every system knows these, and a script served as plain text is refused by the browser
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("application/manifest+json", ".webmanifest")
mimetypes.add_type("font/woff2", ".woff2")
mimetypes.add_type("image/webp", ".webp")


def create_app(settings: Settings | None = None, store: Store | None = None, sarvam: Sarvam | None = None) -> FastAPI:
    settings = settings or load()
    context = Context(settings, store or Store(settings.database), sarvam or Sarvam(settings), Limiter())
    talks = talk.Talks()

    async def tidy() -> None:
        while True:
            context.store.forget_inactive(settings.keep_days)
            await asyncio.sleep(12 * 3600)

    @contextlib.asynccontextmanager
    async def lifespan(_: FastAPI):
        sweeping = asyncio.create_task(tidy())
        if not settings.therapist_code:
            log.warning("Therapists need this code to receive real people: %s", context.therapist_code())
        yield
        sweeping.cancel()
        for task in list(talks.tasks):
            task.cancel()
        await asyncio.gather(sweeping, *talks.tasks, return_exceptions=True)
        context.store.close()

    # no public description of the interface, and no interactive page for it
    app = FastAPI(title="Kuhu", version=VERSION, lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.context, app.state.talks = context, talks
    for part in (accounts, visits, talk, therapist, demo):
        app.include_router(part.api)

    @app.exception_handler(sqlite3.OperationalError)
    async def records_out_of_reach(_, exc: sqlite3.OperationalError):
        # a full disk, or another program holding the file: nothing was written, so asking again is safe
        log.error("The records could not be reached: %s", exc)
        return JSONResponse({"detail": "records_busy"}, 503)

    @app.exception_handler(ClientDisconnect)
    async def left(_, __):
        return JSONResponse({"detail": "gone"}, 499)

    @app.exception_handler(RequestValidationError)
    async def not_understood(_, exc: RequestValidationError):
        # the usual answer repeats what was sent, which may be someone's name or words
        return JSONResponse({"detail": "bad_request", "fields": sorted({str(e["loc"][-1])[:40] for e in exc.errors()})}, 422)

    @app.get("/api/health", include_in_schema=False)
    def health():
        """For the machine that restarts the server.  Says nothing about anybody."""
        try:
            context.store.check()
        except Exception:  # noqa: BLE001  whatever is wrong, the answer is the same
            return JSONResponse({"ok": False}, 503)
        return {"ok": True}

    @app.api_route("/api/{rest:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"], include_in_schema=False)
    def nothing_here(rest: str):
        return JSONResponse({"detail": "not_found"}, 404)

    app.add_middleware(Guard, limiter=context.limiter, behind_proxy=settings.behind_proxy, audio_limit=int(settings.max_seconds * acoustics.RATE * 2) + 1024)
    app.mount("/", StaticFiles(directory=ROOT / "app" / "static", html=True))
    return app
