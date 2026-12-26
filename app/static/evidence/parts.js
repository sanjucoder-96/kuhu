// The pieces that the evidence page and the demonstration are drawn with.
import { h } from "../js/dom.js";

export const percent = (v, digits = 0) => (v == null ? "none" : `${(v * 100).toFixed(digits)}%`);
export const fixed = (v, digits = 1) => (v == null ? "none" : v.toFixed(digits));

export const table = (head, rows, caption) => h("div", { class: "scroll", tabindex: "0", role: "region", "aria-label": caption }, h("table", {}, h("caption", { class: "hide" }, caption),
  h("thead", {}, h("tr", {}, head.map((c) => h("th", { scope: "col" }, c)))),
  h("tbody", {}, rows.map((row) => h("tr", {}, row.map((c, i) => h(i ? "td" : "th", i ? {} : { scope: "row" }, c)))))));
export const more = (title, ...body) => h("details", {}, h("summary", {}, title), body);

/** One row of shares that add up to 100%. */
export function shares(label, parts) {
  let at = 0;
  const bar = h("svg", { class: "bar", height: 30, role: "img", "aria-label": `${label}: ${parts.map(([name, v]) => `${name} ${percent(v, 1)}`).join(", ")}` });
  for (const [name, share, look] of parts) {
    if (share > 0) bar.append(h("rect", { class: look, x: `${at * 100}%`, width: `${Math.max(share * 100 - 0.4, 0.4)}%`, height: 30, rx: 4 }, h("title", {}, `${name}: ${percent(share, 1)}`)));
    at += share;
  }
  return h("div", { class: "share" }, h("span", { class: "small" }, label), bar, h("b", { class: "small wrong-text" }, percent(parts.at(-1)[1], 1)));
}
export const sharesKey = () => h("ul", { class: "legend small" }, [["main", "right"], ["quiet", "refused, with a reason"], ["wrong", "wrong without a warning"]].map(([look, name]) =>
  h("li", {}, h("svg", { width: 16, height: 16, "aria-hidden": "true" }, h("rect", { class: look, width: 16, height: 16, rx: 4 })), name)));

/** Bars from zero with their values written beside them. */
export const bars = (rows, most, unit, { mark = null, digits = 1 } = {}) => h("div", { class: "lengths" }, rows.map(([label, value, look = "main"]) => {
  const bar = h("svg", { class: "bar", height: 26, "aria-hidden": "true" }, h("rect", { class: look, x: 0, width: `${(value / most) * 100}%`, height: 26, rx: 4 }));
  if (mark != null) bar.append(h("line", { class: "goal", x1: `${(mark / most) * 100}%`, x2: `${(mark / most) * 100}%`, y1: -4, y2: 30 }));
  return h("div", { class: "bar-row" }, h("span", { class: "small" }, label), bar, h("b", { class: "small" }, `${fixed(value, digits)}${unit}`));
}));

/**
 * Counts out of a number of people, each with the range that the true share may well lie in.
 * ``rows``: [name, { called, share, interval_95 }, whether it is ours].
 */
export function ranges(rows, people, label) {
  return h("div", { class: "ranges" }, rows.map(([name, r, ours]) => {
    const [low, high] = r.interval_95.map((v) => `${v * 100}%`), at = `${r.share * 100}%`;
    return h("div", { class: `range-row${ours ? " ours" : ""}` }, h("span", { class: "small" }, name),
      h("svg", { class: "bar", height: 24, role: "img", "aria-label": `${name}, ${label}: ${r.called} of ${people}, 95% interval ${percent(r.interval_95[0])} to ${percent(r.interval_95[1])}` },
        [0, 0.25, 0.5, 0.75, 1].map((v) => h("line", { class: "grid", x1: `${v * 100}%`, x2: `${v * 100}%`, y1: 0, y2: 24 })),
        h("line", { class: "reachline", x1: low, x2: high, y1: 12, y2: 12 }), h("circle", { class: "spot", cx: at, cy: 12, r: 6 }, h("title", {}, `${name}: ${r.called} of ${people}`))),
      h("b", { class: "small" }, `${r.called} of ${people}`));
  }), h("div", { class: "range-row foot small soft", "aria-hidden": "true" }, h("span", {}), h("span", { class: "scale" }, ["0%", "50%", "100%"].map((t) => h("span", {}, t))), h("span", {})));
}

export const LOOKS = ["main", "second", "third", "fourth"];

/** Lines with a legend, a pointer that reads values, and marks for what each line used. */
export function lines(series, { x = (v) => v, y = (v) => v, xs, ys, label, xName, yName, xTick = String, yTick = String }) {
  const W = innerWidth < 700 ? 380 : 620, H = 330, left = 56, right = 16, top = 14, bottom = 52;
  const px = (v) => left + ((x(v) - x(xs[0])) / (x(xs.at(-1)) - x(xs[0]))) * (W - left - right);
  const py = (v) => top + (1 - (y(v) - y(ys[0])) / (y(ys.at(-1)) - y(ys[0]))) * (H - top - bottom);
  const tip = h("p", { class: "tip small", "aria-hidden": "true" });
  const svg = h("svg", { class: "chart", viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": label },
    ys.map((v) => [h("line", { class: "grid", x1: left, x2: W - right, y1: py(v), y2: py(v) }), h("text", { x: left - 8, y: py(v) + 4.5, "text-anchor": "end" }, yTick(v))]),
    xs.map((v) => h("text", { x: px(v), y: H - bottom + 20, "text-anchor": "middle" }, xTick(v))), h("text", { x: (left + W - right) / 2, y: H - 8, "text-anchor": "middle" }, xName),
    series.map((s, i) => h("g", { class: `series ${LOOKS[i]}` }, h("polyline", { points: s.points.map(([a, b]) => `${px(a).toFixed(1)},${py(b).toFixed(1)}`).join(" ") }),
      s.points.map(([a, b]) => h("g", { class: "dot", onpointerenter: () => { tip.textContent = `${s.name}: ${xTick(a)}, ${yTick(b)}`; } }, h("circle", { class: "reach", cx: px(a), cy: py(b), r: 15 }), h("circle", { cx: px(a), cy: py(b), r: a === s.used ? 8 : 4.5 }))))));
  return [h("p", { class: "small soft" }, yName), h("ul", { class: "legend small" }, series.map((s, i) => h("li", {}, h("svg", { width: 26, height: 12, class: `series ${LOOKS[i]}`, "aria-hidden": "true" }, h("line", { x1: 1, x2: 25, y1: 6, y2: 6 })), s.name))), svg, tip];
}
