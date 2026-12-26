"""Can everyone use it?  Screen readers, keyboards, zoom, small phones and trembling hands."""

import base64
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
    for path in ("/memory/", "/check/", "/evidence/", "/demo/", "/credits/"):
        p.tab.goto(p.server.url + path)
        p.tab.locator("h1").first.wait_for()
        look(path)
    assert not faults, "\n".join(map(str, faults))


@pytest.mark.parametrize("lang,width,height,script", [("en", 360, 640, ""), ("hi", 320, 568, ""), ("te", 360, 640, ""), ("te", 320, 568, "localStorage.setItem('kuhu.big_text', '1')"), ("en", 640, 360, ""), ("te", 275, 523, "")])
def test_nothing_is_cut_off_on_small_phones(phone, lang, width, height, script):
    """The last one is a common phone on which somebody has enlarged all pages by half."""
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


@pytest.mark.parametrize("lang,width,height,script", [("en", 640, 360, ""), ("te", 320, 568, ""), ("hi", 320, 568, "localStorage.setItem('kuhu.big_text', '1')"), ("en", 320, 256, "")])
def test_the_words_to_say_stay_in_view_while_speaking(phone, lang, width, height, script):
    """A phone on its side, small phones, and a desktop page enlarged to 400% (WCAG 1.4.10)."""
    p = phone(lang, width=width, height=height, script=script)
    p.join()
    p.start()

    def covered(words):
        p.tab.locator(".live-line.on").wait_for(state="attached")
        p.tab.wait_for_timeout(300)
        return p.tab.evaluate("""(words) => {
          const seen = document.querySelector(words).getBoundingClientRect(), dock = document.querySelector(".dock").getBoundingClientRect();
          return seen.top >= 0 && seen.bottom <= dock.top + 1 ? null : `${words} ${Math.round(seen.top)}..${Math.round(seen.bottom)}, capsule from ${Math.round(dock.top)}`;
        }""", words)

    p.tap("speak")
    assert not covered(".say")
    p.finish_speaking(1.5)
    p.tab.locator(".result").wait_for()


def test_the_colours_of_windows_high_contrast(phone):
    """Colours that carry a meaning come back as the person's own, and charts keep a light ground."""
    p = phone(forced_colors="active", color_scheme="dark")
    long, key = p.server.store.create_account("person", "Asha", "en")
    add_history(p.server.store, long["id"], random.Random(7), 6.0, 0.9, 12, 0.5)
    p.api("POST", "/api/session", {"key": key})
    p.tab.goto(p.server.url)

    def colour(selector, what="backgroundColor", part=None):
        return p.tab.evaluate("([s, w, p]) => getComputedStyle(document.querySelector(s), p)[w]", [selector, what, part])

    p.tap("progress")
    p.tab.locator("svg.chart").first.wait_for()
    ground, chosen = colour("body"), colour(".tabs [aria-current]")
    assert ground == "rgb(0, 0, 0)" and chosen not in (ground, colour(".tabs button:not([aria-current])"))
    assert colour("svg.chart") == "rgb(247, 242, 231)"
    p.tap("home")
    p.tap("start_today")
    p.tap("fine")
    p.tap("skip")
    p.tap("speak")
    p.tab.locator(".live-line.on").wait_for()
    assert chosen == colour(".live-line.on", part="::before") == colour(".capsule.live .end") == colour(".way")
    assert colour(".dock", part="::before") == ground  # no words shine through behind the capsule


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
    assert p.tab.evaluate("document.activeElement.innerText.trim()") == p.words["next"]  # and again after the recording was checked
    p.pause()
    p.tab.keyboard.press("Enter")
    p.button("speak").wait_for()


