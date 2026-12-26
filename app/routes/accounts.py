"""Accounts, consent, signing in, sharing, and taking everything back."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field

from .. import words
from ..config import VERSION
from ..security import COOKIE, SESSION_HOURS
from .context import Anyone, Context, Ctx, Id, Lang, Person, Therapist

api = APIRouter(prefix="/api")


class NewAccount(BaseModel):
    role: Literal["person", "therapist"]
    name: str = Field(min_length=1, max_length=60)
    lang: Lang
    #: the person ticked "keep my measurements"; without it there is nothing to run
    agree: Literal[True]
    send_audio: bool = False
    utc_offset: int = Field(default=330, ge=-840, le=840)
    #: therapists only: the code from the people who run this server
    code: str = Field(default="", max_length=40)


class AccountChange(BaseModel):
    lang: Lang | None = None
    send_audio: bool | None = None
    utc_offset: int | None = Field(default=None, ge=-840, le=840)


class Key(BaseModel):
    key: str = Field(min_length=1, max_length=60)


class Invite(BaseModel):
    code: str = Field(min_length=4, max_length=20)


class Share(Invite):
    #: the name the person was shown and agreed to
    therapist: int = Field(ge=1, le=2**53)
    days: Literal[90, 180, 365] = 180


def _remember(request: Request, response: Response, ctx: Context, account: dict[str, Any]) -> None:
    hours = SESSION_HOURS[account["role"]]
    response.set_cookie(COOKIE, ctx.store.sign_in(account["id"], hours), max_age=hours * 3600, httponly=True, samesite="strict",
                        secure=request.scope["state"]["secure"], path="/api")


@api.get("/status")
def status(ctx: Ctx):
    return {"version": VERSION, "sarvam": ctx.sarvam.online} | ({"diagnostics": True} if ctx.settings.diagnostics else {})


@api.get("/words/{lang}")
def screen_words(lang: Lang):
    return words.content(lang)["ui"]


@api.post("/accounts", status_code=201)
def create_account(body: NewAccount, request: Request, response: Response, ctx: Ctx):
    ctx.limit("new_account", request.scope["state"]["client"], 20, 3600)
    name = " ".join(body.name.split())
    if not name:
        raise HTTPException(422, "name")
    code = body.code.replace("-", "").replace(" ", "").upper()
    if code and body.role == "therapist" and code != ctx.therapist_code():
        raise HTTPException(403, "wrong_code")
    account, key = ctx.store.create_account(body.role, name, body.lang, utc_offset=body.utc_offset, enrolled=bool(code) and body.role == "therapist")
    if body.role == "person":
        ui = words.content(body.lang)["ui"]
        ctx.store.consent(account["id"], "keep_measurements", True, ui["agree_store"], body.lang)
        if body.send_audio:
            ctx.store.consent(account["id"], "send_audio", True, ui["agree_send"], body.lang)
    _remember(request, response, ctx, account)
    return ctx.public(ctx.store.account(account["id"])) | {"key": key}


@api.post("/session", status_code=204)
def sign_in(body: Key, request: Request, response: Response, ctx: Ctx):
    ctx.limit("sign_in", request.scope["state"]["client"], 10, 600)
    account = ctx.store.by_key(body.key)
    if not account or account["simulated"]:
        raise HTTPException(401, "bad_key")
    _remember(request, response, ctx, account)


@api.delete("/session", status_code=204)
def sign_out(request: Request, response: Response, ctx: Ctx):
    ctx.store.sign_out(request.cookies.get(COOKIE, ""))
    response.delete_cookie(COOKIE, path="/api")


@api.delete("/sessions", status_code=200)
def sign_out_others(account: Anyone, request: Request, ctx: Ctx):
    return {"signed_out": ctx.store.sign_out_others(account["id"], request.cookies[COOKIE])}


@api.post("/me/key")
def new_key(account: Anyone, request: Request, response: Response, ctx: Ctx):
    """For a lost phone or a key someone else has seen."""
    key = ctx.store.new_key(account["id"])
    _remember(request, response, ctx, account)
    return {"key": key}


@api.get("/me")
def me(account: Anyone, ctx: Ctx):
    shown = ctx.public(account)
    if account["role"] == "person":
        shown |= {"therapists": ctx.store.therapists_of(account["id"]), "notes": ctx.store.notes(account["id"])[:5],
                  "opened": ctx.store.opened(account["id"]), "keep_days": ctx.settings.keep_days}
    return shown


@api.patch("/me")
def change_me(body: AccountChange, account: Anyone, request: Request, ctx: Ctx):
    ctx.store.update_account(account["id"], lang=body.lang, utc_offset=body.utc_offset)
    if body.send_audio is not None and account["role"] == "person" and body.send_audio != bool(account["send_audio"]):
        ui = words.content(account["lang"])["ui"]
        ctx.store.consent(account["id"], "send_audio", body.send_audio, ui["agree_send"], account["lang"])
        if not body.send_audio:
            request.app.state.talks.forget_words(account["id"])
    return ctx.public(ctx.store.account(account["id"]))


@api.delete("/me", status_code=204)
def delete_me(account: Anyone, request: Request, response: Response, ctx: Ctx):
    request.app.state.talks.end_person(account["id"])
    ctx.store.delete_account(account["id"])
    response.delete_cookie(COOKIE, path="/api")


@api.get("/me/export")
def export(person: Person, ctx: Ctx):
    return {"account": ctx.public(person), "consents": ctx.store.consents(person["id"]), "opened_by": ctx.store.opened(person["id"], 1000),
            "visits": ctx.store.visits(person["id"]), "recordings": ctx.store.recordings(person["id"]), "notes": ctx.store.notes(person["id"]),
            "about": "Loudness is relative to this microphone's maximum. It is not sound pressure level."}


# --------------------------------------------------------------- sharing takes two steps
@api.post("/share/check")
def who_is(body: Invite, person: Person, ctx: Ctx):
    """Whose code is this?  Nothing is shared yet."""
    ctx.limit("share", person["id"], 10, 3600)
    found = ctx.store.therapist_with(body.code)
    if not found or not found["enrolled"]:
        raise HTTPException(404, "no_such_code")
    return {"id": found["id"], "name": found["name"]}


@api.post("/share")
def share(body: Share, person: Person, ctx: Ctx):
    ctx.limit("share", person["id"], 10, 3600)
    found = ctx.store.therapist_with(body.code)
    if not found or not found["enrolled"] or found["id"] != body.therapist:
        raise HTTPException(404, "no_such_code")
    ctx.store.share(person["id"], found["id"], body.days)
    ctx.store.consent(person["id"], f"share:{found['id']}", True, f"{words.content(person['lang'])['ui']['share_why']} ({found['name']}, {body.days})", person["lang"])
    return {"id": found["id"], "name": found["name"], "days": body.days}


@api.delete("/share/{therapist_id}", status_code=204)
def unshare(therapist_id: Id, person: Person, ctx: Ctx):
    if not ctx.store.can_see(therapist_id, person["id"]):
        return
    ctx.store.unshare(person["id"], therapist_id)
    ctx.store.consent(person["id"], f"share:{therapist_id}", False, "", person["lang"])


@api.post("/me/invite")
def new_invite(therapist: Therapist, ctx: Ctx):
    if not therapist["enrolled"]:
        raise HTTPException(403, "not_enrolled")
    return {"invite": ctx.store.new_invite(therapist["id"])}
