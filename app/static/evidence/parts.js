// The pieces that the evidence page is drawn with.  Charts are drawn in real pixels, so that
// letters keep their size on every screen, and every picture has its numbers in words beside it.
import { h, whenSized } from "../js/dom.js";

export const percent = (v, digits = 0) => (v == null ? "none" : `${(v * 100).toFixed(digits)}%`);
export const fixed = (v, digits = 1) => (v == null ? "none" : v.toFixed(digits));

export const table = (head, rows, caption) => h("div", { class: "scroll", tabindex: "0", role: "region", "aria-label": caption }, h("table", {}, h("caption", { class: "hide" }, caption),
  h("thead", {}, h("tr", {}, head.map((c) => h("th", { scope: "col" }, c)))),
  h("tbody", {}, rows.map((row) => h("tr", {}, row.map((c, i) => h(i ? "td" : "th", i ? {} : { scope: "row" }, c)))))));
export const more = (title, ...body) => h("details", {}, h("summary", {}, title), body);

/** One row of shares that add up to 100%. */
export function shares(label, parts) {
  let at = 0;
  const bar = h("svg", { class: "bar", height: 24, role: "img", "aria-label": `${label}: ${parts.map(([name, v]) => `${name} ${percent(v, 1)}`).join(", ")}` });
  for (const [name, share, look] of parts) {
    if (share > 0) bar.append(h("rect", { class: look, x: `${at * 100}%`, width: `${Math.max(share * 100 - 0.4, 0.5)}%`, height: 24, rx: 4 }, h("title", {}, `${name}: ${percent(share, 1)}`)));
    at += share;
  }
  return h("div", { class: "share" }, h("span", {}, label), bar, h("b", { class: "bad" }, percent(parts.at(-1)[1], 1)));
}
export const sharesKey = () => h("ul", { class: "legend" }, [["main", "right"], ["quiet", "refused, with a reason"], ["wrong", "wrong without a warning: the number at the end"]].map(([look, name]) =>
  h("li", {}, h("svg", { width: 16, height: 16, "aria-hidden": "true" }, h("rect", { class: look, width: 16, height: 16, rx: 4 })), name)));

/** Bars from zero with their values written beside them. */
export const bars = (rows, most, unit, { mark = null, digits = 1 } = {}) => h("div", { class: "lengths" }, rows.map(([label, value, look = "main"]) => {
  const bar = h("svg", { class: "bar", height: 22, "aria-hidden": "true" }, h("rect", { class: look, x: 0, width: `${(value / most) * 100}%`, height: 22, rx: 4 }));
  if (mark != null) bar.append(h("line", { class: "goal", x1: `${(mark / most) * 100}%`, x2: `${(mark / most) * 100}%`, y1: -5, y2: 27 }));
  return h("div", { class: `bar-row${look === "main" ? " ours" : ""}` }, h("span", {}, label), bar, h("b", {}, `${fixed(value, digits)}${unit}`));
}));

/**
 * Counts out of a number of people, each with the range that the true share may well lie in.
 * ``rows``: [name, { called, share, interval_95, of }, whether it is ours].  ``of`` where a row has its own number of people.
 */
export function ranges(rows, people, label) {
  return h("div", { class: "ranges" }, rows.map(([name, r, ours]) => {
    const [low, high] = r.interval_95.map((v) => `${v * 100}%`), at = `${r.share * 100}%`, count = `${r.called} of ${r.of ?? people}`;
    return h("div", { class: `range-row${ours ? " ours" : ""}` }, h("span", {}, name),
      h("svg", { class: "bar", height: 26, role: "img", "aria-label": `${name}, ${label}: ${count}, 95% interval ${percent(r.interval_95[0])} to ${percent(r.interval_95[1])}` },
        [0, 0.25, 0.5, 0.75, 1].map((v) => h("line", { class: "grid", x1: `${v * 100}%`, x2: `${v * 100}%`, y1: 0, y2: 26 })),
        h("line", { class: "interval", x1: low, x2: high, y1: 13, y2: 13 }), h("circle", { class: "middle", cx: at, cy: 13, r: ours ? 8 : 6 }, h("title", {}, `${name}: ${count}`))),
      h("b", {}, count));
  }), h("div", { class: "range-row foot", "aria-hidden": "true" }, h("span", {}), h("span", { class: "ends" }, ["0%", "50%", "100%"].map((t) => h("span", {}, t))), h("span", {})));
}

