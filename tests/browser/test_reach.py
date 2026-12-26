"""Can everyone use it?  Screen readers, keyboards, zoom, small phones and trembling hands."""

import os
import random
import re
from pathlib import Path

import pytest

from app.samples import add_history

LANGS = ["en", "hi", "te"]
AXE = Path(os.environ.get("AXE", Path(__file__).parent / "axe.min.js"))


def walk(p):
    """Every kind of screen a person meets, by name."""
    yield "home"
    p.tap("start_today")
    p.tab.locator(".choice, .face").first.wait_for()
    yield "comfort"
    p.tap("fine")
    p.button("skip").wait_for()
    yield "medicine"
    p.tap("skip")
    p.button("speak").wait_for()
    yield "measure"
    for _ in range(3):
        p.speak()
        p.button("next").wait_for()
        yield "result"
        p.tap("next")
        p.button("speak").wait_for()
    yield "practice"
    p.tab.goto(p.server.url)
    p.button("resume").wait_for()
    p.tap("progress")
    p.tab.locator("h1").wait_for()
    yield "progress"
    p.tap("settings")
    p.button("easier").wait_for()
    yield "settings"
    for part in ("share_title", "easier", "language", "my_data"):
        p.tap(part)
        p.button(part).wait_for(state="detached")
        yield part
        p.tap("back")
        p.button("easier").wait_for()


@pytest.mark.skipif(not AXE.exists(), reason="put axe.min.js (npm axe-core) next to this file")
@pytest.mark.parametrize("lang", LANGS)
def test_no_known_accessibility_faults(phone, lang):
    p = phone(lang)
    code = AXE.read_text()
    faults = []

    def look(name):
        p.pause()
        p.tab.evaluate(code)
        found = p.tab.evaluate("axe.run(document, { resultTypes: ['violations'], runOnly: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa', 'best-practice'] }).then((r) => r.violations.map((v) => [v.id, v.impact, v.nodes.slice(0, 3).map((n) => n.html.slice(0, 160) + ' | ' + (n.any[0]?.message || ''))]))")
        faults.extend((name, *f) for f in found)

    look("welcome")
    p.join()
    for name in walk(p):
        look(name)
    long, key = p.server.store.create_account("person", "Asha", lang)
    add_history(p.server.store, long["id"], random.Random(7), 6.0, 0.9, 18, 0.5)
    p.api("POST", "/api/session", {"key": key})
    p.tab.goto(p.server.url)
    p.tap("progress")
    p.tab.locator("svg.chart, .chart svg").first.wait_for()
    look("progress with charts")
    for path in ("/memory/", "/check/", "/evidence/", "/demo/"):
        p.tab.goto(p.server.url + path)
        p.tab.locator("h1").first.wait_for()
        look(path)
    assert not faults, "\n".join(map(str, faults))


@pytest.mark.parametrize("lang,width,height,script", [("en", 360, 640, ""), ("hi", 320, 568, ""), ("te", 360, 640, ""), ("te", 320, 568, "localStorage.setItem('kuhu.big_text', '1')"), ("en", 640, 360, "")])
def test_nothing_is_cut_off_on_small_phones(phone, lang, width, height, script):
    p = phone(lang, width=width, height=height, script=script)
    p.join()
    wrong = []
    for name in walk(p):
        p.pause()
        wrong += p.tab.evaluate("""(name) => {
          const out = [];
          if (document.documentElement.scrollWidth > innerWidth + 1) out.push(`${name}: page is ${document.documentElement.scrollWidth} wide`);
          for (const e of document.querySelectorAll("button, a, input, h1, .say, .live-line")) {
            const b = e.getBoundingClientRect();
            if (b.width < 2 || getComputedStyle(e).visibility === "hidden" || e.closest(".hide")) continue;
            if (b.left < -1 || b.right > innerWidth + 1) out.push(`${name}: ${e.className || e.tagName} ${Math.round(b.left)}..${Math.round(b.right)}`);
            if (e.scrollWidth > e.clientWidth + 2 && getComputedStyle(e).overflow !== "visible") out.push(`${name}: words cut in ${e.className || e.tagName}`);
          }
          const main = document.querySelector(".dock .capsule");
          if (main) { const b = main.getBoundingClientRect(); if (b.bottom > innerHeight + 1 || b.top < 0) out.push(`${name}: the main button is off the screen`);
            else for (const y of [b.top + 6, b.bottom - 6]) if (!main.contains(document.elementFromPoint(b.left + b.width / 2, y))) out.push(`${name}: something covers the main button`); }
          return out;
        }""", name)
    assert not wrong, "\n".join(wrong)


