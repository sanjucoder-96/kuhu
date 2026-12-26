"""What every group of routes shares: the records, the settings and "who is asking"."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from typing import Annotated, Any, Literal

from fastapi import Depends, HTTPException, Path, Query, Request

from .. import acoustics, practice, words
from ..config import Settings
from ..sarvam import Sarvam
from ..security import COOKIE, Limiter
from ..store import Store

Lang = Literal["en", "hi", "te"]
Processing = Literal["off", "unverified", "unknown", "on"]
#: a record number; larger ones cannot exist and would overflow the database
#: share of samples stuck at the top, counted by the recorder at the microphone's own rate
Overload = Annotated[float, Query(ge=0, le=1, allow_inf_nan=False)]
Id = Annotated[int, Path(ge=1, le=2**53)]


@dataclass
class Context:
    settings: Settings
    store: Store
    sarvam: Sarvam
    limiter: Limiter = field(default_factory=Limiter)

    def limit(self, name: str, who: Any, most: int, seconds: float) -> None:
        if not self.limiter.allow(name, str(who), most, seconds):
            raise HTTPException(429, "slow_down")

    def therapist_code(self) -> str:
        return (self.settings.therapist_code or self.store.enrolment_code()).replace("-", "").upper()

    def limits_of(self, person: dict[str, Any]) -> dict[str, Any]:
        return self.store.limits_of(person)[0] or dict(practice.DEFAULT_LIMITS)

    def public(self, account: dict[str, Any]) -> dict[str, Any]:
        shown = {k: account[k] for k in ("id", "role", "name", "lang", "created")}
        shown["simulated"] = bool(account["simulated"])
        if account["role"] == "therapist":
            return shown | {"enrolled": bool(account["enrolled"]), "invite": account["invite"] if account["enrolled"] else None}
        limits, by = self.store.limits_of(account)
        return shown | {"send_audio": bool(account["send_audio"]), "limits": limits or dict(practice.DEFAULT_LIMITS), "limits_by": by}

    def progress(self, person: dict[str, Any]) -> dict[str, Any]:
        return practice.progress(self.store.visits(person["id"]), self.store.recordings(person["id"]), person["utc_offset"])


def context(request: Request) -> Context:
    return request.app.state.context


Ctx = Annotated[Context, Depends(context)]


def signed_in(request: Request, ctx: Ctx) -> dict[str, Any]:
    token = request.cookies.get(COOKIE)
    account = ctx.store.by_session(token) if token else None
    if not account:
        raise HTTPException(401, "sign_in")
    return account


Anyone = Annotated[dict, Depends(signed_in)]


def a_person(account: Anyone) -> dict[str, Any]:
    if account["role"] != "person":
        raise HTTPException(403, "person_only")
    return account


def a_therapist(account: Anyone) -> dict[str, Any]:
    if account["role"] != "therapist":
        raise HTTPException(403, "therapist_only")
    return account


Person = Annotated[dict, Depends(a_person)]
Therapist = Annotated[dict, Depends(a_therapist)]


def open_visit(ctx: Context, visit_id: int, person: dict[str, Any]) -> dict[str, Any]:
    visit = ctx.store.visit(visit_id)
    if not visit or visit["person"] != person["id"]:
        raise HTTPException(404, "no_such_visit")
    if visit["finished"]:
        raise HTTPException(409, "visit_finished")
    return visit


async def sound(ctx: Context, request: Request):
    """The upload as bytes and as samples.  It is held in memory and then dropped."""
    data = await request.body()
    try:
        return data, acoustics.read_wav(data, max_seconds=ctx.settings.max_seconds)
    except acoustics.BadRecording as exc:
        raise HTTPException(422, "bad_recording") from exc


def microphone(name: str, quality: dict[str, Any]) -> str:
    """A short name for this microphone.  A telephone-band headset counts as another one,
    even when the phone gives it the same label."""
    return hashlib.sha256(f"{name}|{'narrow' if quality.get('narrowband') else 'wide'}".encode()).hexdigest()[:16]


def usual(ctx: Context, person: dict[str, Any], mic: str) -> dict[str, float | None]:
    recordings, reading = ctx.store.recordings(person["id"]), words.content(person["lang"])["reading"]
    return {m: practice.usual(recordings, m, mic, reading) for m in ("loudness_db", "pitch_sd_st")}
