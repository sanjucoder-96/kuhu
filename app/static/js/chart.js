// One measure over time, a dot for each day of practice.  The band is what was usual for this
// person in their first week, and the short line is the level of the last days: the two things
// that every sentence about a change compares.  The numbers are also there as a table.
import { h, whenSized } from "./dom.js";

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

const FIRST = 8; // change.py: the rehearsal day and the seven that make "usual"
const LAST = 5; // change.py: the days that are compared with them

/** ``ticks``: a scale at the side, for therapists.  ``value``: write the last level beside its line. */
export function chart(m, { lang = "en", unit = "", digits = 1, label = "", relative = false, ticks = false, value = true, words = { table: "See the numbers", day: "Day" } } = {}) {
  const zero = relative ? m.baseline ?? m.series[0].value : 0;
  const points = m.series.map((p) => ({ at: new Date(p.at), value: p.value - zero }));
  const band = m.usual_low == null ? null : [m.usual_low - zero, m.usual_high - zero];
  const recent = m.recent == null ? null : m.recent - zero;
  const all = points.map((p) => p.value).concat(band ?? []);
  let low = Math.min(...all), high = Math.max(...all);
  const least = relative ? 6 : (Math.abs(high) || 1) * 0.3; // small wobbles must not fill the whole height
  const pad = Math.max((least - (high - low)) / 2, (high - low) * 0.12);
  low -= pad;
  high += pad;
  if (!relative && low < 0) low = 0;
  const number = (v, places = digits) => `${relative && v > 0.05 ? "+" : ""}${v.toFixed(places).replace(/^-(0\.?0*)$/, "$1").replace("-", "−")}${unit}`;
  const day = (d) => d.toLocaleDateString(`${lang}-IN`, { day: "numeric", month: "short" });
  const svg = h("svg", { class: "chart", role: "img", "aria-label": label });
  let drawn = 0;

  function draw() {
    const W = Math.round(svg.clientWidth || svg.getBoundingClientRect().width);
    if (!W || W === drawn) return;
    drawn = W;
    const rem = parseFloat(getComputedStyle(document.documentElement).fontSize); // letters grow with the page, never with the picture
    const level = recent ?? points.at(-1).value, left = ticks ? rem * 2.9 : 0, beside = rem * (0.7 + number(level).length * 0.6);
    const written = value && W - left - beside > rem * 5.6 ? number(level) : ""; // both dates have to fit under the picture
    const H = Math.round(rem * (W > 560 ? 11.5 : 9)), right = W - (written ? beside : 0), top = rem * 1.5, bottom = H - rem * 1.6;
    const start = points[0].at, span = points.at(-1).at - start || 1;
    const x = (p) => (points.length === 1 ? (left + right) / 2 : left + rem * 0.5 + ((p.at - start) / span) * (right - left - rem)); // real dates: gaps stay visible
    const y = (v) => top + (1 - (v - low) / (high - low)) * (bottom - top);
    const steps = [];
    if (ticks) {
      const raw = (high - low) / 3, ten = 10 ** Math.floor(Math.log10(raw)), step = [1, 2, 5, 10].find((k) => k * ten >= raw) * ten;
      for (let v = Math.ceil(low / step) * step; v <= high; v += step) steps.push([v, number(v, step < 1 ? 1 : 0)]);
    }
    const late = points.slice(-Math.min(LAST, Math.max(1, points.length - FIRST)));
    const cursor = h("line", { class: "cursor", y1: top, y2: bottom, visibility: "hidden" }), spot = h("circle", { class: "spot", r: 7, visibility: "hidden" });
    const tip = h("text", { class: "tip", x: left, y: rem * 0.85 });
    svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
    svg.setAttribute("height", H);
    svg.replaceChildren(
      ...(band ? [h("rect", { class: "usual", x: left, width: right - left, y: y(band[1]), height: Math.max(3, y(band[0]) - y(band[1])), rx: 6 })] : []),
      ...steps.flatMap(([v, text]) => [h("line", { class: "grid", x1: left, x2: right, y1: y(v), y2: y(v) }), h("text", { x: left - 8, y: y(v) + rem * 0.27, "text-anchor": "end" }, text)]),
      h("polyline", { class: "path", points: points.map((p) => `${x(p).toFixed(1)},${y(p.value).toFixed(1)}`).join(" ") }),
      ...points.map((p, i) => h("circle", { class: band && i < FIRST ? "first" : "", cx: x(p).toFixed(1), cy: y(p.value).toFixed(1), r: 4.5 })),
      ...(recent == null ? [] : [h("line", { class: "level", x1: x(late[0]) - 5, x2: x(late.at(-1)) + 5, y1: y(recent), y2: y(recent) })]),
      ...(written ? [h("text", { class: "value", x: right + rem * 0.5, y: y(level) + rem * 0.37 }, written)] : []),
      h("text", { x: points.length === 1 ? x(points[0]) : left, y: H - rem * 0.3, "text-anchor": points.length === 1 ? "middle" : "start" }, day(points[0].at)),
      ...(points.length > 1 ? [h("text", { x: right, y: H - rem * 0.3, "text-anchor": "end" }, day(points.at(-1).at))] : []),
      cursor, spot, tip);
    const point = (e) => {
      const at = e.clientX - svg.getBoundingClientRect().left, near = points.reduce((a, b) => (Math.abs(x(b) - at) < Math.abs(x(a) - at) ? b : a));
      for (const [node, places] of [[cursor, { x1: x(near), x2: x(near) }], [spot, { cx: x(near), cy: y(near.value) }]]) for (const [k, v] of Object.entries({ ...places, visibility: "visible" })) node.setAttribute(k, v);
      tip.textContent = `${day(near.at)}: ${number(near.value)}`;
    };
    svg.onpointermove = svg.onpointerdown = point;
    svg.onpointerleave = () => { cursor.setAttribute("visibility", "hidden"); spot.setAttribute("visibility", "hidden"); tip.textContent = ""; };
  }
  whenSized(svg, draw);

  return [svg, h("details", { class: "table" }, h("summary", {}, words.table), h("div", { class: "scroll" }, h("table", {}, h("thead", { class: "hide" }, h("tr", {}, h("th", { scope: "col" }, words.day), h("th", { scope: "col" }, label))),
    h("tbody", {}, [...points].reverse().map((p) => h("tr", {}, h("td", {}, day(p.at)), h("td", {}, number(p.value))))))))];
}
