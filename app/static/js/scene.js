// The lane just before sunrise.  The koel sits on this side; across the lane is a window.
//
// What the picture means (nothing in it is decoration that could be mistaken for a result):
//   - the sky goes from night to morning as the visit goes on, so it is the progress bar;
//   - in strong-voice practice the call travels as far as the voice is above the person's
//     own usual.  The lit window is the target, the space behind it is "too strong";
//   - in the daily measure the window is dark and nothing travels, because a target there
//     would change the very voice we want to measure;
//   - mist hides the lane when the person judges by ear first.
import { h } from "./dom.js";
import { koel } from "./koel.js";

// night, first light, sunrise, morning: the top, the middle and the horizon
const SKY = [
  [0, [23, 26, 69], [43, 58, 134], [104, 92, 160]],
  [0.35, [34, 58, 138], [90, 120, 200], [232, 156, 134]],
  [0.7, [63, 116, 196], [168, 190, 222], [255, 176, 103]],
  [1, [104, 164, 222], [206, 224, 234], [255, 208, 138]],
];

export function skyAt(dawn) {
  const at = Math.min(1, Math.max(0, dawn));
  const after = Math.max(1, SKY.findIndex(([t]) => t >= at));
  const [a, b] = [SKY[after - 1], SKY[after]];
  const part = (at - a[0]) / (b[0] - a[0]);
  return [1, 2, 3].map((n) => `rgb(${a[n].map((v, i) => Math.round(v + (b[n][i] - v) * part)).join(" ")})`);
}

const roofs = () => h("svg", { class: "roofs", viewBox: "0 0 800 220", preserveAspectRatio: "xMidYMax slice", "aria-hidden": "true" },
  h("path", { class: "far", d: "M0 220V120H60V96H118V124H150V84H168C168 60 186 46 196 26C206 46 224 60 224 84H242V124H300V104H322V78H360V104H392V130H452V92H520V118H566V70H574V118H610V100H690V126H740V88H800V220Z" }),
  h("path", { class: "palm", d: "M652 220C656 170 654 130 646 92M646 92C630 78 612 78 600 90M646 92C634 66 618 58 604 60M646 92C650 64 664 54 680 56M646 92C664 78 682 80 692 92M646 92C640 108 628 116 618 128M646 92C660 104 668 114 672 128" }),
  h("path", { class: "mid", d: "M0 220V160H86V138H100V122H146V138H160V166H250V146H334V172H420V150H438V134H476V150H540V176H640V152H730V170H800V220Z" }));

const house = () => h("svg", { class: "house", viewBox: "0 0 200 320", preserveAspectRatio: "xMaxYMax meet", "aria-hidden": "true" },
  h("path", { class: "wall", d: "M22 40H200V320H22Z" }), h("path", { class: "wall-edge", d: "M14 30H200V46H14Z" }),
  h("rect", { class: "wall-foot", x: 22, y: 262, width: 178, height: 58 }),
  h("g", { class: "window" },
    h("rect", { class: "glass", x: 58, y: 104, width: 92, height: 116, rx: 3 }),
    h("g", { class: "neighbour" }, h("path", { d: "M74 220C74 190 88 180 104 180C122 180 134 190 134 220Z" }), h("circle", { cx: 104, cy: 162, r: 17 }), h("circle", { cx: 122, cy: 156, r: 8 })),
    h("path", { class: "bars", d: "M81 104V220M104 104V220M127 104V220M58 142H150M58 181H150" }),
    h("path", { class: "shutter", d: "M58 100L34 92V232L58 224ZM150 100L174 92V232L150 224Z" }),
    h("path", { class: "slats", d: "M39 112L53 116M39 132L53 135M39 152L53 154M39 172L53 173M39 192L53 192M39 212L53 211M169 112L155 116M169 132L155 135M169 152L155 154M169 172L155 173M169 192L155 192M169 212L155 211" }),
    h("path", { class: "sill", d: "M50 220H158V230H50Z" })),
  h("path", { class: "shade", d: "M40 84H168L180 98H28Z" }),
  h("g", { class: "cat asleep" }, h("path", { class: "fur", d: "M92 84C88 66 108 58 126 62C146 62 154 72 152 84Z" }), h("path", { class: "fur", d: "M150 82C164 82 168 74 164 66" }),
    h("g", { class: "cat-head" }, h("path", { class: "fur", d: "M80 84C76 70 78 60 80 54L88 61H100L108 54C110 62 111 72 107 84Z" }), h("path", { class: "cat-shut", d: "M85 72h6M97 72h6" }), h("g", { class: "cat-open" }, h("circle", { cx: 88, cy: 71, r: 3 }), h("circle", { cx: 100, cy: 71, r: 3 })))));

