"""Limits, headers and the cookie: everything that is about who may ask, and how often."""

from __future__ import annotations

import json
from collections import OrderedDict, deque
from time import monotonic
from urllib.parse import urlsplit

from starlette.exceptions import HTTPException

COOKIE = "kuhu_session"
#: a request that changes something must carry this header.  A page on another site cannot
#: add it without our permission, which we never give (no CORS headers anywhere).
PROOF = b"x-kuhu"
SESSION_HOURS = {"person": 24 * 60, "therapist": 12}
JSON_LIMIT = 16_384

_SELF = "default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; img-src 'self' data: blob:; manifest-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
POLICY = _SELF + "; connect-src 'self'; media-src 'self' blob:; worker-src 'self'"
#: memory cards may not talk to any server, this one included
MEMORY_POLICY = _SELF + "; connect-src 'none'"


class Limiter:
    """At most ``most`` events per ``seconds`` for each key.  In memory: one process, small app."""

    def __init__(self) -> None:
        self._seen: OrderedDict[tuple[str, str], deque[float]] = OrderedDict()

    def allow(self, name: str, who: str, most: int, seconds: float) -> bool:
        now, key = monotonic(), (name, who)
        times = self._seen.setdefault(key, deque())
        self._seen.move_to_end(key)
        while times and now - times[0] > seconds:
            times.popleft()
        while len(self._seen) > 20_000:
            self._seen.popitem(last=False)
        if len(times) >= most:
            return False
        times.append(now)
        return True


class Guard:
    """Runs before the app sees a request, so a large or hostile one costs little."""

    def __init__(self, app, *, limiter: Limiter, behind_proxy: bool, audio_limit: int):
        self.app, self.limiter, self.behind_proxy, self.audio_limit = app, limiter, behind_proxy, audio_limit

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            if scope["type"] == "websocket":
                return await send({"type": "websocket.close", "code": 1008})
            return await self.app(scope, receive, send)
        headers = dict(scope["headers"])
        path, method = scope["path"], scope["method"]
        secure = scope["scheme"] == "https"
        client = scope["client"][0] if scope.get("client") else "unknown"
        if self.behind_proxy:
            # the last entry is the one our own proxy added
            client = headers.get(b"x-forwarded-for", client.encode()).decode("latin-1").split(",")[-1].strip()
            secure = secure or headers.get(b"x-forwarded-proto", b"") == b"https"
        scope.setdefault("state", {})
        scope["state"] |= {"client": client, "secure": secure}
        api = path.startswith("/api")

        extra = [
            (b"content-security-policy", (MEMORY_POLICY if path.startswith("/memory") else POLICY).encode()),
            (b"x-content-type-options", b"nosniff"), (b"referrer-policy", b"no-referrer"),
            (b"cross-origin-opener-policy", b"same-origin"), (b"cross-origin-resource-policy", b"same-origin"),
            (b"permissions-policy", b"microphone=(self), camera=(), geolocation=(), payment=(), usb=(), display-capture=()"
             if not path.startswith("/memory") else b"microphone=(), camera=(), geolocation=(), payment=(), usb=(), display-capture=()"),
            (b"cache-control", b"no-store" if api else b"no-cache"),
        ]
        if secure:
            extra.append((b"strict-transport-security", b"max-age=31536000"))

        async def reply(message):
            if message["type"] == "http.response.start":
                kept = [(k, v) for k, v in message["headers"] if k not in {name for name, _ in extra} and k != b"server"]
                message = {**message, "headers": kept + extra}
            await send(message)

        async def refuse(status: int, code: str):
            body = json.dumps({"detail": code}).encode()
            await reply({"type": "http.response.start", "status": status,
                         "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]})
            await reply({"type": "http.response.body", "body": body})

        if not api:
            return await self.app(scope, receive, reply)
        if not self.limiter.allow("any", client, 600, 60):
            return await refuse(429, "slow_down")
        if method not in ("GET", "HEAD"):
            origin = headers.get(b"origin", b"").decode("latin-1")
            host = headers.get(b"host", b"").decode("latin-1")
            if PROOF not in headers or (origin and urlsplit(origin).netloc != host):
                return await refuse(403, "wrong_site")
        kind = headers.get(b"content-type", b"").split(b";")[0].strip().lower()
        most = self.audio_limit if kind == b"audio/wav" else JSON_LIMIT
        declared = headers.get(b"content-length", b"0")
        if not declared.isdigit() or int(declared) > most:
            return await refuse(413, "too_long")
        seen = 0

        async def measured_receive():
            nonlocal seen
            message = await receive()
            seen += len(message.get("body", b""))
            if seen > most:
                raise HTTPException(413, "too_long")
            return message

        await self.app(scope, measured_receive, reply)
