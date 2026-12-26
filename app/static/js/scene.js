// The garden.  Every scene is a photograph, and in all but the quietest corners there is a koel.
//
// What moves, and what it means (nothing is decoration that could be mistaken for a result):
//   listen        the daily measure.  The koel turns its head because it listens.  Nothing answers
//                 to loudness, because a target would change the very voice we want to measure;
//   loudness      morning mist.  It opens as far as the voice is above the person's own usual;
//                 above the ceiling a haze comes back, so too strong never gives the best view;
//   pitch         the koel in flight goes up and down with the voice and leaves its path behind;
//   articulation  every new sound that is heard makes a ring on the pond.  It says "heard", not "right";
//   pacing        every pause that is heard sends a breeze through the leaves;
//   conversation  the light is on the partner while she speaks.
import { t } from "./api.js";
import { garden, still } from "./garden.js";
import { h, photo, picture } from "./dom.js";

const clamp = (v, low, high) => Math.min(high, Math.max(low, v));
const between = (steps, x) => { // straight lines through [x, y] points
  if (x <= steps[0][0]) return steps[0][1];
  for (let i = 1; i < steps.length; i++) {
    const [[a, from], [b, to]] = [steps[i - 1], steps[i]];
    if (x <= b) return from + ((x - a) / (b - a || 1)) * (to - from);
  }
  return steps.at(-1)[1];
};

// photograph, and the part of it that must stay in view (as in CSS object-position)
const PLACES = {
  listen: ["listen", [0.5, 0.42]], loudness: ["grove", [0.45, 0.5]], pitch: ["valley", [0.3, 0]], articulation: ["pond", [0.5, 0.55]], pacing: ["bough", [0.3, 0.25]], conversation: ["partner", [0.5, 0.42]],
  call: ["call", [0.5, 0.2]], mango: ["mango", [0.45, 0.3]], dawn: ["dawn", [0.5, 0.25]], arch: ["arch", [0.4, 0.28]], shade: ["shade", [0.5, 0.6]], rest: ["rest", [0.45, 0.45]], blossom: ["blossom", [0.5, 0.6]],
  leaves: ["leaves", [0.5, 0.7]], parijat: ["parijat", [0.6, 0.5]], shore: ["shore", [0.4, 0.35]], garden: ["garden", [0.7, 0.6]],
};
const BIRDS = { listen: ["listen-b", "listen-c"], loudness: ["perch-rest", "perch-call"], pitch: ["fly"], articulation: ["perch-rest"] }; // cut out, and laid over the photograph
const CLOSED = 0.3; // how much of the grove shows before anyone has spoken
const POOLS = [[0.34, 0.86], [0.66, 0.8], [0.2, 0.62], [0.84, 0.66], [0.5, 0.93], [0.72, 0.42], [0.24, 0.4], [0.46, 0.7]]; // open water

const large = (name) => (name === "call" ? 1074 : 1300);
const bird = (name, look = "") => picture(name, { class: look, src: `/img/${name}.webp` });
const fetched = new Map(); // held on to, because a browser forgets a picture that nobody holds

let shapes;
/** The three shapes of the still mist, which the style sheet uses as masks (and masks are fetched as "cors"). */
const mist = () => (shapes ??= Promise.all([1, 2, 3].map((n) => {
  const shape = h("img", { crossorigin: "anonymous", src: `/img/grove-mist-${n}.webp` });
  return shape.decode().then(() => shape);
})).catch(() => (shapes = undefined)));

/** Fetches the pictures of scenes to come, so that none of them begins as an empty garden. */
export function fetchAhead(kinds) {
  if (navigator.connection?.saveData) return;
  if (kinds.includes("loudness")) mist();
  for (const kind of kinds) {
    const [name] = PLACES[kind];
    if (fetched.has(name)) continue;
    fetched.set(name, [photo(name, { eager: true, large: large(name), fetchpriority: "low" }), ...(BIRDS[kind] || []).map((b) => bird(b))]);
  }
}

