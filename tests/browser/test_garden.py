"""The photographs that answer the voice.

The other browser tests run without a graphics card, so they see the still pictures.  Here Chrome draws
the living ones in software: slowly, but with the real programs.
"""

import pytest

from .conftest import CHROME

SOFTWARE = """(() => {
  const real = HTMLCanvasElement.prototype.getContext;
  HTMLCanvasElement.prototype.getContext = function (kind, wish) {
    return real.call(this, kind, kind.startsWith("webgl") ? { ...wish, failIfMajorPerformanceCaveat: false, preserveDrawingBuffer: true } : wish);
  };
})()"""

DRAW = """async ([name, effect, before, after]) => {
  const { garden } = await import("/js/garden.js");
  const wait = (ms) => new Promise((done) => setTimeout(done, ms));
  const box = document.createElement("div");
  Object.assign(box.style, { position: "fixed", left: 0, top: 0, width: "360px", height: "270px" });
  document.body.append(box);
  const live = garden(box, { name, effect, values: before });
  if (!live) return "no drawing";
  for (let i = 0; i < 80 && !box.classList.contains("alive"); i++) await wait(100);
  const canvas = box.querySelector("canvas");
  if (!canvas) return "no canvas";
  const look = () => { // brightness on a grid of 36 by 27
    const small = document.createElement("canvas");
    [small.width, small.height] = [36, 27];
    const ink = small.getContext("2d");
    ink.drawImage(canvas, 0, 0, 36, 27);
    const p = ink.getImageData(0, 0, 36, 27).data, out = [];
    for (let i = 0; i < p.length; i += 4) out.push((p[i] + p[i + 1] + p[i + 2]) / 3);
    return out;
  };
  await wait(300);
  const first = look();
  if (after.drop) live.drop(0.5, 0.6);
  else live.set(after);
  await wait(1500);
  const second = look();
  box.remove();
  const mean = (list) => list.reduce((a, b) => a + b, 0) / list.length;
  return { spread: Math.max(...first) - Math.min(...first), bright: [mean(first), mean(second)], moved: mean(first.map((v, i) => Math.abs(v - second[i]))) };
}"""


@pytest.fixture(scope="module")
def tab(browser, server):
    chrome = browser.browser_type.launch(executable_path=CHROME, args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"])
    page = chrome.new_page(viewport={"width": 400, "height": 700})
    page.problems = []
    page.on("console", lambda m: page.problems.append(m.text) if m.type == "error" and "Failed to load resource" not in m.text else None)
    page.on("pageerror", lambda e: page.problems.append(str(e)))
    page.add_init_script(SOFTWARE)
    page.goto(server.url)
    page.locator("h1").first.wait_for()
    yield page
    chrome.close()
    assert not page.problems


def test_mist_opens_with_the_voice_and_closes_again(tab):
    opened = tab.evaluate(DRAW, ["grove", "mist", {"reach": 0.3}, {"reach": 1.1}])
    assert opened["bright"][0] - opened["bright"][1] > 15, opened  # trees are darker than mist
    closed = tab.evaluate(DRAW, ["grove", "mist", {"reach": 1.1}, {"reach": 0.3}])
    assert closed["bright"][1] - closed["bright"][0] > 15, closed


def test_a_haze_comes_back_when_the_voice_is_too_strong(tab):
    seen = tab.evaluate(DRAW, ["grove", "mist", {"reach": 1.1}, {"reach": 1.1, "haze": 0.75}])
    assert seen["bright"][1] - seen["bright"][0] > 15, seen


@pytest.mark.parametrize("name,effect,after", [("pond", "water", {"drop": True}), ("bough", "breeze", {"gust": 1})])
def test_water_and_leaves_move_but_stay_the_same_picture(tab, name, effect, after):
    seen = tab.evaluate(DRAW, [name, effect, {}, after])
    assert seen["spread"] > 60, seen  # a photograph, not an empty square
    assert 0.05 < seen["moved"] < 12 and abs(seen["bright"][0] - seen["bright"][1]) < 3, seen


def test_a_phone_that_cannot_keep_up_gets_the_still_photograph(tab):
    """First a coarser picture, then none: buttons that answer late would be worse than a garden that stands still."""
    seen = tab.evaluate("""async () => {
      const { garden } = await import("/js/garden.js");
      const wait = (ms) => new Promise((done) => setTimeout(done, ms));
      window.requestAnimationFrame = (f) => setTimeout(() => f(performance.now()), 150);
      const box = document.createElement("div");
      Object.assign(box.style, { position: "fixed", left: 0, top: 0, width: "360px", height: "270px" });
      document.body.append(box);
      garden(box, { name: "grove", effect: "mist", values: { reach: 0.5 } });
      const widths = [];
      for (let i = 0; i < 100 && !(widths.length && !box.querySelector("canvas")); i++) { await wait(100); const c = box.querySelector("canvas"); if (c) widths.push(c.width); }
      return { widths, alive: box.classList.contains("alive"), again: garden(box, { name: "grove", effect: "mist" }) };
    }""")
    tab.reload()  # with its own clock again
    tab.locator("h1").first.wait_for()
    assert seen["widths"][0] == 360 and min(seen["widths"]) == 223, seen
    assert not seen["alive"] and seen["again"] is None, seen


def test_less_movement_keeps_the_still_photograph(tab):
    assert tab.evaluate("async () => { const { ease } = await import('/js/api.js'); const { garden } = await import('/js/garden.js'); ease.calm = true; const live = garden(document.body, { name: 'grove', effect: 'mist' }); ease.calm = false; return live; }") is None


def test_nothing_jumps_onto_the_page_when_the_line_is_slow(phone):
    """A photograph comes out of the mist once it has arrived, and the open view of the grove never shows before its mist does."""
    p = phone(path="/check/")  # a page that has not shown the grove yet
    held = {"mist": [], "photograph": []}
    p.tab.route("**/img/grove-*.webp", lambda route: held["mist" if "mist" in route.request.url else "photograph"].append(route))
    p.tab.evaluate("async () => { const { scene } = await import('/js/scene.js'); document.body.append(scene({ kind: 'loudness' }).node); }")
    p.tab.wait_for_timeout(300)

    def shown(name):
        return float(p.tab.evaluate("(name) => getComputedStyle(document.querySelector(`.scene.loudness ${name}`)).opacity", name))

    def arrive(what, sign):
        for route in held[what]:
            route.continue_()
        p.tab.locator(sign).wait_for()
        p.tab.wait_for_timeout(1000)

    assert held["mist"] and held["photograph"]
    assert (shown(".still"), shown(".v0")) == (0, 1)
    arrive("photograph", ".scene.loudness .still.here")
    assert (shown(".still"), shown(".v0")) == (1, 1)  # all of it is still under mist
    arrive("mist", ".scene.loudness:not(.veiled)")
    assert (shown(".v0"), shown(".v1")) == (0, 1)  # mist with the shapes of the trees in it
