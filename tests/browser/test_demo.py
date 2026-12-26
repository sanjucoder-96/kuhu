"""The demonstration must show what the app does, not something that looks like it."""
import re

import numpy as np

from app import change
from app.change import assess
from bench import rules


def test_the_rule_in_the_browser_is_the_rule_in_the_app(phone):
    rng = np.random.default_rng(4)
    people = [(rng.normal(0, 2, 24) + np.r_[np.zeros(8), np.full(16, step)]).round(6).tolist() for step in (0, 0, 2, 3, 5, 5, 8, -5)]
    tab = phone(path="/demo/").tab
    got = tab.evaluate("""async (people) => {
      const r = await import("/demo/rule.js");
      return people.map((v) => v.map((_, i) => { const s = v.slice(0, i + 1); return [r.evidence(s.slice(1)), r.kuhuSays(s), r.tTestSays(s)]; }));
    }""", people)
    called = 0
    for values, rows in zip(people, got, strict=True):
        # the benchmark's t-test leaves the rehearsal day out before it starts
        tested = rules.t_test(np.array([values[1:]]))[0]
        for day, (found, kuhu, simple) in enumerate(rows, 1):
            expected = change.evidence(values[1:day])
            assert abs(found - expected) <= 1e-6 * expected + 1e-9
            assert kuhu == (assess("loudness_db", values[:day]).status in ("higher", "lower"))
            assert simple == (day > 1 and bool(tested[day - 2] > 20))
            called += kuhu
    assert called > 10


def open_demo(phone, **more):
    p = phone(path="/demo/", **more)
    p.tab.locator("html[data-ready]").wait_for()
    p.tab.locator(".is-kuhu .value", has_text="dB").first.wait_for()
    return p


def trick(p, name):
    p.tab.get_by_role("button", name=name).click()
    p.tab.wait_for_load_state("networkidle")
    p.tab.wait_for_timeout(300)


def says(p, who):
    return p.tab.locator(f".read.is-{who} .value").inner_text(), p.tab.locator(f".read.is-{who} .judged").inner_text()


def test_tricks_are_measured_by_the_app_itself_and_nothing_is_kept(phone, server):
    before = server.store._one("SELECT (SELECT COUNT(*) FROM recording) + (SELECT COUNT(*) FROM account) + (SELECT COUNT(*) FROM session) AS n")
    p = open_demo(phone)
    trick(p, "Speak 5 dB stronger")
    assert says(p, "truth")[0] == "+5.0 dB" and says(p, "kuhu") == ("+5.0 dB", "Right. “Your voice got stronger”")
    trick(p, "Let the phone even it out")
    assert says(p, "simple")[1].startswith("Fooled.") and says(p, "kuhu") == ("No number", "Not fooled. The phone changes loudness by itself.")
    trick(p, "Let the phone even it out")
    trick(p, "Pause longer")
    assert says(p, "kuhu")[1].startswith("Right.")
    assert "Kuhu gave no number: 1." in p.tab.locator("#sound .tally").inner_text()
    assert server.store._one("SELECT (SELECT COUNT(*) FROM recording) + (SELECT COUNT(*) FROM account) + (SELECT COUNT(*) FROM session) AS n") == before


VOICE = """() => { navigator.mediaDevices.getUserMedia = async () => {
  const own = new AudioContext(); await own.resume();
  const buzz = own.createOscillator(), gain = own.createGain(), out = own.createMediaStreamDestination(), t = own.currentTime;
  buzz.type = "sawtooth"; buzz.frequency.setValueAtTime(130, t); buzz.frequency.linearRampToValueAtTime(150, t + 5);
  gain.gain.setValueAtTime(0.0001, t);
  for (const [at, v] of [[1.2, 0.12], [2.6, 0.0001], [3.2, 0.12], [4.6, 0.0001]].slice(0, PARTS * 2)) gain.gain.setTargetAtTime(v, t + at, 0.01);
  buzz.connect(gain).connect(out); buzz.start();
  const track = out.stream.getAudioTracks()[0];
  track.getSettings = () => ({ echoCancellation: false, autoGainControl: false, noiseSuppression: false });
  return out.stream;
}; }"""


def test_the_visitors_own_voice(phone):
    p = open_demo(phone)
    p.tab.evaluate(VOICE.replace("PARTS", "1"))
    p.tab.get_by_role("button", name="Use my own voice").click()
    p.tab.get_by_text("Two sentences with a short pause").wait_for(timeout=15000)
    p.tab.evaluate(VOICE.replace("PARTS", "2"))
    p.tab.get_by_role("button", name="Use my own voice").click()
    p.tab.get_by_role("button", name="Back to the made-up voice").wait_for(timeout=15000)
    trick(p, "Pause longer")
    value = says(p, "kuhu")[0]
    assert abs(float(re.sub("[^0-9.]", "", value) or 0)) < 0.5, value


def test_a_hundred_people_and_the_wait(phone):
    p = open_demo(phone)
    p.tab.get_by_role("radio", name="A lot").check()
    p.tab.get_by_role("button", name="A month for 100 people").click()
    p.tab.locator("#calendar .tally", has_text="Nobody").wait_for()
    simple, kuhu = map(int, p.tab.locator(".crowd .value").all_inner_texts())
    assert kuhu <= 18 < 35 <= simple  # about 5 and 57; these limits are four standard errors away
    talk = p.tab.locator(".speaks")
    talk.click()
    talk.click()
    p.tab.get_by_text("I will answer that now").wait_for()
    talk.click()
    assert "drops its half-made answer" in p.tab.locator(".lane.is-kuhu").inner_text()
    talk.click()
    p.tab.get_by_text("It dropped 1 half-made answer").wait_for()


def test_the_server_is_away(phone):
    p = open_demo(phone)
    p.tab.route("**/api/demo/measure*", lambda route: route.abort())
    p.tab.get_by_role("button", name="Slam a door").click()
    p.tab.get_by_text("The server could not be reached").wait_for()