# Touches aimed at the middle of every control, scattered by 2.5 mm in each direction.  That much scatter gives the hit rates
# that Nunes and others measured.  The page itself says what lies under each touch: [name, share that hits, share that hits another].
SCATTER = """() => {
  const own = (n) => { const k = n?.closest?.("button, a[href], label, summary, input"); return k?.closest("label") ?? k; };
  const aims = new Set([...document.querySelectorAll("button, a[href], label, summary, input")].map(own));
  return [...aims].filter((n) => n.checkVisibility() && !n.closest(".skip, p, li")).map((n) => {
    n.scrollIntoView({ block: "center", behavior: "instant" });
    const box = n.getBoundingClientRect();
    let all = 0, hit = 0, wrong = 0;
    for (let i = -3; i <= 3; i += 0.25) for (let j = -3; j <= 3; j += 0.25) {
      const share = Math.exp(-(i * i + j * j) / 2);
      const there = own(document.elementFromPoint(box.x + box.width / 2 + i * 15.7, box.y + box.height / 2 + j * 15.7));
      all += share;
      if (there === n) hit += share; else if (there) wrong += share;
    }
    return [n.innerText || n.className, hit / all, wrong / all];
  });
}"""


def test_big_targets_with_room_between_them(phone):
    """39 people with Parkinson's hit 14 mm targets 97.8% of the time and 7 mm targets 79.8%
    (Nunes 2015).  14 mm is about 88 CSS px on a phone; controls of the practice are at least 64 tall."""
    p = phone(width=360, height=640)
    missed = [("landing", *touch) for touch in p.tab.evaluate(SCATTER) if touch[1] < 0.95 or touch[2] > 0.02]
    p.join()
    small = []
    for name in walk(p):
        p.pause()
        missed += [(name, *touch) for touch in p.tab.evaluate(SCATTER) if touch[1] < 0.93 or touch[2] > 0.02]
        p.tab.evaluate("scrollTo(0, 0)")
        for text, w, h in p.tab.evaluate("[...document.querySelectorAll('button, a')].map((e) => [e.innerText || e.className, e.getBoundingClientRect()]).filter(([, b]) => b.width).map(([t, b]) => [t, Math.round(b.width), Math.round(b.height)])"):
            if h < 48 or w < 48:
                small.append((name, text, w, h))
        if name in ("home", "measure", "practice"):
            box = p.tab.locator(".dock .capsule").first.bounding_box()
            assert box["height"] >= 80 and box["width"] >= 150, (name, box)
    assert not small, small
    assert not missed, missed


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


def test_a_message_does_not_stand_in_the_way(phone):
    """On a wide screen a message stands beside the way out.  On a phone it covers it, so a touch puts
    it away, and the second half of a trembling touch does not press what was beneath."""

    def blocked(**size):
        p = phone(**size)
        p.join()
        p.start()
        p.tab.evaluate("mic.error = 'NotAllowedError'")
        p.tap("speak")
        assert p.notice == p.words["mic_denied"]
        p.tab.wait_for_timeout(400)
        return p, p.tab.locator("#notice").bounding_box(), p.tab.locator(".end-visit").bounding_box()

    _, message, out = blocked(width=1280, height=800, touch=False)
    assert message["x"] >= out["x"] + out["width"]
    p, message, out = blocked()
    x, y = out["x"] + out["width"] / 2, out["y"] + out["height"] / 2
    assert message["x"] < x < message["x"] + message["width"] and message["y"] < y < message["y"] + message["height"]
    p.tab.touchscreen.tap(x, y)
    p.tab.locator("#notice:not(.on)").wait_for(state="attached")
    p.tab.wait_for_timeout(250)
    p.tab.touchscreen.tap(x, y)
    p.tab.wait_for_timeout(500)
    assert p.button("speak").is_visible()  # still here
    p.tab.touchscreen.tap(x, y)
    p.button("speak").wait_for(state="detached")


