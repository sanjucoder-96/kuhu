// What a person sees about their own voice.  The sentence comes first and the picture after it.
// "No clear change yet" is a normal answer here, and "there may be an ordinary reason" is another.
import { call, state, t } from "./api.js";
import { chart, scaled, UNITS } from "./chart.js";
import { h, icon } from "./dom.js";

export async function progressPage() {
  const data = await call("GET", "/api/progress");
  const seen = Object.keys(UNITS).filter((name) => data.measures[name].series.length);
  const nodes = [h("h1", {}, t("progress"))];
  if (!seen.length) return [...nodes, h("p", {}, t("no_progress"))];
  nodes.push(h("p", { class: "soft" }, t("visits_done", { n: data.visits.filter((v) => v.finished).length })));
  // While the usual level is still being learnt there is one thing to say, not six times the same.
  const known = seen.filter((name) => !data.measures[name].needed);
  const learning = seen.filter((name) => data.measures[name].needed);
  if (known.length) nodes.push(h("p", { class: "soft" }, t("band")));
  const picture = (name) => chart(scaled(name, data.measures[name]), { ...UNITS[name], lang: state.lang, label: t(`m_${name}`), words: { table: t("see_numbers"), day: "" } });
  const moved = known.filter((name) => data.measures[name].status !== "steady");
  for (const name of moved) {
    const m = data.measures[name];
    nodes.push(h("section", { class: "measure" }, h("h2", {}, t(`m_${name}`)), h("p", { class: "verdict" }, t(`c_${m.status}`)),
      m.cautions.map((c) => h("p", { class: "small" }, t(`k_${c}`))), m.stale ? h("p", { class: "small" }, t("c_stale")) : null, picture(name)));
  }
  const same = known.filter((name) => data.measures[name].status === "steady");
  if (same.length) nodes.push(h("section", { class: "measure" }, h("p", { class: "verdict" }, t("c_steady")),
    same.some((name) => data.measures[name].stale) ? h("p", { class: "small" }, t("c_stale")) : null,
    h("div", { class: "folds" }, same.map((name) => h("details", { open: !moved.length && name === same[0] }, h("summary", {}, icon("more"), h("h2", {}, t(`m_${name}`))), picture(name))))));
  for (const [status, words] of [["steady", "c_wait"], ["baseline", "c_baseline"]]) {
    const these = learning.filter((name) => data.measures[name].status === status);
    if (these.length) nodes.push(h("section", { class: "measure" }, h("p", { class: "verdict" }, t(words, { n: Math.max(...these.map((name) => data.measures[name].needed)) })),
      h("ul", { class: "opened" }, these.map((name) => h("li", {}, t(`m_${name}`))))));
  }
  const ear = data.self_judgement.at(-1);
  if (ear) nodes.push(h("section", { class: "measure" }, h("h2", {}, t("ear")), h("p", { class: "verdict" }, t("ear_n", { n: ear.right, of: ear.of }))));
  if (data.other_device_days) nodes.push(h("p", { class: "small soft" }, t("other_phone", { n: data.other_device_days })));
  if (data.other_text_days) nodes.push(h("p", { class: "small soft" }, t("other_text", { n: data.other_text_days })));
  nodes.push(h("p", { class: "warn small" }, t("change_note")));
  return nodes;
}
