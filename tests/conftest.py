import asyncio
import io
import itertools
import wave

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.sarvam import Sarvam

RATE = 16000
CODE = "CLINIC2345"
_take = itertools.count(1)


def tone(seconds, level=0.1, pitch=140.0):
    """A voice-like buzz with moving pitch."""
    t = np.arange(int(seconds * RATE)) / RATE
    phase = 2 * np.pi * np.cumsum(pitch * (1 + 0.05 * np.sin(2 * np.pi * 1.5 * t))) / RATE
    return level * sum(np.sin(k * phase) / k for k in range(1, 15)) * np.minimum(1, np.minimum(t, seconds - t) / 0.02)


def quiet(seconds):
    return np.zeros(int(seconds * RATE))


def whisper(seconds, level=0.01, seed=5):
    """Breath shaped into syllables: sound that has no voice in it."""
    n = int(seconds * RATE)
    spectrum, hz = np.fft.rfft(np.random.default_rng(seed).normal(0, 1, n)), np.fft.rfftfreq(n, 1 / RATE)
    x = np.fft.irfft(spectrum * (np.exp(-(((hz - 1500) / 500) ** 2)) + 0.6 * np.exp(-(((hz - 3000) / 600) ** 2))), n)
    return level * x / x.std() * (0.55 + 0.45 * np.sin(2 * np.pi * 3.5 * np.arange(n) / RATE))


def room(x, noise=0.0002, seed=0):
    return x + np.random.default_rng(seed).normal(0, noise, len(x))


def spoken(level=0.1, pitch=140.0, noise=0.0002, pause=0.5, tail=1.0):
    """Two phrases with a pause between, and quiet at both ends."""
    return room(np.concatenate([quiet(0.7), tone(1.4, level, pitch), quiet(pause), tone(1.2, level, pitch), quiet(tail)]), noise)


def wav(x, rate=RATE):
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
    return out.getvalue()


class FakeSarvam(Sarvam):
    """Answers from a script, after ``wait`` seconds; ``fail`` makes every call raise."""

    def __init__(self, settings):
        super().__init__(settings, client=object())
        self.heard, self.say, self.fail, self.wait, self.asked = "hello there", "And then?", None, 0.0, []
        self.sounds = []  # what was sent to be recognised

    async def _step(self, *what):
        self.asked.append(what)
        if self.wait:
            await asyncio.sleep(self.wait)
        if self.fail:
            raise self.fail

    async def transcribe(self, wav, lang, *, talk=False):
        self.sounds.append(wav)
        await self._step("listen", lang, talk)
        return self.heard

    async def reply(self, system, turns):
        await self._step("think", system, [dict(t) for t in turns])
        return self.say

    async def speak(self, text, lang):
        await self._step("speak", text)
        return b"RIFF"

    def count(self, kind):
        return sum(a[0] == kind for a in self.asked)


class Someone:
    """One signed-in browser."""

    def __init__(self, http, **made):
        self.http, self.cookie, self.__dict__["info"] = http, None, made

    def __call__(self, method, path, **more):
        headers = {"X-Kuhu": "1"} | more.pop("headers", {})
        if self.cookie:
            headers["Cookie"] = f"kuhu_session={self.cookie}"
        self.http.cookies.clear()
        r = self.http.request(method, path, headers=headers, **more)
        if "kuhu_session" in r.cookies:
            self.cookie = r.cookies["kuhu_session"]
        self.http.cookies.clear()
        return r

    def visit(self, comfort="fine", **more):
        r = self("POST", "/api/visits", json={"comfort": comfort, **more})
        assert r.status_code == 201, r.text
        return r.json()

    def record(self, visit, step, x, processing="off", device="phone mic", take=None, **more):
        params = {"step": step, "processing": processing, "device": device, "take": take or f"take-{next(_take):08}", **more}
        return self("POST", f"/api/visits/{visit['id']}/recordings", params=params, content=wav(x), headers={"Content-Type": "audio/wav"})

    def check_in(self, visit, level=0.05):
        self.record(visit, "hold", room(np.r_[quiet(0.7), tone(3, level), quiet(1)]))
        return self.record(visit, "reading", spoken(level=level)).json()

    def finish(self, visit, comfort="fine"):
        return self("POST", f"/api/visits/{visit['id']}/finish", json={"comfort": comfort})

    def begin(self, visit, scene="family"):
        r = self("POST", f"/api/visits/{visit['id']}/talk/{scene}")
        assert r.status_code == 201, r.text
        return r.json()

    def turn(self, visit, x, turn=0, scene="family", take=None, **more):
        params = {"turn": turn, "take": take or f"take-{next(_take):08}", "processing": "off", "device": "phone mic", **more}
        return self("POST", f"/api/visits/{visit['id']}/talk/{scene}/turn", params=params, content=wav(x), headers={"Content-Type": "audio/wav"})

    def ahead(self, visit, x, turn=0, scene="family"):
        return self("POST", f"/api/visits/{visit['id']}/talk/{scene}/ahead", params={"turn": turn}, content=wav(x), headers={"Content-Type": "audio/wav"})


class Site:
    def __init__(self, http):
        self.http = http
        self.context = http.app.state.context
        self.store, self.sarvam = self.context.store, self.context.sarvam

    def join(self, role="person", name="Asha", lang="en", **more):
        if role == "therapist":
            more = {"code": CODE} | more
        someone = Someone(self.http)
        r = someone("POST", "/api/accounts", json={"role": role, "name": name, "lang": lang, "agree": True, **more})
        assert r.status_code == 201, r.text
        someone.info = r.json()
        return someone

    def share(self, person, therapist, days=180):
        code = therapist("GET", "/api/me").json()["invite"]
        found = person("POST", "/api/share/check", json={"code": code}).json()
        r = person("POST", "/api/share", json={"code": code, "therapist": found["id"], "days": days})
        assert r.status_code == 200, r.text
        return found["id"]


def _site(fake, **settings):
    chosen = Settings(database=":memory:", therapist_code=CODE, **settings)
    return create_app(chosen, sarvam=FakeSarvam(chosen) if fake else None)


@pytest.fixture
def site():
    with TestClient(_site(False)) as http:
        yield Site(http)


@pytest.fixture
def live():
    with TestClient(_site(True)) as http:
        yield Site(http)