def test_the_phones_own_back_goes_one_screen_back_and_not_out_of_the_app(phone):
    """A trembling hand swipes from the edge without meaning to."""
    p = phone()
    title = p.tab.locator("h1")

    def back(name, /, **values):
        p.tab.evaluate("history.back()")
        text = p.words[name]
        for key, value in values.items():
            text = text.replace(f"{{{key}}}", value)
        title.filter(has_text=text).wait_for()

    p.tap("practise")
    title.filter(has_text=p.words["about_you"]).wait_for()
    back("tagline")

    p.join()
    p.tap("settings")
    p.tap("easier")
    title.filter(has_text=p.words["easier"]).wait_for()
    back("settings")
    back("hello", name="Asha")
    p.tap("progress")
    p.tap("settings")
    p.tap("home")  # the app's own way home takes the steps back as well
    title.filter(has_text="Asha").wait_for()
    p.tab.wait_for_function("!history.state?.step")

    p.start()
    p.speak()
    p.tab.locator(".result").wait_for()
    p.tap("next")
    p.tap("speak")
    p.tab.locator(".live-line.on").wait_for()
    said = p.tab.locator(".say").inner_text()
    back("hello", name="Asha")  # in the middle of a recording
    p.button("resume").wait_for()
    assert p.tab.evaluate("mic.track.readyState") == "ended"  # nothing listens any more
    p.tab.wait_for_timeout(700)
    assert p.button("resume").count() == 1  # and the visit does not come back by itself
    p.tap("resume")
    p.button("speak").wait_for()
    assert p.tab.locator(".say").inner_text() == said
    p.tab.reload()  # the browser remembers its steps, the page starts anew
    p.button("resume").wait_for()
    p.tab.wait_for_function("!history.state?.step")


def test_back_without_a_line_stays_where_it_is(phone):
    p = phone()
    p.join()
    p.tap("settings")
    p.tap("easier")
    title = p.tab.get_by_role("heading", name=p.words["easier"], exact=True)
    title.wait_for()
    p.tab.context.set_offline(True)
    for _ in range(3):  # more often than there are screens to go back to
        p.pause()
        p.tab.go_back(wait_until="commit")
        assert p.notice == p.words["offline"]
        title.wait_for()
        p.tab.locator("#notice").click()
        p.tab.wait_for_timeout(300)
    p.tab.context.set_offline(False)
    p.tab.go_back()
    p.button("easier").wait_for()


def test_the_key_that_is_shown_once_is_not_lost_by_a_swipe(phone):
    p = phone()
    p.tap("practise")
    p.tab.locator("input[type=text]").fill("Asha")
    p.tab.locator(".tick input").first.check()
    p.tap("begin")
    key = p.tab.locator(".key").inner_text()
    p.tab.evaluate("history.back()")
    p.tab.wait_for_timeout(500)
    assert p.tab.locator(".key").inner_text() == key
    p.tap("written")
    p.button("start_today").wait_for()


EDGES = """async (png) => {
  const picture = await createImageBitmap(new Blob([Uint8Array.from(atob(png), (c) => c.charCodeAt(0))]));
  const canvas = document.createElement("canvas");
  [canvas.width, canvas.height] = [picture.width, picture.height];
  const ink = canvas.getContext("2d");
  ink.drawImage(picture, 0, 0);
  const { data } = ink.getImageData(0, 0, canvas.width, canvas.height), paper = [247, 242, 231];
  const painted = Array.from({ length: canvas.width }, (_, x) => { // the share of a column that is not paper
    let n = 0;
    for (let y = 0; y < canvas.height; y++) n += paper.some((c, i) => Math.abs(data[(y * canvas.width + x) * 4 + i] - c) > 1);
    return n / canvas.height;
  });
  return painted.flatMap((n, x) => (n > 0.2 && painted[x - 1] < n - 0.15 && (painted[x + 1] ?? 0) < 0.04 ? [x] : []));
}"""


