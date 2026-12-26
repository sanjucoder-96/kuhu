// What a person sees about their own voice.  The sentence comes first and the picture after it.
// "No clear change yet" is a normal answer here, and "there may be an ordinary reason" is another.
import { call, state, t } from "./api.js";
import { chart, scaled, UNITS } from "./chart.js";
import { h, icon } from "./dom.js";
import { stage } from "./scene.js";

export async function progressPage() {
  const data = await call("GET", "/api/progress");
  const { measures } = data;
  const seen = Object.keys(UNITS).filter((name) => measures[name].series.length);
  const page = (...nodes) => stage({ kind: "dawn", look: "forms long" }, h("h1", {}, t("progress")), nodes);
  if (!seen.length) return page(h("p", {}, t("no_progress")));

  // While the usual level is still being learnt there is one thing to say, not six times the same.
  const known = seen.filter((name) => !measures[name].needed);
  const learning = seen.filter((name) => measures[name].needed);
  const moved = known.filter((name) => measures[name].status !== "steady");
  const same = known.filter((name) => measures[name].status === "steady");
  const PLAIN = ["hold_s", "pause_share"]; // seconds and percent say something to everyone; the other units are in the table
  const picture = (name) => chart(scaled(name, measures[name]), { ...UNITS[name], value: PLAIN.includes(name), lang: state.lang, label: t(`m_${name}`), words: { table: t("see_numbers"), day: "" } });
  const says = (words, values) => h("p", { class: "verdict" }, t(words, values));
  const small = (words, values) => h("p", { class: "small soft" }, t(words, values));
  const ear = data.self_judgement.at(-1);

  return page(
    h("p", { class: "soft" }, t("visits_done", { n: data.visits.filter((v) => v.finished).length })),
    known.length ? h("p", { class: "band-key small soft" }, h("i", { "aria-hidden": "true" }), h("span", {}, t("band")), h("i", { class: "now", "aria-hidden": "true" }), h("span", {}, t("band_now"))) : null,
    moved.map((name) => h("section", { class: "measure" }, h("h2", {}, t(`m_${name}`)), says(`c_${measures[name].status}`),
      measures[name].cautions.map((c) => h("p", {}, t(`k_${c}`))), measures[name].stale ? h("p", {}, t("c_stale")) : null, picture(name))),
    same.length ? h("section", { class: "measure" }, says("c_steady"), same.some((name) => measures[name].stale) ? h("p", {}, t("c_stale")) : null,
      h("div", { class: "folds" }, same.map((name) => h("details", { open: !moved.length && name === same[0] }, h("summary", {}, h("h2", {}, t(`m_${name}`)), icon("more")), picture(name))))) : null,
    [["steady", "c_wait"], ["baseline", "c_baseline"]].map(([status, words]) => {
      const these = learning.filter((name) => measures[name].status === status);
      return these.length ? h("section", { class: "measure" }, says(words, { n: Math.max(...these.map((name) => measures[name].needed)) }), h("ul", { class: "names" }, these.map((name) => h("li", {}, t(`m_${name}`))))) : null;
    }),
    ear ? h("section", { class: "measure" }, h("h2", {}, t("ear")), says("ear_n", { n: ear.right, of: ear.of })) : null,
    data.other_device_days ? small("other_phone", { n: data.other_device_days }) : null,
    data.other_text_days ? small("other_text", { n: data.other_text_days }) : null,
    h("p", { class: "warn small" }, icon("note"), h("span", {}, t("change_note"))));
}