def test_everything_can_be_done_from_the_keyboard(phone):
    p = phone(touch=False, width=1000, height=800)
    p.join()

    def press(name):
        want = p.words[name]
        for _ in range(40):
            p.tab.keyboard.press("Tab")
            on = p.tab.evaluate("[document.activeElement.innerText || document.activeElement.ariaLabel || '', getComputedStyle(document.activeElement).outlineStyle, document.activeElement.matches(':focus-visible')]")
            if on[0].strip() == want:
                assert on[1] != "none" and on[2], f"no visible mark on {name}"
                p.pause()
                p.tab.keyboard.press("Enter")
                return
        raise AssertionError(f"{name} cannot be reached with Tab")

    press("start_today")
    p.tab.wait_for_timeout(200)
    assert p.tab.evaluate("document.activeElement.tagName") == "H1"  # a new page starts at its title
    press("fine")
    press("skip")
    press("speak")
    p.tab.locator(".capsule.live").wait_for()
    p.tab.wait_for_timeout(2400)
    p.tab.keyboard.press("Enter")  # still on the same button
    p.tab.locator(".result").wait_for()
    press("next")
    p.button("speak").wait_for()


def test_big_targets_with_room_between_them(phone):
    """39 people with Parkinson's hit 14 mm targets 97.8% of the time and 7 mm targets 79.8%
    (Nunes 2015).  14 mm is about 88 CSS px on a phone; controls of the practice are at least 64 tall."""
    p = phone()
    p.join()
    small = []
    for name in walk(p):
        p.pause()
        for text, w, h in p.tab.evaluate("[...document.querySelectorAll('button, a')].map((e) => [e.innerText || e.className, e.getBoundingClientRect()]).filter(([, b]) => b.width).map(([t, b]) => [t, Math.round(b.width), Math.round(b.height)])"):
            if h < 48 or w < 48:
                small.append((name, text, w, h))
        if name in ("home", "measure", "practice"):
            box = p.tab.locator(".dock .capsule").first.bounding_box()
            assert box["height"] >= 80 and box["width"] >= 150, (name, box)
    assert not small, small


def test_calm_mode_stops_all_movement(phone):
    p = phone(reduced_motion="reduce")
    p.join()
    p.start()
    p.tap("speak")
    p.tab.locator(".capsule.live").wait_for()
    p.tab.wait_for_timeout(1200)
    moving = p.tab.evaluate("document.getAnimations().filter((a) => a.playState === 'running' && a.effect.getComputedTiming().duration > 20).map((a) => a.animationName || a.transitionProperty)")
    p.finish_speaking(0.5)
    assert not moving, moving


def test_a_trembling_finger_does_not_press_twice_or_miss(phone):
    """Taps that slide up to 40 px, and that land twice within 200 ms."""
    p = phone()
    p.join()
    box = p.button("start_today").bounding_box()
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    client = p.tab.context.new_cdp_session(p.tab)

    def tap(slide):
        client.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": x, "y": y}]})
        for step in range(1, 5):
            client.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": [{"x": x + slide * step / 4, "y": y}]})
        client.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})

    p.pause()
    tap(36)
    p.tab.wait_for_timeout(120)
    tap(5)
    p.tab.wait_for_timeout(700)
    # exactly one step on: the comfort question, still unanswered
    assert p.button("fine").count() == 1
    assert not re.search(r"visit", " ".join(r["id"] for r in p.recordings()))
