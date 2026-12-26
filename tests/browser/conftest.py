"""Tests in a real Chrome against a real server.  They are skipped where either is missing.

    pip install playwright && python -m pytest tests/browser

The microphone is replaced by a voice-like sound that each test can make louder, cut off, or
take away; everything after it (recorder, worklet, upload, server) is the real thing.
"""

import asyncio
import base64
import json
import os
import re
import socket
import threading
import time

import numpy as np
import pytest

from app import words
from app.config import Settings
from app.main import create_app

from ..conftest import CODE, FakeSarvam, quiet, room, tone, wav

playwright = pytest.importorskip("playwright.sync_api")
CHROME = os.environ.get("CHROME", "/usr/bin/google-chrome")
if not os.path.exists(CHROME):
    pytest.skip("Google Chrome is not installed", allow_module_level=True)

SPEECH = np.r_[quiet(0.9), tone(1.6, 0.06), quiet(4.5)]
MICROPHONE = """(() => {
  const raw = Uint8Array.from(atob("%s"), (c) => c.charCodeAt(0));
  window.mic = { gain: 1, settings: { echoCancellation: false, autoGainControl: false, noiseSuppression: false }, opened: 0, error: null };
  navigator.mediaDevices.getUserMedia = async (want) => {
    mic.opened += 1;
    mic.want = want;
    if (mic.error) throw new DOMException("test", mic.error);
    const own = new AudioContext();
    await own.resume();
    const source = own.createBufferSource();
    source.buffer = await own.decodeAudioData(raw.slice().buffer);
    source.loop = true;
    const gain = own.createGain();
    gain.gain.value = mic.gain;
    const out = own.createMediaStreamDestination();
    source.connect(gain).connect(out);
    source.start();
    const track = out.stream.getAudioTracks()[0];
    Object.defineProperty(track, "label", { value: "Test microphone" });
    track.getSettings = () => mic.settings;
    const stop = track.stop.bind(track);
    track.stop = () => { stop(); if (own.state !== "closed") own.close(); };
    mic.track = track;
    mic.level = gain.gain;
    mic.hear = (hz, seconds, level) => { // another sound in the same room
      const buzz = own.createOscillator(), amount = own.createGain();
      buzz.type = "sawtooth";
      buzz.frequency.value = hz;
      amount.gain.value = level;
      buzz.connect(amount).connect(out);
      buzz.start();
      buzz.stop(own.currentTime + seconds);
    };
    mic.onopen?.();
    return out.stream;
  };
})()"""


class Speaker(FakeSarvam):
    """Sarvam as the browser meets it: with a voice that can be played, and a switch."""

    live = False

    @property
    def online(self):
        return self.live

    async def speak(self, text, lang):
        await super().speak(text, lang)
        return wav(tone(1.2, 0.05))


class Server:
    def __init__(self, folder):
        settings = Settings(database=str(folder / "browser.db"), therapist_code=CODE)
        self.sarvam = Speaker(settings)
        self.app = create_app(settings, sarvam=self.sarvam)
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        import uvicorn

        self.uvicorn = uvicorn.Server(uvicorn.Config(self.app, host="127.0.0.1", port=self.port, log_level="error"))
        self.thread = threading.Thread(target=lambda: asyncio.run(self.uvicorn.serve()), daemon=True)
        self.thread.start()
        while not self.uvicorn.started:
            time.sleep(0.02)
        self.url = f"http://localhost:{self.port}"
        self.store = self.app.state.context.store

    def stop(self):
        self.uvicorn.should_exit = True
        self.thread.join(5)


@pytest.fixture(scope="session")
def server(tmp_path_factory):
    running = Server(tmp_path_factory.mktemp("browser"))
    yield running
    running.stop()


@pytest.fixture(scope="session")
def browser():
    with playwright.sync_playwright() as p:
        chrome = p.chromium.launch(executable_path=CHROME, args=["--autoplay-policy=no-user-gesture-required"])
        yield chrome
        chrome.close()


