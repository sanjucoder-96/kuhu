// The therapist's side: who shares with me, what changed, and what they may practise.
// English only for now.
import { attempt, call, t } from "./api.js";
import { chart, scaled, UNITS } from "./chart.js";
import { h, icon, pill, show, tell } from "./dom.js";

const STATUS = { baseline: ["Learning the usual level", "leaf"], steady: ["No clear change", "next"], higher: ["Clearly louder", "chart"], lower: ["Clearly softer", "chart"], unsure: ["Moved, cause unclear", "again"] };
const NAMES = {
  loudness_db: "Reading loudness, against own usual", pitch_sd_st: "Pitch variation, semitones (SD)", hold_s: "Held vowel, seconds",
  pause_share: "Pausing, share of reading time", syllable_rate: "Reading rate, syllables per second", ddk_rate: "Pa-ta-ka, syllables per second",
};
const LIMITS = {
  gain_db: "Practice target above usual (dB)", ceiling_db: "Loudness ceiling above usual (dB)", rest_s: "Rest between tries (seconds)",
  visits_per_day: "Visits a day", tries: "Practice tries a visit", max_level: "Longest phrase level",
};
const CAUTIONS = {
  medicine: "Recorded at different times after medicine than at the start.", fewer_days: "Fewer practice days than at the start, so good days may be over-represented.",
  distance: "Loudness moved without the change in spectral balance that a stronger voice brings. The phone may have moved.",
};
const PATHWAYS = { loudness: "Strong voice", pitch: "Pitch variation", articulation: "Articulation", pacing: "Pacing and pauses", conversation: "Conversation" };
const LANGS = { en: "English", hi: "Hindi", te: "Telugu" };
const MEDICINE = { under2: "under 2 h", "2to4": "2 to 4 h", over4: "over 4 h", none: "takes none" };
const day = (iso) => (iso ? new Date(iso).toLocaleDateString("en-IN", { day: "numeric", month: "short" }) : "Not yet");
const round = (v, digits = 1) => (v == null ? "" : v.toFixed(digits));
const signed = (v, digits = 1) => (Math.abs(v) < 0.5 * 10 ** -digits ? "0" : `${v > 0 ? "+" : ""}${round(v, digits)}`);
const state = (kind) => h("span", { class: "state" }, icon(STATUS[kind][1]), STATUS[kind][0]);
const table = (heads, rows) => h("div", { class: "scroll" }, h("table", {}, h("thead", {}, h("tr", {}, heads.map((x) => h("th", { scope: "col" }, x)))), h("tbody", {}, rows)));
let app;

export async function therapistHome(given) {
  app = given ?? app;
  document.documentElement.lang = "en";
  const [me, people] = await Promise.all([call("GET", "/api/me"), call("GET", "/api/people")]);
  const again = () => therapistHome();
  const rows = people.map((p) => h("tr", {},
    h("td", {}, h("strong", {}, p.name), p.simulated ? h("span", { class: "small soft" }, " (simulated)") : null), h("td", {}, LANGS[p.lang]), h("td", {}, String(p.visits)),
    h("td", {}, day(p.last)), h("td", {}, p.comfort === "pain" ? h("strong", {}, "Pain after last visit") : p.comfort || "Not yet"), h("td", {}, state(p.loudness.status)),
    h("td", {}, pill("Open", () => attempt(() => person(p.id))))));
  show(h("div", { class: "desk" },
    h("div", { class: "head" }, h("h1", {}, "People who share with you"),
      pill("New key", () => attempt(async () => app.newKey((await call("POST", "/api/me/key")).key, again)), "plain"), pill("Sign out", app.leave, "plain")),
    me.enrolled
      ? h("div", { class: "stack tight" }, h("p", {}, "Give this code to a person you treat. They enter it under Settings, see your name, choose how long to share, and can stop at any time."),
        h("div", { class: "head" }, h("p", { class: "key", translate: "no" }, me.invite), pill("Make a new code", () => attempt(async () => { await call("POST", "/api/me/invite"); await again(); }), "plain")))
      : h("p", { class: "warn" }, "You signed up without a code from whoever runs this Kuhu, so real people cannot share with you. Simulated people work."),
    people.length ? table(["Name", "Language", "Visits", "Last visit", "Comfort after", "Everyday loudness", ""], rows) : h("p", {}, "Nobody shares with you yet."),
    people.some((p) => p.simulated) ? null : h("div", {}, pill("Add simulated people to try this", () => attempt(async () => { await call("POST", "/api/people/samples"); await again(); })))));
}

function sentence(name, m) {
  const { unit = "", digits = 1 } = UNITS[name];
  if (m.status === "baseline") return `Needs ${m.needed} more practice days to learn the usual level.`;
  if (m.needed) return `Usual level known. ${m.needed} more practice days before a change can be judged.`;
  const moved = `Recent days differ from the first week by ${signed(m.difference, digits)}${unit}.`;
  const weight = m.evidence == null ? "" : ` Evidence for a change: ${m.evidence >= 100 ? "over 100" : m.evidence < 0.1 ? "under 0.1" : round(m.evidence)} to 1.`;
  if (m.status === "unsure") return `${moved} The numbers moved, but there is an ordinary explanation.${weight}`;
  if (m.status === "steady") return `No clear change. ${moved}${weight}${m.possible ? ` Perhaps ${m.possible}: worth watching, not a finding.` : ""}`;
  return `Clearly ${m.status}. ${moved}${weight}`;
}