let latest = "rest";
/** The photograph that was shown last. */
export const sceneNow = () => latest;

/**
 * kind: a name from PLACES.  target: { usual, gain, ceiling } in dB, only for strong voice.
 * hidden: the person judges by ear first, so the mist stays closed.
 */
export function scene({ kind = "listen", target = null, hidden = false, eager = true } = {}) {
  const [name, focus] = PLACES[(latest = kind)];
  const base = photo(name, { class: "still", eager, large: large(name) });
  base.style.objectPosition = focus.map((v) => `${v * 100}%`).join(" ");
  const turns = kind === "listen" ? BIRDS.listen.map((b) => h("img", { class: `turn ${b.at(-1)}`, src: `/img/${b}.webp`, alt: "" })) : [];
  const node = h("div", { class: `scene ${kind} ${target ? "aim" : ""}`, "aria-hidden": "true" }, turns.length ? h("div", { class: "square" }, base, turns) : base);
  const layers = kind === "loudness" ? [0, 1, 2, 3].map((n) => { const i = h("i", { class: `veil v${n}` }); node.append(i); return i; }) : [];
  const koel = kind === "loudness" ? h("div", { class: "perch" }, bird("perch-rest"), bird("perch-call", "calling")) : kind === "articulation" ? h("div", { class: "perch" }, bird("perch-rest")) : null;
  const flight = kind === "pitch" ? path() : null;
  node.append(...[koel, flight?.canvas, flight?.koel].filter(Boolean));

  const effect = { loudness: "mist", articulation: "water", pacing: "breeze" }[kind];
  let live = null;
  let wasVoice = false;
  let lastRing = 0;
  let ring = 0;
  let turned = 0;
  let notes = [];
  // the photograph is on the page a moment before its size is known
  if (effect) requestAnimationFrame(() => { live = garden(node, { name, effect, focus, values: effect === "mist" ? view : {} }); });

  const view = { reach: CLOSED, haze: 0, light: 0 };
  /** Moves the mist: in the shader, or by crossing over between still pictures of it (closed, half open, nearly open). */
  function look(values) {
    Object.assign(view, values);
    live?.set(view);
    const stops = [0.3, 0.52, 0.76, 0.96];
    layers[0]?.style.setProperty("opacity", Math.max(view.haze, between([[0, 0.9], [0.3, 0]], view.reach)).toFixed(3));
    for (const n of [1, 2, 3]) layers[n]?.style.setProperty("opacity", between([[stops[n - 2] ?? -1, n === 1 ? 1 : 0], [stops[n - 1], 1], [stops[n], 0]], view.reach).toFixed(3));
  }
  const shut = () => look(hidden ? { reach: 0, haze: 0.55, light: 0 } : { reach: CLOSED, haze: 0, light: 0 });
  node.classList.toggle("misty", hidden);
  if (kind === "loudness") {
    shut();
    node.classList.add("veiled"); // all mist until the shapes of the mist are here: the open view must not flash up first
    mist().then(() => node.classList.remove("veiled"));
  }

  function place(above) {
    const { gain, ceiling } = target;
    const inside = above >= gain - 1 && above <= ceiling;
    look({
      reach: between([[-14, 0.16], [-3, 0.34], [0, 0.44], [gain - 1, 0.8], [gain, 0.92], [ceiling, 1.14]], above),
      haze: between([[ceiling, 0], [ceiling + 1, 0.4], [ceiling + 5, 0.75]], above), light: inside ? 1 : 0,
    });
    node.classList.toggle("reached", inside);
    node.classList.toggle("over", above > ceiling);
  }

  return {
    node,
    /** One block of live sound; ``strength`` is from follower().  Returns "over" while the voice is stronger than it should be. */
    voice(db, isVoice, strength) {
      const now = performance.now();
      const begins = isVoice && !wasVoice;
      wasVoice = isVoice;
      if (kind === "listen") {
        if (!still() && now - turned > 2600 && Math.random() < 0.04) { turned = now; node.dataset.turn = { b: "c", c: "" }[node.dataset.turn] ?? "b"; }
        return null;
      }
      if (kind === "articulation" && begins && now - lastRing > 240) {
        lastRing = now;
        const [x, y] = POOLS[ring++ % POOLS.length];
        live?.drop(x, y);
        node.classList.toggle("heard");
      }
      if (kind !== "loudness") return null;
      koel.classList.toggle("calls", isVoice);
      if (hidden || node.classList.contains("shown")) return null;
      if (!target) return void look({ reach: isVoice ? 0.7 : 0.45 }); // there is no "usual" yet: the mist only shows that a voice is there
      if (strength === null) return null;
      place(strength - target.usual);
      return strength - target.usual > target.ceiling ? "over" : null;
    },
    /** A pause was heard inside the phrase. */
    breath() { if (kind === "pacing") live?.set({ gust: 1 }); },
    /** One pitch reading in semitones, or null in a pause. */
    note(semitones, seconds) {
      if (!flight) return;
      notes.push([seconds, semitones]);
      flight.draw(notes);
    },
    /** The measured result, after the recording.  Opens the mist as far as was measured. */
    reveal(above) {
      hidden = false;
      node.classList.remove("misty");
      if (above === null || above === undefined || !target) return;
      node.classList.add("shown");
      place(above);
    },
    /** The recording could not be measured fairly.  What the quick estimate showed is taken back half-way: neither good nor bad. */
    unsure() {
      hidden = false;
      node.classList.remove("misty", "reached", "over");
      node.classList.add("unsure");
      if (kind === "loudness" && target) look({ reach: 0.5, haze: 0.08, light: 0 });
    },
    partner(speaking) { node.classList.toggle("speaking", speaking); },
    clear() {
      notes = [];
      wasVoice = false;
      node.classList.remove("reached", "over", "shown", "unsure");
      flight?.clear();
      if (kind === "loudness") shut();
    },
    quiet() {
      koel?.classList.remove("calls");
      node.dataset.turn = "";
      if (kind === "loudness" && !target) look({ reach: 0.7 });
    },
  };
}

