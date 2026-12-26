// One measure over time.  The band is what was usual for this person on their first days;
// the numbers are also there as a table, for anyone who cannot use the picture.
import { h } from "./dom.js";

/** How each measure is written.  Loudness is always relative to the person's own usual. */
export const UNITS = {
  loudness_db: { unit: " dB", relative: true }, pitch_sd_st: { unit: " st" }, hold_s: { unit: " s" },
  pause_share: { unit: "%", digits: 0, scale: 100 }, syllable_rate: { unit: "/s" }, ddk_rate: { unit: "/s" },
};

export function scaled(name, m) {
  const k = UNITS[name].scale;
  if (!k) return m;
  const times = (v) => (v == null ? v : v * k);
  return { ...m, series: m.series.map((p) => ({ ...p, value: p.value * k })), ...Object.fromEntries(["baseline", "usual_low", "usual_high", "recent", "difference"].map((n) => [n, times(m[n])])) };
}

const FIRST = 6; // the rehearsal day and the five that make "usual"

export function chart(m, { lang = "en", unit = "", digits = 1, label = "", relative = false, words = { table: "See the numbers", day: "Day" } } = {}) {
  const W = 360, H = 170, left = 58, right = 12, top = 12, bottom = 28;
  const zero = relative ? m.baseline ?? m.series[0].value : 0;
  const points = m.series.map((p) => ({ at: new Date(p.at), value: p.value - zero }));
  const band = m.usual_low == null ? null : [m.usual_low - zero, m.usual_high - zero];
  const base = m.baseline == null ? null : m.baseline - zero;
  const all = points.map((p) => p.value).concat(band ?? []);
  let low = Math.min(...all), high = Math.max(...all);
  const least = relative ? 6 : (Math.abs(high) || 1) * 0.3; // small wobbles must not fill the whole height
  const pad = Math.max((least - (high - low)) / 2, (high - low) * 0.1);
  low -= pad;
  high += pad;
  if (!relative && low < 0) low = 0;
  const start = points[0].at, span = points.at(-1).at - start || 1;
  const x = (p) => (points.length === 1 ? (left + W - right) / 2 : left + 10 + ((p.at - start) / span) * (W - left - right - 20)); // real dates: gaps stay visible
  const y = (v) => top + (1 - (v - low) / (high - low)) * (H - top - bottom);
  const number = (v) => `${relative && v > 0.05 ? "+" : ""}${v.toFixed(digits).replace(/^-(0\.?0*)$/, "$1")}${unit}`;
  const day = (d) => d.toLocaleDateString(`${lang}-IN`, { day: "numeric", month: "short" });

  const tip = h("p", { class: "tip small", "aria-hidden": "true" });
  const cursor = h("line", { class: "cursor", y1: top, y2: H - bottom, visibility: "hidden" });
  const dots = points.map((p, i) => h("g", { class: i < FIRST ? "first" : "" }, h("circle", { cx: x(p).toFixed(1), cy: y(p.value).toFixed(1), r: 5 })));
  const point = (e) => {
    const box = svg.getBoundingClientRect();
    const at = ((e.clientX - box.left) / box.width) * W;
    const near = points.reduce((a, b) => (Math.abs(x(b) - at) < Math.abs(x(a) - at) ? b : a));
    cursor.setAttribute("x1", x(near));
    cursor.setAttribute("x2", x(near));
    cursor.setAttribute("visibility", "visible");
    tip.textContent = `${day(near.at)}: ${number(near.value)}`;
  };
  const svg = h("svg", { class: "chart", viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": label, onpointermove: point, onpointerdown: point, onpointerleave: () => { cursor.setAttribute("visibility", "hidden"); tip.textContent = ""; } },
    band ? h("rect", { class: "usual", x: left, width: W - left - right, y: y(band[1]), height: Math.max(2, y(band[0]) - y(band[1])), rx: 4 }) : null,
    base != null ? h("line", { class: "mean", x1: left, x2: W - right, y1: y(base), y2: y(base) }) : null,
    [high - (high - low) * 0.06, base ?? (low + high) / 2, low + (high - low) * 0.06].filter((v, i, vs) => i === 1 || Math.abs(y(v) - y(vs[1])) > 26)
      .map((v) => h("text", { x: left - 8, y: y(v) + 4.5, "text-anchor": "end" }, number(v))),
    h("polyline", { class: "path", points: points.map((p) => `${x(p).toFixed(1)},${y(p.value).toFixed(1)}`).join(" ") }), cursor, dots,
    h("text", { x: points.length === 1 ? x(points[0]) : left, y: H - 6, "text-anchor": points.length === 1 ? "middle" : "start" }, day(points[0].at)),
    points.length > 1 ? h("text", { x: W - right, y: H - 6, "text-anchor": "end" }, day(points.at(-1).at)) : null);
  return [svg, tip, h("details", {}, h("summary", {}, words.table), h("div", { class: "scroll" }, h("table", {}, h("thead", { class: "hide" }, h("tr", {}, h("th", { scope: "col" }, words.day), h("th", { scope: "col" }, label))),
    h("tbody", {}, [...points].reverse().map((p) => h("tr", {}, h("td", {}, day(p.at)), h("td", {}, number(p.value))))))))];
}
