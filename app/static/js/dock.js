// The capsule at the bottom of every screen.  It is always the one main action: go on, speak,
// and while the person speaks, their live voice with "Done" at its end.
import { ease, t } from "./api.js";
import { h, icon } from "./dom.js";

const BAR = 6, GAP = 4;

export function dock() {
  const node = h("div", { class: "dock" });
  let timer;
  let wave = null;

  const main = ({ text, act, look }) => h("button", { type: "button", class: `capsule ${look === "danger" ? "danger" : ""}`, onclick: act },
    look === "speak" ? h("i", { class: "dot", "aria-hidden": "true" }) : null, h("span", {}, text), look === "next" ? icon("next") : null);
  const beside = ({ text, act, look }) => h("button", { type: "button", class: "side", onclick: act }, icon(look), h("span", {}, text));

  const clear = () => {
    clearInterval(timer);
    wave = null;
  };
  /** The keyboard should not fall back to the top of the page each time the capsule changes. */
  const put = (...nodes) => {
    const had = node.contains(document.activeElement);
    node.replaceChildren(...nodes);
    if (had) node.querySelector(".capsule:not(.busy)")?.focus({ preventScroll: true });
  };

  return {
    node,
    /** main: { text, act, look: "speak" | "next" | "danger" }, side: { text, act, look: icon } */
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
      put(h("div", { class: "row" }, h("button", { type: "button", class: "capsule", "aria-disabled": "true" }, fill, words)));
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
      put(h("div", { class: "row" }, h("button", { type: "button", class: "capsule live", onclick: stop }, canvas, h("span", { class: "end" }, t("stop")))));
      wave = drawer(canvas, range);
      return (db, voice, strength) => wave?.(db, voice, strength);
    },
  };
}

/**
 * range: { low, high, from, to } in dB: bars turn from blue to orange as the voice comes into
 * the window, and red above it.  Without a range the bars are drawn against the voice's own
 * strongest moment, so that a quiet and a strong voice look alike and nothing asks for more.
 */
function drawer(canvas, range) {
  const heights = [];
  let peak = -50;
  let floor = null;
  let ink = null;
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
    const [low, high] = range ? [range.low, range.high] : [floor + 4, Math.max(peak, floor + 16)];
    const height = voice ? Math.min(1, Math.max(0.1, (db - low) / (high - low))) : 0.05;
    const colour = !range ? "#ffffff" : strength > range.to ? "#ff6a57" : strength >= range.from ? "#ffab3d" : "#7fa4ff";
    heights.push([height, voice ? colour : "#6b7299"]);
    const fit = Math.floor(box.width / (BAR + GAP));
    if (heights.length > fit) heights.splice(0, heights.length - fit);
    ink ??= canvas.getContext("2d");
    ink.setTransform(scale, 0, 0, scale, 0, 0);
    ink.clearRect(0, 0, box.width, box.height);
    const shown = ease.calm ? [heights.at(-1)] : heights;
    shown.forEach(([part, fill], i) => {
      ink.fillStyle = fill;
      ink.beginPath();
      if (ease.calm) ink.roundRect?.(0, box.height / 2 - 14, Math.max(28, part * box.width), 28, 14);
      else {
        const tall = Math.max(BAR, part * box.height);
        const x = i * (BAR + GAP);
        if (ink.roundRect) ink.roundRect(x, (box.height - tall) / 2, BAR, tall, BAR / 2);
        else ink.rect(x, (box.height - tall) / 2, BAR, tall);
      }
      ink.fill();
    });
  };
}
