// For developers only: how one recording was judged.  The server sends the numbers when it runs
// with KUHU_DIAGNOSTICS=1; without them there is nothing here.  English only, and never shown to
// the people who practise.
import { state } from "./api.js";
import { h, whenSized } from "./dom.js";

const KINDS = { // what was found in the recording, and the colour it has in the picture
  own_quiet: ["one", "The person's own quiet voice"], unclear_voice: ["two", "Like a voice, not settled whose"], other_voice: ["three", "Sounds like another speaker"],
  sudden_noise: ["four", "Sudden noise"], own_playback: ["five", "The app's own voice"],
};
const MEASURES = { loudness_db: "Loudness", pitch_sd_st: "Melody", pitch_hz: "Pitch", pause_share: "Share of pauses", pauses: "Number of pauses", longest_pause_s: "Longest pause", hold_s: "Length of the held sound", syllable_rate: "Syllables a second", ddk_rate: "Pa-ta-ka speed", ddk_irregularity: "Pa-ta-ka evenness", balance_db: "Bright against dark sound" };
const number = (v, digits = 1, unit = "") => (typeof v === "number" ? `${v.toFixed(digits)}${unit}` : "not known");
const span = (i) => `${number(i.from_s, 2)} to ${number(i.to_s, 2)} s`;
const table = (caption, head, rows, look = "") => h("div", { class: "scroll", tabindex: "0", role: "region", "aria-label": caption }, h("table", { class: look }, h("caption", { class: "hide" }, caption),
  h("thead", {}, h("tr", {}, head.map((c) => h("th", { scope: "col" }, c)))), h("tbody", {}, rows.map((row) => h("tr", {}, row.map((c) => h("td", {}, c)))))));
const swatch = (kind) => h("i", { class: `swatch ${KINDS[kind]?.[0] ?? "five"}`, "aria-hidden": "true" });

/** Level over time, with everything that was looked at more closely marked on it. */
function timeline({ envelope, intervals = [], voice, room, seconds }) {
  const levels = envelope?.db?.filter((v) => typeof v === "number") ?? [];
  if (!levels.length) return null;
  const svg = h("svg", { class: "lab-line", role: "img", "aria-label": `Level over ${number(seconds)} seconds with ${intervals.length} marked parts` }), tip = h("p", { class: "tip", "aria-hidden": "true" });
  let drawn = 0;
  const draw = () => {
    const W = Math.round(svg.clientWidth);
    if (!W || W === drawn) return;
    drawn = W;
    const rem = parseFloat(getComputedStyle(document.documentElement).fontSize), H = Math.round(rem * 10), left = rem * 2.6, top = rem * 0.6, floor = H - rem * 1.5;
    const low = Math.min(...levels, room?.level_db ?? 0) - 3, high = Math.max(...levels, voice?.top_db ?? -200) + 3, end = Math.max(seconds ?? 0, envelope.db.length * envelope.step_s);
    const x = (s) => left + (s / end) * (W - left - 4), y = (v) => top + ((high - v) / (high - low)) * (floor - top);
    const points = envelope.db.map((v, i) => (typeof v === "number" ? `${x(i * envelope.step_s).toFixed(1)},${y(v).toFixed(1)}` : null)).filter(Boolean);
    const level = (v, look, words) => (typeof v === "number" ? [h("line", { class: look, x1: left, x2: W - 4, y1: y(v), y2: y(v) }), h("text", { x: W - 6, y: y(v) - rem * 0.28, "text-anchor": "end" }, words)] : []);
    const step = end > 20 ? 5 : end > 8 ? 2 : 1, marks = [];
    for (let s = 0; s <= end; s += step) marks.push(h("text", { x: x(s), y: H - 4, "text-anchor": s ? "middle" : "start" }, `${s} s`));
    const cursor = h("line", { class: "cursor", y1: top, y2: floor, visibility: "hidden" });
    svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
    svg.setAttribute("height", H);
    svg.replaceChildren(
      ...intervals.map((i) => h("g", { class: `part ${KINDS[i.kind]?.[0] ?? "five"}` }, h("rect", { class: "wash", x: x(i.from_s), y: top, width: Math.max(2, x(i.to_s) - x(i.from_s)), height: floor - top }), h("rect", { x: x(i.from_s), y: top, width: Math.max(2, x(i.to_s) - x(i.from_s)), height: 5 }))),
      h("polygon", { class: "level", points: `${left},${floor} ${points.join(" ")} ${x((envelope.db.length - 1) * envelope.step_s).toFixed(1)},${floor}` }),
      ...level(voice?.top_db, "top", "voice"), ...level(room?.level_db, "room", "room"), ...marks,
      ...[high - 3, low + 3].map((v) => h("text", { x: left - 6, y: y(v) + rem * 0.27, "text-anchor": "end" }, `${v.toFixed(0)}`)), cursor);
    svg.onpointermove = svg.onpointerdown = (e) => {
      const s = Math.max(0, Math.min(end, ((e.clientX - svg.getBoundingClientRect().left - left) / (W - left - 4)) * end)), here = intervals.filter((i) => s >= i.from_s && s <= i.to_s);
      for (const [k, v] of Object.entries({ x1: x(s), x2: x(s), visibility: "visible" })) cursor.setAttribute(k, v);
      tip.textContent = `${s.toFixed(2)} s: ${number(envelope.db[Math.min(envelope.db.length - 1, Math.round(s / envelope.step_s))], 1, " dB")}${here.map((i) => `. ${KINDS[i.kind]?.[1] ?? i.kind}`).join("")}`;
    };
    svg.onpointerleave = () => { cursor.setAttribute("visibility", "hidden"); tip.textContent = ""; };
  };
  whenSized(svg, draw);
  return [svg, tip];
}

