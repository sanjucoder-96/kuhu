"""What gets into a recording: the person and their room, and nothing that the app adds itself."""

import time

import numpy as np
import pytest

from app import acoustics
from app.frames import power_db

from ..conftest import RATE, quiet, room, tone
from .test_conversation import talking

RECORD = """async (options) => {
  const { record } = await import('/js/mic.js');
  const began = performance.now();
  const seen = { ready: null };
  const take = await record({ ...options, onReady: () => { seen.ready = (performance.now() - began) / 1000; } });
  const bytes = new Uint8Array(await take.wav.arrayBuffer());
  let text = ''; for (let i = 0; i < bytes.length; i += 30000) text += String.fromCharCode(...bytes.subarray(i, i + 30000));
  return { wav: btoa(text), took: (performance.now() - began) / 1000, since: Number.isFinite(take.sincePlayback) ? take.sincePlayback : null, ...seen };
}"""


def samples(got):
    import base64

    return acoustics.read_wav(base64.b64decode(got["wav"]), max_seconds=60)


#: the loudspeaker stands next to the microphone, and the room rings for 0.3 s after the voice has ended
ECHO = """window.ownEnded = 0;
const play = HTMLMediaElement.prototype.play;
HTMLMediaElement.prototype.play = function () {
  for (const over of ['ended', 'pause']) this.addEventListener(over, () => { ownEnded = performance.now(); }, { once: true });
  return play.call(this);
};
mic.onopen = () => { const left = (ownEnded + 300 - performance.now()) / 1000; mic.rang = left; if (left > 0) mic.hear(210, left, 0.05); };"""


#: a slow phone draws the next picture just then, and gets half a second of sound all at once
BUSY = """window.AudioWorkletNode = class extends AudioWorkletNode {
  constructor(...all) {
    super(...all);
    setTimeout(() => { const until = performance.now() + 500; while (performance.now() < until); mic.stalled = true; }, 10);
  }
};"""


@pytest.mark.parametrize("hands_free, busy", [(True, False), (False, False), (True, True)])
def test_the_apps_own_voice_is_not_recorded(phone, sarvam, monkeypatch, hands_free, busy):
    came, real = [], acoustics.measure
    monkeypatch.setattr(acoustics, "measure", lambda x, **more: came.append(x) or real(x, **more))
    script = ECHO + (BUSY if busy else "") + ("localStorage.setItem('kuhu.hands_free', '1');" if hands_free else "")
    p = talking(phone, script, speech=room(np.r_[quiet(1.6), tone(1.6, 0.06), quiet(4.5)]))
    with p.tab.expect_response("**/turn?*", timeout=25000) as sent:
        if not hands_free:
            p.tap("speak")  # in the middle of the partner's line, which stops
    assert p.tab.evaluate("mic.rang") > 0.1, "the voice should still ring when the microphone opens"
    assert bool(p.tab.evaluate("mic.stalled")) == busy
    x = came[0]
    assert power_db(x)[:60].max() < -55, "the quiet moment is quiet"
    assert "since_playback=0." in sent.value.url
    result = acoustics.measure(x, task="speech", processing="off")
    assert result.problems == [] and result.noticed == []


def test_somebody_who_begins_at_once_is_heard_and_not_kept_waiting(phone):
    """v0.3 took their voice for the noise of the room, and then waited for it to become louder."""
    p = phone(speech=room(np.r_[tone(1.8, 0.06), quiet(9)]))
    got = p.tab.evaluate(RECORD, {"quietSeconds": 1.5})
    x = samples(got)
    assert got["took"] < 5.5 and len(x) / RATE < 4.5
    result = acoustics.measure(x, task="speech", processing="off")
    assert result.voice_s > 1.2 and result.values["pitch_hz"] == pytest.approx(140, abs=4)


def test_a_microphone_that_begins_with_nothing_is_waited_for(phone):
    p = phone(speech=np.r_[quiet(0.8), room(np.r_[quiet(1.2), tone(1.6, 0.06), quiet(5)])])
    x = samples(p.tab.evaluate(RECORD, {"quietSeconds": 1.5}))
    assert (np.abs(x[: RATE // 2]) > 0).mean() > 0.5, "digital silence is not the sound of a room"
    result = acoustics.measure(x, task="speech", processing="off")
    assert result.problems == [] and result.quality["room_shift_db"] < 1


def test_the_phone_does_not_record_its_own_vibration(phone):
    script = "navigator.vibrate = (ms) => { mic.hear(175, (ms + 50) / 1000, 0.05); window.buzzed = true; return true; };"
    sound = room(np.r_[quiet(2.2), tone(1.6, 0.06), quiet(6)])
    p = phone(speech=sound, script=script)
    x = samples(p.tab.evaluate(RECORD, {"quietSeconds": 1.5, "buzz": True}))
    assert p.tab.evaluate("window.buzzed") is True
    assert power_db(x)[: int(1.2 * 100)].max() < -55
    talk = np.concatenate([np.r_[tone(0.22, 0.06), quiet(0.08)] for _ in range(9)])
    early = phone(speech=room(np.r_[talk, quiet(6)]), script=script)
    early.tab.evaluate(RECORD, {"quietSeconds": 1.5, "buzz": True})
    assert early.tab.evaluate("window.buzzed") is None  # nothing is cut out of what they are saying


EAR = """async ([quiet, rest]) => {
  const { ear } = await import('/js/ear.js');
  const s = 0.0427, it = ear(quiet.map((l) => [l, s]));
  const voices = rest.map((l) => it.hear(l, s));
  return { room: it.room, spoke: it.spoke, silent: it.silent, voices };
}"""


def test_what_counts_as_a_voice_while_recording(phone):
    p = phone()
    hear = lambda quiet, rest: p.tab.evaluate(EAR, [quiet, rest])  # noqa: E731
    still, talk, soft, key = [-60.0] * 16, [-20.0] * 20, [-38.0] * 20, [-25.0]
    got = hear(still, talk + still * 4)
    assert got["spoke"] == pytest.approx(0.85, abs=0.1) and got["silent"] == pytest.approx(2.73, abs=0.1)
    # their own voice filled the quiet moment: the room is found as soon as they breathe
    got = hear(talk[:16], talk + still * 2)
    assert got["room"] < -55 and got["spoke"] > 1.4 and got["silent"] == pytest.approx(1.37, abs=0.1)
    # keys, cups and the neighbours do not keep the recording open; a voice that fades still does
    assert hear(still, talk + (still + key) * 4)["silent"] > 2.7
    assert hear(still, talk + [-47.0] * 60)["silent"] > 2.4
    assert hear(still, talk + soft * 3)["silent"] == 0
    assert hear(still, still)["spoke"] == 0  # nobody has spoken yet


def test_the_wait_is_short(phone, sarvam):
    """From the partner's last word to the moment the person may speak."""
    p = talking(phone, ECHO + "localStorage.setItem('kuhu.hands_free', '1');")
    p.tab.evaluate("new Promise((done) => { const look = () => (ownEnded ? done() : setTimeout(look, 10)); look(); })")
    began = time.monotonic()
    p.tab.locator(".live-line", has_text=p.words["listening"]).wait_for(timeout=8000)
    assert time.monotonic() - began < 2.2