/** The koel in flight and the line it leaves: pitch over time, with gaps where the voice paused. */
function path() {
  const canvas = h("canvas", { class: "path" });
  const koel = bird("fly", "fly");
  const middleOf = (three) => three.sort((a, b) => a - b)[1];

  function draw(notes) {
    const heard = notes.filter((n) => n[1] !== null);
    if (heard.length < 2) return;
    const box = canvas.getBoundingClientRect();
    if (!box.width) return;
    const sharp = Math.min(2, devicePixelRatio || 1);
    if (canvas.width !== Math.round(box.width * sharp)) { canvas.width = Math.round(box.width * sharp); canvas.height = Math.round(box.height * sharp); }
    const ink = canvas.getContext("2d");
    const levels = heard.map((n) => n[1]).sort((a, b) => a - b), middle = levels[levels.length >> 1];
    const began = heard[0][0], span = Math.max(6, notes.at(-1)[0] - began);
    const left = box.width * 0.2, right = box.width * 0.8;
    const at = ([time, level]) => [left + ((time - began) / span) * (right - left), clamp(box.height * 0.36 - (level - middle) * box.height * 0.028, box.height * 0.14, box.height * 0.62)];
    // one odd reading must not look like a leap, and a pause must not look like a held note
    const runs = [];
    let run = null;
    for (const [i, note] of heard.entries()) {
      if (!run || note[0] - heard[i - 1][0] > 0.22) runs.push((run = []));
      run.push(note);
    }
    ink.setTransform(1, 0, 0, 1, 0, 0);
    ink.clearRect(0, 0, canvas.width, canvas.height);
    const wide = koel.offsetWidth || 160;
    ink.setTransform(sharp, 0, 0, sharp, sharp * wide * -0.3, sharp * wide * 0.2); // the line begins behind the tail, not at the wing
    const drawn = runs.map((r) => r.map((n, i) => at([n[0], i && i < r.length - 1 ? middleOf([r[i - 1][1], n[1], r[i + 1][1]]) : n[1]])));
    const end = drawn.at(-1), tip = end.at(-1)[0], long = Math.max(60, tip - left);
    const wash = ink.createLinearGradient(tip - long, 0, tip, 0);
    for (const [part, seen] of [[0, 0], [0.45, 0.4], [0.82, 0.62], [1, 0]]) wash.addColorStop(part, `rgb(44 70 50 / ${seen})`);
    ink.fillStyle = wash;
    const thick = Math.max(2.6, box.height * 0.005);
    for (const points of drawn) { // one fine stroke that fades like a trail in the mist
      const there = [], back = [];
      points.forEach(([px, py], i) => {
        const [ax, ay] = points[Math.max(0, i - 1)], [bx, by] = points[Math.min(points.length - 1, i + 1)], turn = Math.atan2(by - ay, bx - ax || 1);
        const half = (thick * (0.3 + 0.7 * (1 - (tip - px) / long)) * Math.min(1, (i + 1) / 4)) / 2;
        there.push([px - Math.sin(turn) * half, py + Math.cos(turn) * half]);
        back.unshift([px + Math.sin(turn) * half, py - Math.cos(turn) * half]);
      });
      ink.beginPath();
      [...there, ...back].forEach((p, i) => ink[i ? "lineTo" : "moveTo"](...p));
      ink.fill();
    }
    const [x, y] = end.at(-1), [px, py] = end.at(-Math.min(6, end.length));
    const tilt = clamp(Math.atan2(y - py, Math.max(14, x - px)) * 0.6, -0.45, 0.35);
    koel.style.transform = `translate(${x.toFixed(1)}px, ${y.toFixed(1)}px) translate(-34%, -62%) rotate(${tilt.toFixed(3)}rad)`;
  }
  return {
    canvas, koel, draw,
    clear() { canvas.getContext("2d").clearRect(0, 0, canvas.width, canvas.height); koel.style.transform = ""; },
  };
}