@pytest.mark.parametrize("width,height,scale", [(1536, 730, 1.25), (1280, 620, 1.5)])
def test_photographs_melt_into_the_page_without_an_edge(phone, width, height, scale):
    """Chrome leaves the last column of pixels without its mask where the page is scaled to 125 or 150%, as on many laptops."""
    p = phone(width=width, height=height, touch=False, device_scale_factor=scale)
    looked = []
    for show in (lambda: None, p.join, lambda: p.tap("settings"), lambda: p.tab.goto(p.server.url + "/demo/")):
        show()
        p.tab.locator("h1").first.wait_for()
        p.tab.evaluate("""() => {
          const sheet = new CSSStyleSheet();
          sheet.replaceSync("* { transition: none !important; animation: none !important; } .sheet, .dock, .tabs, .top, .over-scene { visibility: hidden !important; }");
          document.adoptedStyleSheets = [sheet];
        }""")
        p.tab.evaluate("() => Promise.all([...document.querySelectorAll('.scene .still:not([loading=lazy])')].map((i) => i.decode()))")
        p.tab.wait_for_timeout(300)
        looked.append(p.tab.evaluate(EDGES, base64.b64encode(p.tab.screenshot()).decode()))
        p.tab.evaluate("document.adoptedStyleSheets = []")
    assert looked == [[], [], [], []]


PHRASES = """() => [...document.querySelectorAll(".say .group")].map((phrase) => {
  const texts = document.createTreeWalker(phrase, NodeFilter.SHOW_TEXT), range = document.createRange(), boxes = [];
  while (texts.nextNode()) {
    range.selectNodeContents(texts.currentNode);
    boxes.push(...[...range.getClientRects()].filter((r) => r.width > 1));
  }
  const top = Math.min(...boxes.map((r) => r.top)), bottom = Math.max(...boxes.map((r) => r.bottom)), end = Math.max(...boxes.map((r) => r.right));
  const leaf = phrase.querySelector(".breath")?.getBoundingClientRect();
  return { whole: bottom - top < 1.2 * boxes[0].height, leaf: leaf ? leaf.left >= end && leaf.top > top && leaf.bottom < bottom && leaf.right <= innerWidth : null };
})"""


@pytest.mark.parametrize("lang", LANGS)
def test_every_phrase_keeps_its_line_and_ends_with_its_leaf(phone, lang):
    """In "Breath and pace" a line that breaks inside a phrase would ask for a breath in the wrong place."""
    p = phone(lang, width=1366, height=650, touch=False)
    p.join()

    def straight_to_it(route):
        if route.request.method != "POST":
            return route.continue_()
        answer = route.fetch()
        visit = answer.json()
        visit["done"] = [s["id"] for s in visit["steps"] if s["kind"] != "pacing"]
        route.fulfill(response=answer, json=visit)

    p.tab.route("**/api/visits", straight_to_it)
    p.start()
    for width, height in ((1366, 650), (390, 664)):
        p.tab.set_viewport_size({"width": width, "height": height})
        p.pause()
        assert p.tab.evaluate(PHRASES) == [{"whole": True, "leaf": True}, {"whole": True, "leaf": True}, {"whole": True, "leaf": None}], width
    p.tap("speak")
    p.tab.locator(".live-line", has_text=p.words["listening"]).wait_for()
    p.tab.evaluate("() => { mic.level.value = 0; }")
    for heard in (0, 1, 2):  # a leaf turns green when the pause at it is heard, that is with the next phrase
        p.tab.evaluate("mic.hear(150, 0.9, 0.2)")
        p.tab.wait_for_timeout(1500)
        assert p.tab.locator(".breath.taken").count() == heard


@pytest.mark.parametrize("lang", LANGS)
def test_the_emergency_line_is_in_view_before_a_visit(phone, lang):
    """Also when leaves already hang above the koel, and on a phone that shows the browser's own bars."""
    p = phone(lang, width=390, height=664)
    long, key = p.server.store.create_account("person", "Asha", lang)
    add_history(p.server.store, long["id"], random.Random(7), 6.0, 0.9, 18, 0.5)
    p.api("POST", "/api/session", {"key": key})
    for width, height in ((390, 664), (412, 785)):
        p.tab.set_viewport_size({"width": width, "height": height})
        p.tab.reload()
        p.tab.locator(".leaf").first.wait_for()
        line, button = p.tab.get_by_text(p.words["urgent"]).bounding_box(), p.button("start_today").bounding_box()
        assert line["y"] + line["height"] < button["y"], (width, height)