// where leaves can grow: x, y, angle, along the branch and its twigs
const LEAVES = [
  [232, 66, 75], [276, 78, 60], [30, 62, 80], [246, 52, -60], [292, 58, -40], [18, 40, -120], [60, 72, 100], [300, 84, 40], [262, 40, -80], [40, 34, -150],
  [204, 92, 95], [22, 78, 120], [230, 38, -90], [170, 98, 85], [240, 96, 90], [134, 82, 80], [50, 88, 100], [206, 26, -100], [112, 92, 95], [70, 40, -120],
  [92, 34, -100], [186, 40, -70], [152, 62, 95], [84, 20, -130], [168, 30, -110], [196, 78, 110], [142, 18, -70], [108, 24, -80], [186, 10, -85], [126, 8, -90],
];
const LEAF = "M0 0C8 -9 26 -11 44 0C26 11 8 9 0 0Z";

/** The mango branch.  ``days``: one leaf for each day of practice; undefined: a plain full branch. */
export function branch(days) {
  const count = days === undefined ? 14 : Math.min(days, LEAVES.length);
  return h("svg", { class: "branch", viewBox: "0 0 340 130", preserveAspectRatio: "xMinYMid meet", "aria-hidden": "true" },
    h("path", { class: "wood", d: "M-4 44C60 46 120 54 180 60C230 64 280 70 322 68C290 78 236 78 178 74C116 70 60 66 -4 70Z" }),
    h("path", { class: "twig", d: "M70 50C84 40 96 32 112 22M150 58C166 46 184 38 206 28M232 66C246 56 258 48 272 42M96 64C104 76 112 82 122 90M200 72C210 84 220 90 234 96" }),
    h("g", {}, LEAVES.slice(0, count).map(([x, y, turn], i) => h("path", { class: `leaf ${i === count - 1 && days ? "newest" : ""}`, d: LEAF, transform: `translate(${x} ${y}) rotate(${turn / 2 + (turn > 0 ? 20 : -20)}) scale(${0.86 + (i % 3) * 0.12})` }))));
}

const clamp = (v, low, high) => Math.min(high, Math.max(low, v));

/**
 * The practice scene.
 * mode: "lane" (a call that travels), "listen" (the daily measure), "tune" (the melody), "talk".
 * target: { usual, gain, ceiling } in dB, only for strong-voice practice.
 */
