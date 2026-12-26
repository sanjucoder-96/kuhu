"""Taking turns: how long does a person wait for an answer, and how often are they cut off?

Part 1 runs the real server with a stand-in for Sarvam that takes a set time for each step, and
compares starting on the answer during the person's own pause with starting after it.
Part 2 simulates people whose pauses are longer or shorter and compares waiting a fixed time
with waiting as long as this person's own reading suggests.

The service times are assumptions.  ``python scripts/check_sarvam.py`` measures the real ones.
"""
import asyncio
import tempfile
import time

import numpy as np

from app.config import Settings
from app.main import create_app
from app.routes.talk import wait_for
from app.sarvam import Sarvam
from bench.common import RATE, save

STEPS = {"fast": (0.4, 0.5, 0.4), "usual": (0.8, 0.9, 0.7), "slow": (1.6, 2.0, 1.4)}  # listening, thinking, voice; seconds
WAITS = (1.8, 2.5, 4.0)
TURNS = 12


class Stand_in(Sarvam):
    def __init__(self, settings, steps):
        super().__init__(settings, client=object())
        self.steps, self.rng = steps, np.random.default_rng(1)

    async def _take(self, n):
        await asyncio.sleep(self.steps[n] * float(self.rng.lognormal(0, 0.2)))

    async def transcribe(self, wav, lang, *, talk=False):
        await self._take(0)
        return "we had tea with the neighbours"

    async def reply(self, system, turns):
        await self._take(1)
        return "That sounds nice. What did you talk about?"

    async def speak(self, text, lang):
        await self._take(2)
        return b"RIFF"


def speech(seconds, silence, seed):
    rng = np.random.default_rng(seed)
    t = np.arange(int(seconds * RATE)) / RATE
    phase = 2 * np.pi * np.cumsum(140 * (1 + 0.05 * np.sin(2 * np.pi * 1.5 * t))) / RATE
    voice = 0.05 * sum(np.sin(k * phase) / k for k in range(1, 15)) * np.minimum(1, np.minimum(t, seconds - t) / 0.02)
    x = np.r_[np.zeros(int(0.7 * RATE)), voice, np.zeros(int(silence * RATE))]
    return x + rng.normal(0, 2e-4, len(x))


def wav(x):
    import io
    import wave

    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setparams((1, 2, RATE, 0, "NONE", ""))
        w.writeframes((x * 32767).astype("<i2").tobytes())
    return out.getvalue()


async def person(http, app, n, wait, ahead):
    """One person has a conversation; returns the seconds from their last word to each answer."""
    head = {"X-Kuhu": "1", "X-Forwarded-For": f"10.0.{n // 250}.{n % 250}"}
    made = await http.post("/api/accounts", json={"role": "person", "name": "A", "lang": "en", "agree": True, "send_audio": True}, headers=head)
    head["Cookie"] = f"kuhu_session={made.cookies['kuhu_session']}"
    http.cookies.clear()
    visit = (await http.post("/api/visits", json={"comfort": "fine"}, headers=head)).json()["id"]
    at = f"/api/visits/{visit}/talk/family"
    await http.post(at, headers=head)
    silences = []
    for turn in range(3):
        x = speech(2.5, wait, n * 10 + turn)
        early = max(0.7, wait * 0.4)
        send = {"headers": head | {"Content-Type": "audio/wav"}}
        await asyncio.sleep(early)
        if ahead:
            asyncio.get_running_loop().create_task(http.post(f"{at}/ahead?turn={turn}", content=wav(x[: int((3.2 + early) * RATE)]), **send))
        await asyncio.sleep(wait - early)
        began = time.perf_counter()
        answer = await http.post(f"{at}/turn?turn={turn}&take=take-{n:05}-{turn}&processing=off&device=x", content=wav(x), **send)
        assert answer.status_code == 200, answer.text
        assert answer.json()["live"], answer.json()
        silences.append(wait + time.perf_counter() - began)
        await asyncio.sleep(0.1)
    return silences


async def waits():
    import httpx

    rows = []
    with tempfile.TemporaryDirectory() as folder:
        async def case(k, name, wait, ahead):
            settings = Settings(database=f"{folder}/{k}.db", api_key="x", ahead=ahead, behind_proxy=True, therapist_code="X" * 10)
            app = create_app(settings, sarvam=Stand_in(settings, STEPS[name]))
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost") as http:
                silences = np.concatenate([await person(http, app, n, wait, ahead) for n in range(TURNS // 3)])
            rows.append({"service": name, "pause_before_the_turn_ends_s": wait, "ahead": ahead, "turns": len(silences),
                         "silence_median_s": round(float(np.median(silences)), 2), "silence_worst_s": round(float(silences.max()), 2)})

        cases = [(name, wait, ahead) for name in STEPS for wait in WAITS for ahead in (False, True)]
        await asyncio.gather(*(case(k, *c) for k, c in enumerate(cases)))
    return sorted(rows, key=lambda r: (list(STEPS).index(r["service"]), r["pause_before_the_turn_ends_s"], r["ahead"]))


def cut_offs():
    """Longest pause inside each turn: log-normal around the person's own middle value."""
    rng = np.random.default_rng(2)
    rows = []
    for usual in (0.5, 0.8, 1.2, 1.8, 2.5):
        for name in ("0.8 s", "1.5 s", "2.5 s", "Kuhu, from this person's own reading"):
            cut, waited = [], []
            for _ in range(400):
                own = usual * rng.lognormal(0, 0.25)
                reading = own * rng.lognormal(0, 0.35, 8)
                talk = own * rng.lognormal(0, 0.45, 25)
                wait = wait_for(list(reading)) if name.startswith("Kuhu") else float(name.split()[0])
                cut.append((talk > wait).mean())
                waited.append(wait)
            rows.append({"longest_pause_s": usual, "rule": name, "cut_off": round(float(np.mean(cut)), 3), "waits_s": round(float(np.mean(waited)), 2)})
    return rows


def main() -> None:
    started = time.time()
    rows, turns = asyncio.run(waits()), cut_offs()
    for row in rows + turns:
        print(row)
    save("conversation", "simulated", "The real server with a stand-in for Sarvam, and simulated pauses.", rows, started=started, cut_offs=turns,
         assumed_seconds={k: dict(zip(("listening", "thinking", "voice"), v, strict=True)) for k, v in STEPS.items()},
         limits=["The service times and the pauses are assumptions, not measurements of Sarvam or of patients.", "The phone's own network time is not included."])


if __name__ == "__main__":
    main()