class Screen:
    """A phone with Kuhu open on it."""

    def __init__(self, tab, server, lang):
        self.tab, self.server, self.lang = tab, server, lang
        self.words = words.content(lang)["ui"]
        self.problems = []
        tab.on("pageerror", lambda e: self.problems.append(str(e)))
        tab.on("console", lambda m: self.problems.append(m.text) if m.type == "error" and "Failed to load resource" not in m.text else None)

    def button(self, name, /, **values):
        text = self.words.get(name, name)
        for key, value in values.items():
            text = text.replace(f"{{{key}}}", str(value))
        return self.tab.get_by_role("button", name=text, exact=True)

    def tap(self, name, /, **values):
        self.pause()
        self.button(name, **values).first.click()

    def api(self, method, path, body=None):
        return self.tab.evaluate("""async ([method, path, body]) => {
          const r = await fetch(path, { method, headers: { "X-Kuhu": "1", "Content-Type": "application/json" }, body: body && JSON.stringify(body) });
          const text = await r.text();
          return { status: r.status, body: text ? JSON.parse(text) : null };
        }""", [method, path, body])

    def join(self, name="Asha", limits=None, **more):
        """An account without the forms, and a therapist who asks for little: a short rest, few tries."""
        me = self.api("POST", "/api/accounts", {"role": "person", "name": name, "lang": self.lang, "agree": True} | more)["body"]
        self.person = me["id"]
        limits = self.server.app.state.context.limits_of(self.server.store.account(me["id"])) | {"rest_s": 3, "tries": 4, "visits_per_day": 4} | (limits or {})
        helper, _ = self.server.store.create_account("therapist", "Dr Rao", "en", enrolled=True)
        self.server.store.share(me["id"], helper["id"], 30)  # limits hold only while they may see the person
        self.server.store.set_limits(me["id"], helper["id"], limits)
        self.tab.reload()
        self.button("start_today").wait_for()
        return me

    def start(self):
        self.tap("start_today")
        self.tap("fine")
        self.tap("skip")
        self.button("speak").wait_for()

    def pause(self):
        """Longer than the filter for trembling double taps."""
        self.tab.wait_for_timeout(480)

    def speak(self, seconds=2.4):
        self.tap("speak")
        self.finish_speaking(seconds)

    def finish_speaking(self, seconds=2.4):
        self.tab.locator(".capsule.live").wait_for()
        self.tab.wait_for_timeout(int(seconds * 1000))
        self.tab.locator(".capsule.live").click()
        self.tab.locator(".capsule.busy, .capsule.live").first.wait_for(state="detached")

    def recordings(self):
        return self.server.store.recordings(self.person)

    @property
    def notice(self):
        self.tab.locator("#notice.on", has_text=re.compile(r"\S")).wait_for()
        return self.tab.locator("#notice").inner_text()


@pytest.fixture
def sarvam(server):
    """Sarvam is switched on for this test."""
    server.sarvam.live, server.sarvam.asked = True, []
    yield server.sarvam
    server.sarvam.live, server.sarvam.heard, server.sarvam.say, server.sarvam.wait, server.sarvam.fail = False, "hello there", "And then?", 0.0, None


@pytest.fixture
def phone(browser, server):
    """``phone(lang=..., width=..., script=..., speech=...)`` opens Kuhu on a new phone."""
    contexts, screens = [], []
    server.app.state.context.limiter.__init__()  # all these phones share one address

    def open_(lang="en", width=390, height=844, script="", path="/", touch=True, speech=None, **more):
        context = browser.new_context(viewport={"width": width, "height": height}, has_touch=touch, is_mobile=touch, locale=f"{lang}-IN", **more)
        context.set_default_timeout(12000)
        sound = base64.b64encode(wav(room(SPEECH) if speech is None else speech)).decode()
        context.add_init_script(MICROPHONE % sound)
        if script:
            context.add_init_script(script)
        contexts.append(context)
        tab = context.new_page()
        screen = Screen(tab, server, lang)
        screens.append(screen)
        tab.goto(server.url + path)
        tab.locator("h1").first.wait_for()
        return screen

    yield open_
    for screen in screens:
        assert not screen.problems, json.dumps(screen.problems)
    for context in contexts:
        context.close()