/** Those marks of a scale whose words do not touch each other: the last one always, then what still fits. */
function room(marks, at, wide) {
  const kept = [marks.at(-1)];
  for (const v of marks.slice(0, -1).reverse()) if (at(kept[0]) - at(v) >= (wide(kept[0]) + wide(v)) / 2) kept.unshift(v);
  return kept;
}

/**
 * Lines with a legend and a pointer that reads values.
 * ``look`` is one of the four chart colours, or "reference" for something that was not measured.
 */
export function lines(series, { x = (v) => v, y = (v) => v, xs, ys, label, xName, yName, xTick = String, yTick = String }) {
  const tip = h("p", { class: "tip", "aria-hidden": "true" });
  const svg = h("svg", { class: "plot", role: "img", "aria-label": label });
  let drawn = 0;
  function draw() {
    const W = Math.round(svg.clientWidth);
    if (!W || W === drawn) return;
    drawn = W;
    const rem = parseFloat(getComputedStyle(document.documentElement).fontSize), H = Math.round(rem * (W > 560 ? 17 : 15)), left = rem * 2.9, right = rem * 1.2, top = rem * 0.6, bottom = rem * 1.8;
    const px = (v) => left + ((x(v) - x(xs[0])) / (x(xs.at(-1)) - x(xs[0]))) * (W - left - right);
    const py = (v) => top + (1 - (y(v) - y(ys[0])) / (y(ys.at(-1)) - y(ys[0]))) * (H - top - bottom);
    const cursor = h("line", { class: "cursor", y1: top, y2: H - bottom, visibility: "hidden" });
    svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
    svg.setAttribute("height", H);
    svg.replaceChildren(...ys.flatMap((v) => [h("line", { class: "grid", x1: left, x2: W - right, y1: py(v), y2: py(v) }), h("text", { x: left - rem * 0.45, y: py(v) + rem * 0.27, "text-anchor": "end" }, yTick(v))]),
      ...room(xs, (v) => px(v), (v) => xTick(v).length * rem * 0.46 + rem * 0.5).map((v) => h("text", { x: px(v), y: H - bottom + rem * 1.25, "text-anchor": "middle" }, xTick(v))), cursor,
      ...[...series].reverse().map((s) => h("g", { class: `series ${s.look}` }, h("polyline", { points: s.points.map(([a, b]) => `${px(a).toFixed(1)},${py(b).toFixed(1)}`).join(" ") }), s.points.map(([a, b]) => h("circle", { cx: px(a), cy: py(b), r: 5 })))));
    // one look at a place on the scale tells all lines at once
    svg.onpointermove = svg.onpointerdown = (e) => {
      const at = e.clientX - svg.getBoundingClientRect().left, places = [...new Set(series.flatMap((s) => s.points.map(([a]) => a)))], near = places.reduce((a, b) => (Math.abs(px(b) - at) < Math.abs(px(a) - at) ? b : a));
      for (const [k, v] of Object.entries({ x1: px(near), x2: px(near), visibility: "visible" })) cursor.setAttribute(k, v);
      tip.textContent = `${xTick(near)}: ${series.map((s) => [s, s.points.find(([a]) => a === near)]).filter(([, p]) => p).map(([s, p]) => `${s.name} ${yTick(p[1])}`).join(". ")}`;
    };
    svg.onpointerleave = () => { cursor.setAttribute("visibility", "hidden"); tip.textContent = ""; };
  }
  whenSized(svg, draw);
  return [h("p", { class: "small soft" }, yName), h("ul", { class: "legend" }, series.map((s) => h("li", {}, h("svg", { width: 26, height: 12, class: `series ${s.look}`, "aria-hidden": "true" }, h("line", { x1: 1, x2: 25, y1: 6, y2: 6 })), s.name))), h("div", {}, svg, h("p", { class: "axis small soft" }, xName)), tip];
}