async function person(id) {
  const p = await call("GET", `/api/people/${id}`);
  const { measures, carry_over: carry, self_judgement: ear, words_caught: caught, visits, refused, recordings, other_device_days: others, other_text_days: texts } = p.progress;
  const seen = Object.keys(UNITS).filter((n) => measures[n].series.length);
  const last = visits.filter((v) => v.finished).slice(-6).reverse();
  const c = carry.at(-1), e = ear.at(-1), w = caught.at(-1);

  const inputs = Object.fromEntries(Object.keys(LIMITS).map((n) => [n, h("input", { type: "number", min: p.bounds[n][0], max: p.bounds[n][1], step: n.endsWith("_db") ? 0.5 : 1, value: String(p.limits[n]) })]));
  const ticks = Object.fromEntries(Object.keys(PATHWAYS).map((n) => [n, h("input", { type: "checkbox", checked: p.limits.pathways.includes(n) })]));
  const save = () => attempt(async () => {
    const body = Object.fromEntries(Object.entries(inputs).map(([n, i]) => [n, i.valueAsNumber]));
    body.pathways = Object.keys(ticks).filter((n) => ticks[n].checked);
    try {
      await call("PUT", `/api/people/${id}/limits`, body);
    } catch (error) {
      if (error.status !== 422) throw error;
      return tell(error.code === "pathways" ? "Choose at least one pathway." : `Check "${LIMITS[error.code]}". ${error.code === "ceiling_db" ? "It must be 3 to 12, and at least 2 above the target." : `Allowed: ${p.bounds[error.code]?.join(" to ")}.`}`);
    }
    await person(id);
    return tell("Saved. It applies from the next visit.");
  });
  const note = h("textarea", { maxlength: 600, rows: 4, "aria-label": "Note" });
  const send = () => attempt(async () => {
    if (!note.value.trim()) return;
    await call("POST", `/api/people/${id}/notes`, { text: note.value });
    await person(id);
  });
  const measure = (n) => {
    const m = scaled(n, measures[n]);
    return h("section", { class: "measure" }, h("h3", {}, NAMES[n]), h("p", { class: "verdict" }, sentence(n, m)), m.cautions.map((x) => h("p", {}, CAUTIONS[x])), m.stale ? h("p", {}, t("c_stale")) : null,
      m.series.length > 1 ? chart(m, { ...UNITS[n], label: NAMES[n] }) : null);
  };
  const block = (title, ...inner) => h("section", { class: "measure" }, h("h3", {}, title), inner);

  show(p.simulated ? h("p", { class: "simulated" }, "Simulated person. A random generator made these numbers. They describe nobody.") : null, h("div", { class: "desk" },
    h("div", { class: "head" }, h("h1", {}, p.name), pill("All people", () => attempt(() => therapistHome()))),
    h("div", { class: "split" },
      h("div", { class: "stack" },
        h("p", { class: "soft" }, `${LANGS[p.lang]}. The daily measure is the same every time, and each point is one day. The band is the range of the first seven practice days after a rehearsal day. ${refused} of ${recordings} recordings had a sound problem, so some numbers were left out.${others ? ` ${others} days were recorded on another microphone and are not shown.` : ""}${texts ? ` ${texts} days were read in another language, which is another text, and are not shown.` : ""}`),
        seen.length ? h("div", { class: "grid" }, seen.map(measure)) : h("p", {}, "No daily measure yet."),
        h("div", { class: "grid" },
          c ? block("Carry-over into conversation", h("p", {}, `Last visit: ${signed(c.practice)} dB against usual in drills, ${signed(c.conversation)} dB in conversation.`)) : null,
          e ? block("Judging own loudness", h("p", {}, `Last visit: right on ${e.right} of ${e.of} tries, before seeing the result.`)) : null,
          w ? block("Words a machine listener caught", h("p", {}, `${w.caught} of ${w.words} in the last reading. This is not an intelligibility score.`)) : null),
        last.length ? block("Recent visits", table(["Date", "Level", "Throat before", "Throat after", "Since medicine"],
          last.map((v) => h("tr", {}, [day(v.started), String(v.level), v.before, v.after, MEDICINE[v.medicine] || "not said"].map((x) => h("td", {}, x)))))) : null),
      h("div", { class: "stack" },
        h("fieldset", {}, h("legend", {}, h("h2", {}, "Practice limits")), h("p", { class: "soft" }, p.limits_by ? `Set by ${p.limits_by}.` : "These are general defaults. No therapist has set them."),
          h("div", { class: "numbers" }, Object.entries(LIMITS).map(([n, label]) => h("label", {}, h("span", {}, label), inputs[n]))),
          h("div", { class: "checks" }, Object.entries(PATHWAYS).map(([n, label]) => h("label", {}, ticks[n], label))), pill("Save limits", save)),
        h("div", { class: "stack" }, h("h2", {}, "Note to the person"), note, pill("Send note", send),
          p.notes.slice(0, 5).map((x) => h("p", { class: "small" }, h("strong", {}, `${day(x.made)}: `), x.text)))))));
}