/** A string of mango leaves, as hung over a door on a good day: one leaf for each day of practice. */
export function garland(days) {
  const most = 21, count = Math.min(days, most);
  const node = h("div", { class: "garland", "aria-hidden": "true" });
  for (let i = 0; i < count; i++) {
    const newest = i === count - 1;
    const leaf = h("img", { class: `leaf${newest ? " newest" : ""}`, alt: "", src: `/img/leaf-${newest ? "copper-1" : ["green-2", "green-3", "green-2", "green-1", "green-3", "green-2", "copper-2"][i % 7]}.webp` });
    const along = count === 1 ? 0.5 : i / (count - 1);
    leaf.style.setProperty("--along", along.toFixed(4));
    leaf.style.setProperty("--sag", (4 * along * (1 - along)).toFixed(4));
    leaf.style.setProperty("--turn", `${(((i * 37) % 11) - 5) * 1.3}deg`);
    leaf.style.setProperty("--size", (0.88 + ((i * 53) % 17) / 70).toFixed(3));
    node.append(leaf);
  }
  return node;
}

/** The same in words, for eyes that cannot count leaves. */
export const leafCount = (days) => h("p", { class: "leaf-count" }, h("b", {}, String(days)), " ", t(days === 1 ? "leaf_one" : "leaf_days"));

/** One screen: a scene, the words beside or below it, and the capsule. */
export const stage = ({ kind, view = scene({ kind }), over = null, look = "", bar = null }, ...words) =>
  h("div", { class: `stage ${look}` }, h("div", { class: "scene-box" }, view.node, over), h("div", { class: "sheet" }, words), bar?.node);