/** The panel for one answer of the server, or null when there is nothing to show. */
export function diagnostics(answer) {
  const d = answer?.diagnostics;
  if (!state.diagnostics || !d) return null;
  const intervals = d.intervals ?? [], withheld = Object.entries(d.withheld ?? {}), kinds = [...new Set(intervals.map((i) => i.kind))];
  const facts = [
    ["Voice above room (SNR)", number(d.snr_db, 1, " dB")], ["Voice", `${number(d.voice?.top_db, 1, " dB")}, ${number(d.voice?.voiced_s, 1, " s")} voiced`], ["Pitch", number(d.voice?.pitch_hz, 0, " Hz")],
    ["Room", `${number(d.room?.level_db, 1, " dB")}, moved by ${number(d.room?.shift_db, 1, " dB")}`], ["Room measured from", d.room?.calibration ?? "not known"], ["Sound processing", d.processing ?? "not known"], ["At the top of the scale", number((d.overload ?? null) === null ? null : d.overload * 100, 2, "%")],
  ];
  return h("details", { class: "lab", lang: "en", open: true }, h("summary", {}, "Developer: how this recording was judged"),
    timeline(d),
    kinds.length ? h("ul", { class: "legend" }, kinds.map((k) => h("li", {}, swatch(k), KINDS[k]?.[1] ?? k))) : null,
    h("h3", {}, "Numbers held back"),
    withheld.length ? table("Numbers held back", ["Number", "Reason", "Detail"], withheld.map(([name, w]) => [MEASURES[name] ?? name, h("code", {}, w?.code ?? String(w)), w?.detail ?? ""]), "short") : h("p", {}, "None."),
    h("h3", {}, "Parts looked at more closely"),
    intervals.length ? table("Parts looked at more closely", ["When", "Taken for", "Below voice", "Pitch", "Why"], intervals.map((i) => [span(i), h("span", { class: "named" }, swatch(i.kind), KINDS[i.kind]?.[1] ?? i.kind), number(i.below_voice_db, 1, " dB"), typeof i.pitch_hz === "number" ? `${number(i.pitch_hz, 0, " Hz")} (${i.pitch_off_st > 0 ? "+" : ""}${number(i.pitch_off_st, 1, " st")})` : "none", i.why ?? ""])) : h("p", {}, "None."),
    d.noticed?.length ? h("p", { class: "noted" }, "Noticed: ", d.noticed.map((code, i) => [i ? ", " : null, h("code", {}, code)])) : null,
    h("dl", {}, facts.map(([name, value]) => h("div", {}, h("dt", {}, name), h("dd", {}, value)))));
}
