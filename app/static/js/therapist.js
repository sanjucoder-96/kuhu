// The therapist's side: who shares with me, what changed, and what they may practise.
// English only for now.
import { attempt, call, t } from "./api.js";
import { chart, scaled, UNITS } from "./chart.js";
import { goBack, h, icon, photo, pill, show, tell, tick, wordmark } from "./dom.js";
import { step } from "./way.js";

const STATUS = {
  baseline: ["Learning the usual level", "clock"], steady: ["No clear change in loudness", "same"], higher: ["Clearly louder", "up"],
  lower: ["Clearly softer", "down"], unsure: ["Loudness moved, cause unclear", "ask"],
};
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
const THROAT = { fine: "Comfortable", tired: "Tired or dry", pain: "Sore or painful" };
const MEDICINE = { under2: "under 2 h", "2to4": "2 to 4 h", over4: "over 4 h", none: "takes none" };
const day = (iso) => (iso ? new Date(iso).toLocaleDateString("en-IN", { day: "numeric", month: "short" }) : "not yet");
const round = (v, digits = 1) => (v == null ? "" : v.toFixed(digits));
const signed = (v, digits = 1) => (Math.abs(v) < 0.5 * 10 ** -digits ? "0" : `${v > 0 ? "+" : "−"}${round(Math.abs(v), digits)}`);
const some = (n, one, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;
const table = (heads, rows) => h("div", { class: "scroll" }, h("table", {}, h("thead", {}, h("tr", {}, heads.map((x) => h("th", { scope: "col" }, x)))), h("tbody", {}, rows)));
let app;

/** Every page of the desk: a quiet strip of the garden, the way back, and the work below it. */
const desk = (actions, ...nodes) => show(h("div", { class: "desk" }, h("header", { class: "desk-top" }, photo("leaves", { wide: true, eager: true }), h("div", { class: "bar" }, wordmark(), actions)), h("div", { class: "desk-body" }, nodes)));

export async function therapistHome(given) {
  app = given ?? app;
  document.documentElement.lang = "en";
  const [me, people] = await Promise.all([call("GET", "/api/me"), call("GET", "/api/people")]);
  const again = () => therapistHome();
  const row = (p) => {
    const [words, look] = STATUS[p.loudness.status];
    return h("li", {}, h("button", { type: "button", class: "person", onclick: () => attempt(() => person(p.id)) },
      h("span", { class: "who" }, h("strong", {}, p.name), h("span", { class: "small soft" }, `${p.simulated ? "Simulated person. " : ""}${LANGS[p.lang]}. ${some(p.visits, "visit")}, last ${day(p.last)}.`)),
      h("span", { class: "state" }, icon(look), h("span", {}, words)),
      h("span", { class: `state${p.comfort === "pain" ? " alert" : ""}` }, p.comfort ? icon(p.comfort) : null, h("span", {}, p.comfort ? (p.comfort === "pain" ? "Pain after the last visit" : p.comfort === "tired" ? "Tired throat after the last visit" : "Comfortable after the last visit") : "No visit yet")),
      icon("more")));
  };
  desk([pill("New key", () => attempt(async () => app.newKey((await call("POST", "/api/me/key")).key, again))), pill("Sign out", app.leave)],
    h("h1", {}, "People who share with you"),
    people.length ? h("ul", { class: "people" }, people.map(row)) : h("p", { class: "lead" }, "Nobody shares with you yet."),
    h("div", { class: "columns" },
      me.enrolled
        ? h("section", { class: "stack" }, h("h2", {}, "Invite a person"), h("p", {}, "Give this code to a person you treat. They enter it under Settings, see your name, choose how long to share, and can stop at any time."),
          h("p", { class: "key", translate: "no" }, me.invite), h("div", {}, pill("Make a new code", () => attempt(async () => { await call("POST", "/api/me/invite"); await again(); }))))
        : h("p", { class: "warn" }, icon("note"), h("span", {}, "You signed up without a code from whoever runs this Kuhu, so real people cannot share with you. Simulated people work.")),
      people.some((p) => p.simulated) ? null : h("section", { class: "stack" }, h("h2", {}, "Look around first"), h("p", {}, "Simulated people have made-up numbers, so that you can see every part of this desk before a real person shares anything."),
        h("div", {}, pill("Add simulated people to try this", () => attempt(async () => { await call("POST", "/api/people/samples"); await again(); }))))));
  step();
}

function sentence(name, m) {
  const { unit = "", digits = 1 } = UNITS[name];
  if (m.status === "baseline") return `Needs ${some(m.needed, "more practice day", "more practice days")} to learn the usual level.`;
  if (m.needed) return `Usual level known. ${some(m.needed, "more practice day", "more practice days")} before a change can be judged.`;
  const by = signed(m.difference, digits);
  const moved = by === "0" ? "Recent days are level with the first week." : `Recent days differ from the first week by ${by}${unit}.`;
  if (m.status === "unsure") return `${moved} The numbers moved, but there is an ordinary explanation.`;
  if (m.status === "steady") return `No clear change. ${moved}${m.possible ? ` Perhaps ${m.possible}: worth watching, not a finding.` : ""}`;
  return `Clearly ${m.status}. ${moved}`;
}
const weight = (m) => (m.evidence == null || m.needed ? "" : `Evidence for a change: ${m.evidence >= 100 ? "over 100" : m.evidence < 0.1 ? "under 0.1" : round(m.evidence)} to 1.`);

async function person(id) {
  const p = await call("GET", `/api/people/${id}`);
  const { measures, carry_over: carry, self_judgement: ear, words_caught: caught, visits, refused, recordings, other_device_days: others, other_text_days: texts } = p.progress;
  const [main, ...rest] = Object.keys(UNITS).filter((n) => measures[n].series.length);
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
    return h("section", { class: `measure${n === main ? " first" : ""}` }, h("h2", {}, NAMES[n]), h("p", { class: "verdict" }, sentence(n, m)),
      m.cautions.map((x) => h("p", { class: "small" }, CAUTIONS[x])), m.stale ? h("p", { class: "small" }, t("c_stale")) : null, m.series.length > 1 ? chart(m, { ...UNITS[n], ticks: true, label: NAMES[n] }) : null,
      weight(m) ? h("p", { class: "small soft" }, weight(m)) : null);
  };
  const fact = (title, rows, why) => h("section", { class: "measure" }, h("h2", {}, title), h("dl", { class: "facts" }, rows.map(([name, value]) => h("div", {}, h("dt", {}, name), h("dd", {}, value)))), h("p", { class: "small soft" }, why));

  desk(goBack("All people", () => attempt(() => therapistHome()), ""),
    p.simulated ? h("p", { class: "warn simulated" }, icon("warn"), h("span", {}, "Simulated person. A random generator made these numbers. They describe nobody.")) : null,
    h("h1", {}, p.name),
    h("div", { class: "split" },
      h("div", { class: "stack wide" },
        main ? measure(main) : h("p", {}, "No daily measure yet."),
        h("p", { class: "band-key small soft" }, h("i", { "aria-hidden": "true" }), h("span", {}, "The band is the range of the first seven practice days after a rehearsal day. The daily measure is the same every time, and each point is one day."), h("i", { class: "now", "aria-hidden": "true" }), h("span", {}, "The dark line is the average of the last five days.")),
        rest.length ? h("div", { class: "grid" }, rest.map(measure)) : null,
        h("div", { class: "grid" },
          c ? fact("Carry-over into conversation", [["In drills", `${signed(c.practice)} dB`], ["In conversation", `${signed(c.conversation)} dB`]], "Last visit, against this person's own usual.") : null,
          e ? fact("Judging own loudness", [["Right", `${e.right} of ${e.of}`]], "Last visit, before seeing the result.") : null,
          w ? fact("Words a machine listener caught", [["In the last reading", `${w.caught} of ${w.words}`]], "This is not an intelligibility score.") : null),
        last.length ? h("section", { class: "measure" }, h("h2", {}, "Recent visits"), table(["Date", "Level", "Throat before", "Throat after", "Since medicine"],
          last.map((v) => h("tr", {}, [day(v.started), String(v.level), THROAT[v.before] ?? v.before, THROAT[v.after] ?? v.after, MEDICINE[v.medicine] || "not said"].map((x) => h("td", {}, x)))))) : null,
        h("p", { class: "small soft" }, `Practises in ${LANGS[p.lang]}. ${refused} of ${recordings} recordings had a sound problem, so some numbers were left out.${others ? ` ${others} days were recorded on another microphone and are not shown.` : ""}${texts ? ` ${texts} days were read in another language, which is another text, and are not shown.` : ""}`)),
      h("aside", { class: "stack wide" },
        h("fieldset", {}, h("legend", {}, h("h2", {}, "Practice limits")), h("p", { class: "small soft" }, p.limits_by ? `Set by ${p.limits_by}.` : "These are general defaults. No therapist has set them."),
          h("div", { class: "numbers" }, Object.entries(LIMITS).map(([n, label]) => h("label", {}, h("span", {}, label), inputs[n]))),
          h("div", { class: "checks" }, Object.entries(PATHWAYS).map(([n, label]) => tick(label, ticks[n]))), pill("Save limits", save, "main")),
        h("section", { class: "stack" }, h("h2", {}, "Note to the person"), note, h("div", {}, pill("Send note", send)),
          p.notes.slice(0, 5).map((x) => h("p", { class: "small" }, h("strong", {}, `${day(x.made)}: `), x.text))))));
  step(1, () => attempt(() => therapistHome()));
}
