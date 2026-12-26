// The capsule at the bottom of every screen.  It is always the one main action: go on, speak,
// and while the person speaks, their live voice with "Done" at its end.
import { ease, t } from "./api.js";
import { h, icon } from "./dom.js";

/** ``line``: what is happening right now ("Listening"), kept just above the capsule where the eyes are. */
export function dock(line = null) {
  const body = h("div", {});
  const node = h("div", { class: "dock" }, line, body);
  let timer;
  let wave = null;
  let kept = false; // the keyboard was here when the capsule turned into something that cannot be pressed

  const main = ({ text, act, look, about }) => h("button", { type: "button", class: `capsule ${look === "danger" ? "danger" : ""}`, onclick: act, "aria-describedby": about },
    look === "speak" ? h("i", { class: "mic", "aria-hidden": "true" }, icon("mic")) : null, h("span", {}, text), look === "next" ? icon("next") : null);
  const beside = ({ text, act, look }) => h("button", { type: "button", class: "side", onclick: act }, icon(look), h("span", {}, text));

  const clear = () => {
    clearInterval(timer);
    wave = null;
  };
  /** The keyboard should not fall back to the top of the page each time the capsule changes. */
  const put = (...nodes) => {
    const at = document.activeElement;
    const had = body.contains(at) || (kept && (!at || at === document.body));
    body.replaceChildren(...nodes);
    const capsule = body.querySelector("button.capsule");
    if (had) capsule?.focus({ preventScroll: true });
    kept = had && !capsule;
  };

  return {
    node,
    /** main: { text, act, look: "speak" | "next" | "danger", about: id of the words to say }, side: { text, act, look: icon } */
    offer(first, side) {
      clear();
      put(h("div", { class: "row" }, side ? beside(side) : null, main(first)));
    },
    empty() {
      clear();
      put();
    },
    /** A rest that cannot be skipped: the capsule fills, then turns into the real button. */
    rest(seconds, first, side, then) {
      clear();
      let left = seconds;
      const words = h("span", {}, t("next_in", { n: left }));
      const fill = h("i", { class: "fill" });
      put(h("div", { class: "row" }, h("button", { type: "button", class: "capsule", "aria-disabled": "true", "aria-label": words.textContent }, fill, words) /* read once, not every second */));
      requestAnimationFrame(() => fill.style.setProperty("--part", String(1 / seconds)));
      timer = setInterval(() => {
        left -= 1;
        if (left <= 0) {
          this.offer(first, side);
          then?.();
          return;
        }
        words.textContent = t("next_in", { n: left });
        fill.style.setProperty("--part", String((seconds - left + 1) / seconds));
      }, 1000);
    },
    busy(text) {
      clear();
      put(h("div", { class: "row" }, h("div", { class: "capsule busy", role: "status" }, h("span", { class: "dots", "aria-hidden": "true" }, h("i"), h("i"), h("i")), h("span", {}, text))));
    },
    /** The live voice.  Returns a function that draws one level. */
    listen(stop, range = null) {
      clear();
      const canvas = h("canvas", { "aria-hidden": "true" });
      put(h("div", { class: "row" }, h("button", { type: "button", class: "capsule live", onclick: stop }, canvas, h("span", { class: "end" }, icon("stop"), t("stop")))));
      wave = ribbon(canvas, range);
      return (db, voice, strength) => wave?.(db, voice, strength);
    },
  };
}

const BAR = 4, STEP = 8; // pixels
const INK = "#4a5043", FAINT = "#cfc6af", GREEN = "#2f5a3c", WASH = "#d3e2ca", AMBER = "#b4551d";

/**
 * range: { low, high, from, to } in dB.  The voice rises towards a green band; the band is where
 * it should be.  Without a range the voice is drawn around a middle line against its own
 * strongest moment, so that a quiet and a strong voice look alike and nothing asks for more.
 */
function ribbon(canvas, range) {
  const trail = [];
  let peak = -50;
  let floor = null;
  let ink = null;
  const part = (db) => Math.min(1, Math.max(0, (db - range.low) / (range.high - range.low)));

  return (db, voice, strength) => {
    const box = canvas.getBoundingClientRect();
    if (!box.width) return;
    const scale = Math.min(2, window.devicePixelRatio || 1);
    if (canvas.width !== Math.round(box.width * scale)) {
      canvas.width = Math.round(box.width * scale);
      canvas.height = Math.round(box.height * scale);
    }
    floor = floor === null ? db : Math.min(floor + 0.02, db);
    if (voice) peak = Math.max(db, peak - 0.03);
    const height = !voice ? 0 : range ? part(db) : Math.min(1, Math.max(0.12, (db - floor - 4) / Math.max(12, peak - floor - 4))) * 0.8;
    trail.push([height, !voice ? FAINT : !range ? INK : strength > range.to ? AMBER : strength >= range.from ? GREEN : INK]);
    const fit = Math.floor(box.width / STEP);
    if (trail.length > fit) trail.splice(0, trail.length - fit);
    ink ??= canvas.getContext("2d");
    ink.setTransform(scale, 0, 0, scale, 0, 0);
    ink.clearRect(0, 0, box.width, box.height);
    if (ease.calm) return calm(box, trail.at(-1));
    if (range) {
      const top = (1 - part(range.to)) * box.height, low = (1 - part(range.from)) * box.height;
      round(0, top, box.width, low - top, 10, WASH);
    }
    trail.forEach(([tall, colour], i) => {
      const high = Math.max(BAR, tall * box.height), x = i * STEP + (STEP - BAR) / 2;
      round(x, range ? box.height - high : (box.height - high) / 2, BAR, high, BAR / 2, colour);
    });
  };

  function round(x, y, width, height, radius, colour) {
    ink.fillStyle = colour;
    ink.beginPath();
    if (ink.roundRect) ink.roundRect(x, y, width, height, radius);
    else ink.rect(x, y, width, height);
    ink.fill();
  }
  /** Calm mode: one bar that grows and shrinks in its place, with the green part marked. */
  function calm(box, [height, colour]) {
    if (range) round(part(range.from) * box.width, 0, (part(range.to) - part(range.from)) * box.width, box.height, 10, WASH);
    round(0, box.height / 2 - 14, Math.max(28, height * box.width), 28, 14, colour);
  }
}