export function scene({ mode = "lane", target = null, hidden = false, dawn = 0.2, days, pose } = {}) {
  const bird = koel(pose || (mode === "listen" ? "listen" : "rest"));
  const rings = h("svg", { class: "rings", "aria-hidden": "true" });
  const front = h("path", { class: "front" });
  const tune = h("polyline", { class: "melody" });
  const home = house();
  const mist = h("div", { class: "mist" });
  const node = h("div", { class: `scene ${mode} ${target ? "aim" : ""}`, "aria-hidden": "true" }, h("div", { class: "sun" }), roofs(), home, h("div", { class: "perch" }, branch(days), bird.node), rings, mist);
  let lastRing = 0;
  let notes = [];
  const travelling = new Set();

  const light = (value) => skyAt(value).forEach((colour, i) => node.style.setProperty(["--sky-top", "--sky-mid", "--sky-low"][i], colour)) || node.style.setProperty("--dawn", String(value));
  light(dawn);
  node.classList.toggle("misty", hidden);

  /** Where the call starts, where the window is, in pixels of this scene. */
  function places() {
    const all = node.getBoundingClientRect();
    const beak = bird.node.querySelector(".k-beak").getBoundingClientRect();
    const glass = home.querySelector(".glass").getBoundingClientRect();
    const from = { x: beak.right - all.left - 4, y: beak.top + beak.height * 0.6 - all.top };
    const to = { x: glass.left + glass.width / 2 - all.left, y: glass.top + glass.height / 2 - all.top };
    return { from, to, far: Math.hypot(to.x - from.x, to.y - from.y), half: glass.width / 2, turn: Math.atan2(to.y - from.y, to.x - from.x), width: all.width, height: all.height };
  }

  /** dB above usual -> how far the call gets, in pixels from the beak. */
  function reach(above, { far, half }) {
    const { gain, ceiling } = target;
    const steps = [[-14, 0.06 * far], [0, 0.5 * far], [gain - 1, far - half * 0.95], [ceiling, far + half * 0.95], [ceiling + 5, far * 1.4]];
    if (above <= steps[0][0]) return steps[0][1];
    for (let i = 1; i < steps.length; i++) {
      const [[a, from], [b, to]] = [steps[i - 1], steps[i]];
      if (above <= b) return from + ((above - a) / (b - a || 1)) * (to - from);
    }
    return steps.at(-1)[1];
  }

  const arc = ({ from, turn }, radius, spread = 0.42) => {
    const at = (a) => `${(from.x + radius * Math.cos(turn + a)).toFixed(1)} ${(from.y + radius * Math.sin(turn + a)).toFixed(1)}`;
    return `M${at(-spread)}A${radius.toFixed(1)} ${radius.toFixed(1)} 0 0 1 ${at(spread)}`;
  };

  function send(place, goal) {
    const ring = h("path", { class: "ring" });
    rings.append(ring);
    const began = performance.now();
    const time = 260 + goal * 1.9;
    const step = (now) => {
      const part = (now - began) / time;
      if (part >= 1 || !ring.isConnected) return void (ring.remove(), travelling.delete(ring));
      ring.setAttribute("d", arc(place, 10 + part * (goal - 10)));
      ring.setAttribute("opacity", (0.9 * (1 - part) ** 0.7).toFixed(2));
      requestAnimationFrame(step);
    };
    travelling.add(ring);
    requestAnimationFrame(step);
  }

  let placed = null;
  function place(above) {
    placed = above;
    const where = places();
    const { gain, ceiling } = target;
    front.setAttribute("d", arc(where, Math.max(12, reach(above, where)), 0.36));
    if (!front.isConnected) rings.append(front);
    const inside = above >= gain - 1 && above <= ceiling;
    node.classList.toggle("reached", inside);
    node.classList.toggle("over", above > ceiling);
    return where;
  }

  // the picture changes size when the page around it does, or when the phone is turned
  if (target && window.ResizeObserver) new ResizeObserver(() => placed !== null && node.isConnected && place(placed)).observe(node);

  return {
    node, light, bird,
    /** One block of live sound; ``strength`` is from follower().  Returns "over" while the voice is stronger than it should be. */
    voice(db, isVoice, strength) {
      if (mode === "listen") return null; // see the top of this file
      bird.sing(isVoice ? clamp((db + 55) / 35, 0.15, 1) : 0);
      if (isVoice) bird.pose("call");
      if (mode === "tune" || node.classList.contains("misty") || strength === null) return null;
      const now = performance.now();
      const travel = isVoice && now - lastRing > (target ? 300 : 420) && !document.documentElement.classList.contains("calm");
      if (travel) lastRing = now;
      if (!target) {
        const where = travel && places();
        if (travel) send(where, where.far * 0.7);
        return null;
      }
      const above = strength - target.usual;
      const where = place(above);
      if (travel) send(where, reach(above, where));
      return above > target.ceiling ? "over" : null;
    },
    /** One pitch reading in semitones, or null in a pause. */
    note(semitones, seconds) {
      if (mode !== "tune") return;
      if (semitones !== null) notes.push([seconds, semitones]);
      if (notes.length < 2) return;
      const mid = (...three) => three.sort((a, b) => a - b)[1]; // one odd reading must not look like a leap
      const smooth = notes.map(([at, s], i) => [at, i && i < notes.length - 1 ? mid(notes[i - 1][1], s, notes[i + 1][1]) : s]);
      const sorted = notes.map((n) => n[1]).sort((a, b) => a - b);
      const middle = sorted[sorted.length >> 1];
      const { from, width, height } = places();
      const span = Math.max(6, seconds - notes[0][0]);
      const points = smooth.map(([t, s]) => `${(from.x + ((t - notes[0][0]) / span) * (width - from.x - 24)).toFixed(1)},${clamp(height * 0.42 - (s - middle) * height * 0.035, 14, height - 20).toFixed(1)}`);
      tune.setAttribute("points", points.join(" "));
      if (!tune.isConnected) rings.append(tune);
    },
    /** The measured result, after the recording.  Lifts the mist. */
    reveal(above) {
      node.classList.remove("misty");
      if (above === null || above === undefined || !target) return;
      place(above);
      home.querySelector(".cat").classList.toggle("asleep", above <= target.ceiling);
    },
    /** Two calls across the lane, for the first page. */
    greet() {
      bird.pose("call");
      const calm = document.documentElement.classList.contains("calm") || matchMedia("(prefers-reduced-motion: reduce)").matches;
      [0, 420].forEach((later, i) => setTimeout(() => {
        if (!node.isConnected) return;
        bird.sing(i ? 1 : 0.6);
        const where = places();
        if (!calm) send(where, where.far);
      }, later));
      setTimeout(() => { bird.sing(0); bird.pose("rest"); node.classList.add("reached"); }, 1250);
      setTimeout(() => node.classList.remove("reached"), 4300);
    },
    /** Someone speaks at the window (conversation), or stops. */
    partner(speaking) { node.classList.toggle("speaking", speaking); },
    clear() {
      placed = null;
      notes = [];
      bird.sing(0);
      bird.pose(mode === "listen" ? "listen" : "rest");
      node.classList.remove("reached", "over");
      home.querySelector(".cat").classList.add("asleep");
      rings.replaceChildren();
    },
    quiet() { bird.sing(0); bird.pose(mode === "listen" ? "listen" : "rest"); },
  };
}
