// Draws the results of bench/ exactly as the scripts wrote them.  No measured number is typed into
// this page: without its result file a section is not there.  Every section stands in the
// chapter of its kind of proof and carries that kind on its face, so that a picture of one part of
// this page cannot pass for more than it is.
import { applyEase } from "../js/api.js";
import { bar, h, icon, link, photo, pill } from "../js/dom.js";
import { bars, fixed, lines, more, percent, ranges, shares, sharesKey, table } from "./parts.js";

/* ------------------------------------------------------------------ kinds of proof */

const KINDS = {
  patients: {
    name: "Patients' voices", title: "Voices of people with a diagnosis",
    asks: "Does it still measure the voices it is meant for?",
    can: "Whether the ruler works on voices changed by Parkinson's, by a stroke or by a disorder of the voice: how often a number can be given, and how often it is wrong.",
    not: "Anything about treatment. Each person was recorded once, by other researchers, for another purpose. Nobody in these recordings has ever used Kuhu.",
  },
  volunteers: {
    name: "Volunteers' voices", title: "Voices of healthy volunteers",
    asks: "Does it hold for real voices, rooms and browsers?",
    can: "Whether numbers survive real voices, noise, distance, browsers and different days, where the truth is known.",
    not: "How a voice with Parkinson's or dysarthria behaves. A volunteer is never proof about a patient.",
  },
  synthetic: {
    name: "Made-up sounds", title: "Sounds made by a program",
    asks: "Is the number right when the truth is exact?",
    can: "Whether counting and timing are right when speed and length are known exactly.",
    not: "How people sound. A program is more regular than any speaker.",
  },
  simulated: {
    name: "Simulation", title: "Simulated people and services",
    asks: "Is the arithmetic sound?",
    can: "How a rule behaves over thousands of months of practice that nobody has to live through, if people behave as assumed.",
    not: "Whether people do behave as assumed. There is no voice in these tests at all.",
  },
  service: {
    name: "Live service", title: "Sarvam's live service",
    asks: "Do the real calls work, and how fast?",
    can: "Whether the calls to Sarvam work, and how long they took on that day.",
    not: "Whether the conversation helps anyone.",
  },
};
KINDS.open = { name: "People practising", asks: "Does practising with Kuhu help anyone?" };

/** A sign for each kind of proof: full for patients' voices, and fainter the further away from them it is. */
const SIGNS = {
  patients: [["circle", { r: 8 }]], volunteers: [["circle", { r: 7, class: "ring" }], ["circle", { r: 3.5 }]],
  synthetic: [["circle", { r: 7, class: "ring" }], ["path", { d: "M-5 5 5-5M-7 0 0-7M0 7 7 0", class: "ring" }]],
  simulated: [["circle", { r: 7, class: "ring", "stroke-dasharray": "4.4 2.9" }]], service: [["circle", { r: 7, class: "ring" }]], open: [["circle", { r: 7, class: "ring", "stroke-dasharray": "0.1 4.3" }]],
};
const sign = (name) => h("svg", { class: `sign is-${name}`, viewBox: "-9 -9 18 18", "aria-hidden": "true" }, SIGNS[name].map(([shape, props]) => h(shape, props)));
const kind = (name, extra) => h("span", { class: "kind" }, sign(name), h("span", {}, KINDS[name].name, extra ? `, ${extra}` : null));

/** Finding first, then the picture, then what it cannot show and how to run it again. */
function section(result, title, text, ...body) {
  const how = CHANGED[result.name];
  return h("section", { class: "finding", id: result.name }, h("div", { class: "words" }, kind(result.evidence, how), h("h3", { class: "claim" }, title), text.filter(Boolean).map((p) => h("p", {}, p)),
    h("div", { class: "source" }, h("p", {}, h("b", {}, "Limits. "), result.limits.join(" ")),
      result.sets?.length ? h("p", {}, h("b", {}, "Recordings. "), result.sets.map((s) => `${s.name} (${s.licence})`).join(", ")) : null,
      h("p", {}, h("code", {}, result.run.command), ` ${result.run.at.slice(0, 10)}`))),
  h("details", { class: "behind", open: wide.matches }, h("summary", {}, "See the numbers"), h("div", { class: "proof" }, body)));
}
/** On a phone the tables and charts open when they are asked for.  Beside the words there is room for them. */
const wide = matchMedia("(min-width: 700px)");
wide.addEventListener("change", () => wide.matches && document.querySelectorAll(".behind").forEach((d) => { d.open = true; }));
/** What a program did to the recordings, where it did something.  It belongs on the face of the section. */
const CHANGED = {
  alone: "and volunteers', some joined by computer", talk: "and others', as recorded",
  "patients-mdvr": "noise added by computer", "patients-bengali": "noise added by computer", "agreement-mdvr": "as recorded", conventional: "and volunteers', altered by computer",
  overload: "and volunteers', altered by computer", heldout: "as recorded", days: "as recorded", browser: "played through Chrome", noise: "noise added by computer", voices: "altered and mixed by computer", distance: "in simulated rooms",
  devices: "altered by computer", "agreement-fleurs": "as recorded",
};

/* --------------------------------------------------------------- the far shore */

const tests = (n) => `${n} ${n === 1 ? "test" : "tests"}`;
/** The question that matters stands on the other side of the water. */
const shore = (all) => h("div", { class: "shore" }, h("div", { class: "water" }, h("div", { class: "lake" }, photo("shore", { wide: true, eager: true }))),
  h("div", { class: "lake" }, h("p", { class: "far" }, h("b", {}, "Does practising with it help anyone?"), " Not tested yet."),
    all ? h("p", { class: "near" }, h("b", {}, tests(all)), " of how it measures, all on this side of the water.") : null));

/** Every finding in a line, by kind of proof, nearest to a patient first. */
function overview(chapters, all) {
  const row = (name, asks, count) => [sign(name), h("b", {}, KINDS[name].name), h("span", { class: "asks" }, asks), h("span", { class: "count" }, count)];
  return h("section", { class: "overview", "aria-labelledby": "overview" }, h("header", {}, h("h2", { id: "overview" }, `What ${all} tests found`), h("p", {}, "Open a kind of proof to see its findings. The further down, the further away from a person with a speech difficulty.")),
    h("div", { class: "folds" }, h("a", { class: "row", href: "#people" }, row("open", KINDS.open.asks, "No test yet"), icon("more")),
      chapters.map(({ name, sections }, i) => h("details", { open: i === 0 }, h("summary", { class: "row" }, row(name, KINDS[name].asks, tests(sections.length)), icon("more")),
        h("ul", { class: "claims" }, sections.map((s) => h("li", {}, h("a", { href: `#${s.id}` }, s.querySelector(".claim").textContent))))))));
}

const NEEDED = [
  ["Practice with Kuhu makes a voice stronger, or keeps it strong", "A controlled study with people who have Parkinson's or dysarthria, planned with a speech therapist and an ethics committee"],
  ["Family and strangers understand the person better", "Listeners who do not know which recording came first"],
  ["Weeks of practice are safe for the voice", "A therapist who follows each person, and a stop rule"],
  ["“Clearly higher” in the app is a change that matters in daily life", "The same people measured by Kuhu and judged by a therapist over months"],
  ["It measures Hindi and Telugu speakers with dysarthria correctly", "Recordings of such speakers. No open ones were found"],
  ["Older people with tremors can use it alone", "Such people, their own phones, and somebody who watches quietly"],
  ["The Hindi and Telugu words sound natural and kind", "Native speakers. The sheets for them are ready"],
];
function people() {
  return h("section", { class: "chapter", id: "people" }, h("header", {}, h("div", {}, kind("open", "not validated"), h("h2", {}, "Nothing is shown yet")),
    h("p", {}, "These are the claims that matter most, and there is no evidence for any of them. Nothing further down this page fills the gap, however good it looks.")),
  h("ul", { class: "entries two" }, NEEDED.map(([claim, takes]) => h("li", {}, h("p", { class: "what" }, claim), h("p", {}, h("span", { class: "soft" }, "It would take: "), takes)))));
}

/* ------------------------------------------------------------------ what went against us */

function against(found) {
  const { heldout, conventional, change, devices, noise, voices } = found, rows = [];
  const say = (r, what, number, extra) => rows.push(h("li", {}, h("b", { class: "number" }, number), h("p", { class: "what" }, what), kind(r.evidence, extra)));
  if (heldout) {
    const five = heldout.rows.find((r) => r.series.startsWith("5 dB")), [now, old] = ["Kuhu v0.3", "Kuhu v0.2"].map((n) => five.rules[n]);
    say(heldout, "The stricter rule misses real changes that the old one found. A step of 5 dB was noticed within one short session in fewer people.", `${now.called} of ${five.people}, was ${old.called}`);
    const clean = (tool) => heldout.loudness.find((l) => l.room === "clean" && l.tool === tool && l.weighting === "Z").median_error_db;
    say(heldout, "On a clean recording the simplest method, the average level of the whole file, is closer to a calibrated meter than Kuhu.", `${fixed(clean("Plain RMS"), 2)} dB against ${fixed(clean("Kuhu"), 2)} dB`);
  }
  if (conventional) {
    const talk = conventional.rows.filter((r) => r.case.startsWith("neighbours, 20")), of = (tool) => talk.find((r) => r.tool === tool).p95_error_db;
    if (talk.length) say(conventional, "With neighbours talking softly in the background, the simple average is steadier than Kuhu.", `${fixed(of("Plain RMS"), 2)} dB against ${fixed(of("Kuhu"), 2)} dB`, "and volunteers'");
  }
  if (noise) say(noise, "In deliberately noisy recordings Kuhu often gives no number at all, and pauses are still wrong without a warning too often.", `${percent(noise.overall.new.pause_share.refused)} refused, ${percent(noise.overall.new.pause_share.wrong_unwarned)} wrong`);
  if (noise?.overall["v0.3"]) {
    const now = noise.overall.new, was = noise.overall["v0.3"];
    const worse = [["loudness", "loudness"], ["pitch_spread", "melody"], ["pause_share", "pauses"]].filter(([key]) => now[key].wrong_unwarned > was[key].wrong_unwarned);
    if (worse.length) say(noise, "In noise Kuhu now measures what version 0.3 refused as another voice, and some of that is wrong without a warning. It was the one goal of that change that was missed.", worse.map(([key, name], i) => [i ? h("br") : null, `${name} ${percent(now[key].wrong_unwarned, 1)}, was ${percent(was[key].wrong_unwarned, 1)}`]));
  }
  if (voices) say(voices, "With a second voice in the room the pauses are still often wrong without a warning, most of all when that voice is as low as the person's own and speaks only while they pause.", `${percent(voices.overall["a second person"].after.pause_share.wrong_unwarned)} wrong`);
  if (change) {
    const phone = change.traps.find((t) => t.trap.startsWith("phone moved")), all = change.any_of_seven["carry0.6"];
    if (phone) say(change, "Someone who starts holding the phone 10 cm closer is told that their loudness changed. Only a note about effort warns them.", percent(phone.false_change["Kuhu v0.3"]));
    say(change, "Kuhu follows seven measures. When days resemble each other strongly, a false change in at least one of them within a month is likelier than the rule for one measure promises.", percent(all));
  }
  if (devices) {
    const soft = devices.overload.find((o) => o.clipping !== "hard" && o.over_full_scale_db === 6);
    say(devices, "A microphone that rounds off loud peaks is not noticed, and then loudness reads too low.", `up to ${fixed(soft.loudness_error_when_not_noticed.worst)} dB`);
  }
  return h("section", { class: "chapter", id: "against" }, h("header", {}, h("h2", {}, "What went against Kuhu"), h("p", {}, "Results that a sales page would leave out.")), h("ul", { class: "entries" }, rows));
}

/* ------------------------------------------------------------------ volunteers */

const NEW = "Kuhu v0.3", OLD = "Kuhu v0.2", TTEST = "t-test at every visit";
const LOOKS = { [NEW]: "one", [OLD]: "three", [TTEST]: "two" }; // the same colour for the same rule everywhere
const RULES = { [NEW]: "Kuhu, this version", [OLD]: "Kuhu, version 0.2", [TTEST]: "t-test at each visit", "Mann-Whitney at every visit": "Mann-Whitney test", "Trend line at every visit": "Trend line", CUSUM: "CUSUM chart", "Reliable change index": "Reliable change index", "3 SD off the usual": "Beyond 3 SD", "2 dB off the usual": "More than 2 dB off" };

function heldout(r) {
  const at = (start) => r.rows.find((row) => row.series.startsWith(start)), none = at("nothing"), loud = at("normal to loud"), five = at("5 dB"), three = at("3 dB");
  const plot = (row) => ranges(Object.entries(RULES).map(([key, name]) => [name, row.rules[key], key === NEW]), row.people, row.series);
  const shift = none.calibrated_shift_between_sessions_db;
  return section(r, `On ${none.people} new speakers it raised ${none.called} false alarms, where a t-test raised ${none.rules[TTEST].called}`, [
    "The questions, the numbers that would count as success and the method were written down before these voices were opened, and the rule has not been touched since. The check for other voices was later rebuilt, partly on these recordings, so the figures here come from repeating the test with the measuring as it is now.",
    `Nothing changed on purpose between two sessions, and Kuhu called a change in ${none.called} of ${none.people} people (95% interval ${percent(none.interval_95[0], 1)} to ${percent(none.interval_95[1], 1)}). A calibrated meter shows that both had really shifted, by ${shift.people_called.map((v) => fixed(Math.abs(v))).join(" and ")} dB.`,
    `When the speakers were asked to read louder it noticed ${loud.called} of ${loud.people}. The price of caution is in the third picture: a step of 5 dB, made by computer, was noticed in ${five.called} of ${five.people}, and one of 3 dB in ${three.called}, before the session ran out. The other rules notice nearly all, and also what is not there.`],
  h("h4", {}, "Nothing changed: who was told that it did?"), h("p", { class: "small soft" }, "Fewer is better. Dot: this test. Line: 95% interval."), plot(none),
  h("h4", {}, "They read louder on purpose: who was noticed?"), h("p", { class: "small soft" }, "More is better."), plot(loud),
  h("h4", {}, "5 dB added by computer: who was noticed?"), h("p", { class: "small soft" }, "More is better."), plot(five),
  more("Every series and rule", table(["Rule", ...r.rows.map((row) => row.series)], Object.keys(r.rules).map((name) => [name, ...r.rows.map((row) => `${row.rules[name].called} of ${row.people}`)]), "Every rule on every series of the held-out test")),
  more("Against a calibrated level meter", table(["Recording", "Tool", "Middle error", "95% are within", "No number given"], r.loudness.filter((l) => l.weighting === "Z" && !l.only_where_kuhu_answers && ["clean", "in added noise"].includes(l.room))
    .map((l) => [l.room, l.tool, `${fixed(l.median_error_db, 2)} dB`, `${fixed(l.p95_error_db, 2)} dB`, percent(l.refused, 1)]), "Loudness steps against calibrated levels"),
  h("p", { class: "small" }, "The meter's figure is itself an average over the whole file, which is what plain RMS computes. That favours the simple tools here.")));
}

function days(r) {
  const loud = r.rows.filter((d) => d.measure.startsWith("Loudness"));
  return section(r, "The same person differs by about 2 dB from one day to the next", [
    `Among 100 healthy people loudness varied with a standard deviation of ${loud.map((d) => `${fixed(d.sd_between_days)} dB (${d.group === "Females" ? "women" : "men"}, 95% interval ${fixed(d.interval_95[0])} to ${fixed(d.interval_95[1])})`).join(" and ")}. One louder day proves nothing.`,
    "Until version 0.3 Kuhu's simulations had only assumed 2 dB. This is the first check of that assumption on real days."],
  table(["Measure", "Group", "Spread between days (SD)", "95% interval", "One person in ten has more than"], r.rows.map((d) => [d.measure, d.group === "Females" ? "Women" : "Men", fixed(d.sd_between_days, 2), `${fixed(d.interval_95[0], 2)} to ${fixed(d.interval_95[1], 2)}`, fixed(d.p90_person, 2)]), "How much measures vary between days"));
}

function noise(r) {
  const names = { loudness: "Loudness", pause_share: "Pauses", pitch_spread: "Melody" };
  const rows = (which) => Object.entries(names).map(([key, name]) => { const o = r.overall[which][key]; return shares(name, [["right", o.right, "main"], ["refused", o.refused, "quiet"], ["wrong without a warning", o.wrong_unwarned, "wrong"]]); });
  const was = r.overall.old, before = r.overall["v0.3"], now = r.overall.new;
  return section(r, "In noise it would rather say nothing than be wrong", [
    `Real noises were added to real voices at four strengths, and the true change was known. A wrong number shown without any warning is the worst result. For loudness that happened in ${percent(now.loudness.wrong_unwarned, 1)} of the recordings, down from ${percent(was.loudness.wrong_unwarned, 1)} in the first version; for pauses in ${percent(now.pause_share.wrong_unwarned, 1)}, down from ${percent(was.pause_share.wrong_unwarned, 1)}.`,
    `The price is refusing: ${percent(now.loudness.refused)} of loudness numbers and ${percent(now.pause_share.refused)} of pause numbers in this deliberately noisy set. Neighbours talking and a television are still the hardest.`,
    before ? `Version 0.3 was wrong without a warning in ${percent(before.loudness.wrong_unwarned, 1)} for loudness, ${percent(before.pause_share.wrong_unwarned, 1)} for pauses and ${percent(before.pitch_spread.wrong_unwarned, 1)} for melody.${["loudness", "pitch_spread"].every((m) => now[m].wrong_unwarned > before[m].wrong_unwarned) ? " So loudness and melody have become slightly worse, because Kuhu now measures what it used to refuse as another voice." : ""}` : null],
  sharesKey(), h("h4", {}, "This version"), rows("new"), before ? [h("h4", {}, "Version 0.3"), rows("v0.3")] : null, h("h4", {}, "First version"), rows("old"),
  more("Every noise and strength", table(["Noise", "Voice above noise", "Loudness wrong / refused", "Pauses wrong / refused", "Melody wrong / refused"], r.rows.map((row) => [row.noise, `${row.speech_above_noise_db} dB`,
    ...["loudness", "pause_share", "pitch_spread"].map((m) => `${percent(row[m].wrong_unwarned)} / ${percent(row[m].refused)}`)]), "Share of wrong and refused numbers for every noise")));
}

const ALONE = { "as recorded": "As recorded", "weak syllables": "Weak syllables", "voice dies away": "The last sound dies away", "weak syllables, dies away": "Both", "some phrases softer": "Some phrases softer", "some phrases softer and lower": "Some phrases softer and lower" };
const VERSIONS = { before: "version\u00a00.3", after: "now" };
const SECOND = { television: "Television", "a remark in a pause": "A remark in a pause", "a remark after the end": "A remark after the end", "the app's own voice": "Kuhu's own voice" };

/** Before is version 0.3, whose measuring is kept in bench/legacy; now is what the app does. */
function voices(r) {
  const alone = r.rows.filter((w) => ALONE[w.kind]), second = r.rows.filter((w) => w.kind.startsWith("a remark") || w.kind === "television");
  const of = (some, version, what) => some.reduce((n, w) => n + w[version][what], 0) / some.reduce((n, w) => n + w.n, 0);
  const claimed = (some, version, digits = 0) => percent(of(some, version, "another_voice_claimed"), digits);
  const part = (some, version, key) => { const asked = some.map((w) => w[version].pause_share).filter(Boolean); return asked.reduce((n, m) => n + m[key] * m.n, 0) / asked.reduce((n, m) => n + m.n, 0); };
  const wrong = (group) => ["after", "before"].map((v) => percent(r.overall[group][v].pause_share.wrong_unwarned));
  const [weak, weakWas] = wrong("one person, strength changed"), [two, twoWas] = wrong("a second person"), [own, ownWas] = wrong("the app's own voice");
  const pauses = (name, some) => ["before", "after"].map((v) => shares(`${name}, ${VERSIONS[v]}`, [["right", part(some, v, "right"), "main"], ["refused", part(some, v, "refused"), "quiet"], ["wrong without a warning", part(some, v, "wrong_unwarned"), "wrong"]]));
  const name = (w) => `${ALONE[w.kind] ?? SECOND[w.kind]}${w.below_the_voice_db ? `, ${w.below_the_voice_db} dB weaker` : ""}`;
  const both = (w, v, m) => (w[v][m] ? `${percent(w[v][m].wrong_unwarned)} / ${percent(w[v][m].refused)}` : "truth unknown");
  return section(r, `One person was taken for two in ${claimed(alone, "before")} of recordings. Now it is ${claimed(alone, "after", 1)}`, [
    `A voice with Parkinson's can lose its strength in the middle of a sentence and come back. Version 0.3 took such quiet syllables for somebody else. The weakest of them can still pass for silence: where a computer had changed the strength of one voice, the pauses were wrong without a warning in ${weak}, against ${weakWas} with version 0.3.`,
    `With a real second voice, a television or a remark, the pauses were wrong without a warning in ${two} of recordings, against ${twoWas}. That is still far too many. Kuhu knows nobody's voice, so a remark that is as low as the person's own counts as theirs. Where Kuhu cannot tell, it says so, and holds back only the numbers that depend on it.`,
    `Kuhu's own voice, still dying away when listening began, made the pauses wrong in ${ownWas}, and now in ${own}.`],
  h("h4", {}, "One person alone: who was told of another voice?"), h("p", { class: "small soft" }, "Fewer is better. Dot: this test. Line: 95% interval."),
  ranges(alone.flatMap((w) => ["before", "after"].map((v) => [`${ALONE[w.kind]}, ${VERSIONS[v]}`, { called: w[v].another_voice_claimed, share: w[v].another_voice_claimed / w.n, interval_95: w[v].claimed_interval_95 }, v === "after"])), alone[0].n, "told of another voice"),
  h("h4", {}, "A second voice: what became of the pause numbers"), sharesKey(), pauses("Television", second.filter((w) => w.kind === "television")), pauses("A remark", second.filter((w) => w.kind !== "television")),
  more("Another voice, claimed or in doubt", table(["What was heard", "Claimed, version 0.3", "Claimed, now", "In doubt, now"], r.rows.map((w) => [name(w), ...["before", "after"].map((v) => `${w[v].another_voice_claimed} of ${w.n}`), `${w.after.called_unclear} of ${w.n}`]), "Another voice claimed or in doubt")),
  more("Numbers wrong without a warning, and numbers refused", table(["What was heard", ...["Pauses", "Melody", "Loudness"].flatMap((m) => [`${m}, version 0.3`, `${m}, now`])], r.rows.map((w) => [name(w), ...["pause_share", "pitch_sd_st", "loudness_db"].flatMap((m) => [both(w, "before", m), both(w, "after", m)])]), "Share of wrong and refused numbers with one and two voices")));
}

function browser(r) {
  const short = { "Kuhu (all processing off)": "As Kuhu records", "Kuhu, older sound path": "Kuhu on an older browser", "Gain control on": "Gain control on", "Browser defaults (all on)": "The browser's own defaults" };
  const usual = r.table.find((t) => t.way.startsWith("Browser")), kuhu = r.table[0];
  return section(r, "A browser's defaults would erase the very thing being practised", [
    `Voices were played through real Chrome at three levels, ${kuhu.played_step_db} dB from the softest to the strongest. With the settings that web pages normally get, only ${fixed(usual.measured_step_db)} dB of that came through, because the browser evens out loudness for calls. With Kuhu's settings, ${fixed(kuhu.measured_step_db)} dB came through and no reading was off by more than ${kuhu.worst_loudness_error_db} dB.`,
    `When the browser says it changes the sound, Kuhu gives no loudness number: ${r.table.reduce((n, t) => n + t.loudness_refused, 0)} of ${r.table.reduce((n, t) => n + (t.loudness_refused ? t.n : 0), 0)} such recordings were refused. And because a browser can be wrong about itself, a page lets the phone listen to its own loudspeaker.`],
  h("h4", {}, `How much of an ${kuhu.played_step_db} dB change came through`), bars(r.table.map((t) => [short[t.way] ?? t.way, t.measured_step_db, t.browser_says.includes("on") ? "wrong" : "main"]), 20, " dB", { mark: kuhu.played_step_db }),
  r.self_check.length ? [h("h4", {}, "The phone check, on a virtual phone"), table(["Phone", "Played", "Heard", "What the page said"], r.self_check.map((c) => [c.phone, `${c.played_db} dB`, c.heard ?? "none", c.verdict]), "The phone check on honest and dishonest browsers"),
    h("p", {}, h("a", { href: "/check/" }, "Check this phone"))] : null);
}

function distance(r) {
  const near = r.rows[0], points = (get) => r.rows.map((d) => [d.distance_m, get(d)]), withUsual = (list) => [...list, [0.3, 0]].sort((a, b) => a[0] - b[0]);
  return section(r, "Moving the phone looks like a stronger voice, so distance is watched", [
    `Bringing the phone from 30 cm to ${near.distance_m * 100} cm adds ${fixed(near.loudness_db.mean)} dB although the voice is the same. That could pass for progress.`,
    "A truly stronger voice also gets brighter, and a nearer one does not. When loudness rises without that change in balance, Kuhu says that the cause is unclear instead of calling it progress. Melody and pauses hardly move with distance."],
  lines([{ name: "What Kuhu hears", look: "one", points: withUsual(points((d) => d.loudness_db.mean)) }, { name: "Open air, by physics", look: "reference", points: withUsual(points((d) => d.expected_loudness_db)) }], { x: Math.log, xs: [0.15, 0.2, 0.3, 0.5, 1], ys: [-12, -6, 0, 6], xName: "Distance from mouth to phone", yName: "Change in loudness against 30 cm", label: "Loudness falls as the phone moves away", xTick: (v) => `${Math.round(v * 100)} cm`, yTick: (v) => `${v > 0 ? "+" : ""}${Number(v.toFixed(1))} dB` }));
}

function devices(r) {
  const hard = r.overload.find((o) => o.clipping === "hard" && o.over_full_scale_db === 6), soft = r.overload.find((o) => o.clipping !== "hard" && o.over_full_scale_db === 6);
  return section(r, "Two microphones are never compared", [
    `The same voice through different simulated microphones came out between ${fixed(Math.min(...r.rows.map((d) => d.loudness_db.mean ?? 0)))} and +${fixed(Math.max(...r.rows.map((d) => d.loudness_db.mean ?? 0)))} dB. So a new microphone starts a new baseline.`,
    `When a microphone was overloaded by 6 dB, ${percent(hard.noticed_with_recorder)} of the recordings were refused, and those that were kept were off by at most ${fixed(hard.loudness_error_when_not_noticed.worst)} dB. Gentle overload, which rounds the peaks instead of cutting them, was noticed in ${percent(soft.noticed_with_recorder)}, and then loudness reads up to ${fixed(soft.loudness_error_when_not_noticed.worst)} dB too low.`],
  table(["Microphone", "Loudness", "Balance", "Pitch"], r.rows.map((d) => [d.device, `${fixed(d.loudness_db.mean)} dB`, `${fixed(d.balance_db.mean)} dB`, `${fixed(d.pitch_hz.mean, 2)}%`]), "The same voices through different microphones"));
}

/* ------------------------------------------------------------------ patients' voices */

const GROUPS = { volunteer: "Volunteers", parkinson: "People with Parkinson's", aphasia: "People with aphasia after a stroke", control: "People without a diagnosis" };
const WITH = { parkinson: "With Parkinson's", aphasia: "With aphasia", control: "Without a diagnosis" };
const where = (r, g) => `${r.name.split("-")[1]}, ${GROUPS[g.group].toLowerCase()}`;

function agreement(r) {
  const pitch = ["Kuhu and Praat", "Kuhu and pYIN", "Praat and pYIN"], pauses = ["Kuhu and Praat", "Kuhu and Silero", "Praat and Silero"];
  const cell = (c, unit, times = 1) => (c ? `${fixed(c.median * times, 2)}${unit} (${fixed(c.p95 * times, 2)})` : "too few");
  const first = r.rows[0], quiet = first.pause_share;
  return section(r, r.evidence === "patients" ? "It agrees with research tools on Parkinson's voices" : "It agrees with the tools that researchers use", [
    `${r.about.replace(/^.*?: /, "")} Kuhu's pitch differs from Praat's by ${fixed(first.pitch_percent["Kuhu and Praat"]?.median, 2)}% in the middle case, while Praat and pYIN, two respected tools, differ from each other by ${fixed(first.pitch_percent["Praat and pYIN"]?.median, 2)}%.`,
    quiet["Praat and Silero"] ? `Tools agree less about pauses. Kuhu's share of time spent pausing is ${fixed(quiet["Kuhu and Praat"].median * 100)} points from Praat's and ${fixed(quiet["Kuhu and Silero"].median * 100)} from Silero's. Those two are ${fixed(quiet["Praat and Silero"].median * 100)} apart.` : null,
    `It takes ${r.cost_ms_per_second} ms to measure one second of speech, with nothing but numpy.`],
  r.rows.map((g) => [h("h4", {}, `${GROUPS[g.group]}: ${g.pieces} recordings, ${g.speakers} ${g.group === "volunteer" ? "sentences" : "speakers"}`),
    table(["Difference: middle case (95% are within)", ...pitch], [
      ["Pitch", ...pitch.map((k) => cell(g.pitch_percent[k], "%"))], ["Melody (semitones)", ...pitch.map((k) => cell(g.pitch_spread_st[k], ""))]], `Agreement of pitch, ${where(r, g)}`),
    table(["Difference in points", ...pauses], [["Share of time spent pausing", ...pauses.map((k) => cell(g.pause_share[k], "", 100))]], `Agreement of pauses, ${where(r, g)}`),
    h("p", { class: "small" }, `A number was given for loudness in ${percent(g.answered.loudness_db)}, melody in ${percent(g.answered.pitch_sd_st)} and pauses in ${percent(g.answered.pause_share)} of the recordings.`)]));
}

const REASONS = { unclear_voice: "a quiet voice that may have been the person's own", other_voice: "a voice that sounded like another speaker", sudden_noise: "a sudden noise", noisy: "background noise", very_noisy: "loud background noise", clipped: "an overloaded microphone", no_speech: "too little speech", too_short: "too little voice to measure", room_changed: "a changing room" };
const TITLES = { "patients-mdvr": "Parkinson's voices on a phone can be measured", "patients-bengali": "Bengali voices after a stroke: the nearest open recordings to India" };

function patients(r) {
  const known = r.rows.filter((g) => g.known_change), ill = r.rows.find((g) => g.group !== "control"), others = r.rows.find((g) => g.group === "control");
  const names = { pitch_sd_st: "Melody (semitones)", pause_share: "Share of time spent pausing", longest_pause_s: "Longest pause (s)" };
  const moved = ill.within_a_recording.reading?.loudness_db, why = Object.entries(ill.why_not)[0], set = r.name.split("-")[1];
  return section(r, TITLES[r.name] ?? r.name, [
    `${r.about.replace(/^.*?: /, "")} Here: ${ill.speakers} speakers with a diagnosis${others ? ` and ${others.speakers} without` : ""}.`,
    `A loudness number could be given in ${percent(ill.answered.loudness_db)} of the pieces${others ? `, against ${percent(others.answered.loudness_db)} from the others` : ""}, and a pause number in ${percent(ill.answered.pause_share)}.${why ? ` The most common warning was ${REASONS[why[0]] || why[0]}.` : ""} In added noise, a known change of 6 dB came out wrong without a warning in ${percent(ill.known_change?.wrong_unwarned, 1)} of cases.`,
    moved ? `While someone reads one text aloud, loudness moves by ${fixed(moved.middle)} dB (standard deviation, middle person) from one 14-second piece to the next. Part of that comes from different words, which Kuhu avoids by using the same text every day.` : null],
  known.length ? [h("h4", {}, "A known change of 6 dB, in added noise"), sharesKey(), known.map((g) => shares(WITH[g.group], [["right", g.known_change.right, "main"], ["refused", g.known_change.refused, "quiet"], ["wrong without a warning", g.known_change.wrong_unwarned, "wrong"]]))] : null,
  h("h4", {}, "How often a number could be given"), table(["Pieces", "Loudness", "Melody", "Pauses"], r.rows.map((g) => [`${WITH[g.group]}: ${g.pieces}`, ...["loudness_db", "pitch_sd_st", "pause_share"].map((m) => percent(g.answered[m]))]), `Share of pieces with a number, ${set}`),
  r.pieces_as_days?.length ? [h("h4", {}, "The change rule on real, uneven voices"),
    h("p", { class: "small" }, "The 14-second pieces of one long recording are given to the rule as if they were days. Only a few recordings are long enough, and the rule was changed after an earlier look at this set, so this is no independent test. That one is with the volunteers below."),
    table(["Later pieces", "Measure", "Called a change"], r.pieces_as_days.map((d) => [d.true_change_db ? `${d.true_change_db} dB louder, by computer` : "Left as they were", d.measure === "loudness_db" ? "Loudness" : names[d.measure], `${d.said_changed} of ${d.recordings}`]), `Change rule on pieces of recordings, ${set}`)] : null,
  r.differences.length ? more("Differences between the groups, for the reader only", h("p", { class: "small" }, "These show whether the measures respond to what is known about such voices. They are not a test for an illness, and Kuhu does not use them."),
    table(["Measure", "Task", "With a diagnosis", "Without", "Chance that the first is higher (95% interval)"], r.differences.map((d) => [names[d.measure], d.task, fixed(d.patient_median, 2), fixed(d.control_median, 2), `${percent(d.patient_above_control)} (${percent(d.interval_95[0])} to ${percent(d.interval_95[1])})`]), `Group differences, ${set}`)) : null);
}

function conventional(r) {
  const tools = ["Kuhu", "Plain RMS", "Praat mean intensity", "Praat 90th percentile"], cases = [...new Set(r.rows.map((w) => w.case))];
  const of = (what, tool) => r.rows.find((w) => w.case === what && w.tool === tool), pauses = "pauses twice as long", most = Math.max(...r.rows.map((w) => w.p95_error_db));
  return section(r, "Longer pauses do not make it think that a voice got weaker", [
    `People with Parkinson's may pause longer on one day than on another. The average level of a recording, which most tools report, then falls although the voice is the same: by up to ${fixed(of(pauses, "Plain RMS").p95_error_db, 2)} dB in 95% of recordings when pauses were made twice as long. Kuhu listens only while someone speaks, and moved by ${fixed(of(pauses, "Kuhu").p95_error_db, 2)} dB.`,
    "For steady background sound the simple tools are as good or better, as the table shows. This comparison was added after the held-out test and is a description, not a registered test."],
  cases.slice(0, 3).map((what) => [h("h4", {}, `The voice stays the same, but: ${what}`), bars(tools.map((tool) => [tool, of(what, tool).p95_error_db, tool === "Kuhu" ? "main" : "quiet"]), most, " dB", { digits: 2 })]),
  h("p", { class: "small soft" }, "Bars: error in loudness that 95% of the recordings stay under. Shorter is better."),
  more("Every circumstance", table(["Circumstance", ...tools, "Kuhu gave no number"], cases.map((what) => [what, ...tools.map((tool) => `${fixed(of(what, tool).p95_error_db, 2)} dB`), percent(of(what, "Kuhu").refused)]), "Error that 95% of recordings stay under, for every circumstance and tool")));
}

function overload(r) {
  const at = (part, limit) => r[part].limits.find((l) => l.limit === limit), now = at("held_out", r.used), before = at("held_out", r.before);
  return section(r, `${percent(1 - now.refused_although_right / before.refused_although_right)} of the needless refusals for overload are gone`, [
    `Kuhu used to give no loudness number as soon as ${percent(r.before, 2)} of a recording touched the top of the scale. Of the overloaded recordings, ${percent(before.refused_although_right)} were refused although the number would have been right within 1 dB. With the limit at ${percent(r.used, 1)} it is ${percent(now.refused_although_right)}.`,
    `The limit was chosen on ${r.tuning.voices} voices and then tried on ${r.held_out.voices} others. There, no number that was kept was wrong by more than 1 dB; the worst was off by ${fixed(now.worst_kept_db, 2)} dB. A looser limit of 0.5% would have let one through at ${fixed(at("held_out", 0.005).worst_kept_db, 2)} dB.`],
  h("h4", {}, "Worst error among recordings that touch the top of the scale"),
  table(["Share of the sound that is cut off", "Recordings", "Middle error", "Worst error", "Loudness number"], r.rows.map((w) => [`${percent(w.from, 2)} to ${percent(w.to, w.to < 0.01 ? 2 : 0)}`, String(w.n), `${fixed(w.loudness_middle_db, 2)} dB`, `${fixed(w.loudness_worst_db, 2)} dB`, w.to <= r.used ? "kept" : "refused"]).slice(0, 9), "Errors by how much of the sound is cut off"));
}

/* ------------------------------------------------------------------ simulation and made-up sounds */

function change(r) {
  const row = (start) => r.rows.find((w) => w.shape.startsWith(start) && w.sd_db === 2), alike = [[0, row("Bell")], [0.3, row("Days resemble the day before (0.3)")], [0.6, row("Days resemble the day before (0.6)")], [0.7, row("Days resemble the day before (0.7)")]];
  const find = (sd, step) => r.found.find((f) => f.sd_db === sd && f.true_change_db === step).found, days = ["5", "7", "10", "14", "21", "24"], three = [NEW, OLD, TTEST];
  const spans = (of, xs) => three.map((n) => ({ name: RULES[n], look: LOOKS[n], points: xs.map((x) => of(n, x)) }));
  return section(r, "“Clearly higher” has to be earned, even when days resemble each other", [
    `A good day is often followed by another good day. The rule of version 0.2 did not know that, and with strongly alike days it announced a change that was not there to ${percent(alike[2][1].false_change[OLD])} of simulated people within a month. Now it is ${percent(alike[2][1].false_change[NEW])}. A t-test repeated at each visit reaches ${percent(alike[2][1].false_change[TTEST])}.`,
    `The price is time. A true step of 5 dB, with 2 dB of ordinary variation, is noticed in ${percent(find(2, 5)[NEW]["10"])} of people after 10 more check-ins and in ${percent(find(2, 5)[NEW]["21"])} after 21. A step of 3 dB takes longer than a month for most.`],
  h("h4", {}, "Told of a change that is not there, within a month"),
  lines(spans((n, [x, w]) => [x, w.false_change[n]], alike), { xs: [0, 0.3, 0.6, 0.7], ys: [0, 0.2, 0.4, 0.6, 0.8], xName: "How much a day resembles the day before (correlation)", yName: "Share of people. Lower is better", label: "False changes against the resemblance between days for three rules", yTick: (v) => percent(v) }),
  h("h4", {}, "A true step of 5 dB, noticed"),
  lines(spans((n, d) => [Number(d), find(2, 5)[n][d]], days), { xs: [5, 10, 14, 21, 24], ys: [0, 0.25, 0.5, 0.75, 1], xName: "Check-ins since the step", yName: "Share of people. Higher is better", label: "Share of true changes noticed against the number of check-ins for three rules", yTick: (v) => percent(v) }),
  more("False changes in every simulated condition", table(["Variation", ...Object.keys(r.rules)], r.rows.map((w) => [`${w.shape}, ${w.sd_db} dB`, ...Object.keys(r.rules).map((n) => percent(w.false_change[n], 1))]), "False changes")),
  more("True changes found, by size and day-to-day variation", table(["Variation", "True change", "After 10 check-ins", "After 21"], r.found.map((f) => [`${f.sd_db} dB`, `${f.true_change_db} dB`, percent(f.found[NEW]["10"]), percent(f.found[NEW]["21"])]), "True changes found by this version")),
  more("When every rule may be wrong equally often", h("p", { class: "small" }, "Each rule can be made stricter. This compares them where the worst case of false changes is about the same."),
    table(["Rule", "False changes, worst case", "5 dB missed after 21 check-ins"], r.curves.map((c) => { const best = c.points.reduce((a, b) => (Math.abs(b.false_worst - 0.07) < Math.abs(a.false_worst - 0.07) ? b : a)); return [c.rule, percent(best.false_worst, 1), percent(best.missed_after_21, 1)]; }), "Rules compared at a similar rate of false changes")),
  more("How many days to learn the usual level", table(["First days", "False change", "Real change found after 10 more", "After 21 more"], r.baselines.map((b) => [String(b.baseline_days), percent(b.false_change, 1), percent(b.found_after_10_more_days), percent(b.found_after_21_more_days)]), "Baseline sizes")),
  more("Ordinary reasons that look like progress", table(["What really happened", "Called a change", "What Kuhu does about it"], r.traps.map((t) => [t.trap, percent(t.false_change[NEW], 1), t.handled_by]), "Traps")));
}

function conversation(r) {
  const rules = [...new Set(r.cut_offs.map((c) => c.rule))], usual = r.rows.filter((w) => w.service === "usual");
  const at = (rule, pause) => r.cut_offs.find((c) => c.rule === rule && c.longest_pause_s === pause);
  const mine = rules.find((n) => n.startsWith("Kuhu")), slow = 1.8, silence = (ahead) => usual.find((w) => w.ahead === ahead && w.pause_before_the_turn_ends_s === 2.5).silence_median_s;
  return section(r, "It waits for this person, and thinks while it waits", [
    `Someone whose longest pauses last ${slow} s would be cut off in ${percent(at("1.5 s", slow).cut_off)} of their turns by a fixed wait of 1.5 s, and in ${percent(at(mine, slow).cut_off)} by Kuhu, which learns the wait from their own reading.`,
    `A longer wait would make the answer slow. So during the pause Kuhu already sends what it has, and drops the answer if the person goes on. With assumed service times that shortens the silence before an answer from ${silence(false)} s to ${silence(true)} s.`],
  lines([mine, ...rules.filter((n) => n !== mine).reverse()].map((name, i) => ({ name: name === mine ? "Kuhu, learnt from the person" : `Fixed ${name}`, look: ["one", "two", "three", "four"][i], points: r.cut_offs.filter((c) => c.rule === name).map((c) => [c.longest_pause_s, c.cut_off]) })),
    { xs: [0.5, 1, 1.5, 2, 2.5], ys: [0, 0.25, 0.5, 0.75, 1], xName: "This person's usual longest pause", yName: "Turns cut off too early", label: "Share of turns cut off for people with longer pauses", xTick: (v) => `${v} s`, yTick: (v) => percent(v) }),
  more("Silence before an answer", table(["Service", "Wait at the end", "Thinking after", "Thinking ahead"], [...new Set(r.rows.map((w) => `${w.service}|${w.pause_before_the_turn_ends_s}`))].map((key) => { const [service, wait] = key.split("|"); const some = r.rows.filter((w) => w.service === service && String(w.pause_before_the_turn_ends_s) === wait); return [service, `${wait} s`, ...[false, true].map((a) => `${some.find((w) => w.ahead === a).silence_median_s} s`)]; }), "Silence before an answer")));
}

function timing(r) {
  return section(r, "Syllables and long sounds are timed against a known truth", [
    "Every sound was made by a program, so its true speed and length are known.",
    "This test found a real fault: at slow speeds a strong puff of air on P or K was counted as a syllable of its own. It was fixed by listening only where vowels are. A puff much stronger than its vowel can still mislead it."],
  [...new Set(r.rows.map((w) => w.measure))].map((what) => [h("h4", {}, what), table(["Case", "Middle case", "95% are within", "Refused"],
    r.rows.filter((w) => w.measure === what).map((w) => [w.case, fixed(w.median, 2), fixed(w.p95, 2), percent(w.refused)]), what)]));
}

function sarvam(r) {
  return section(r, "The live service", [r.about], table(["Language", "Listening", "Thinking", "Voice", "Whole answer", "Words heard", "Answers used"],
    r.rows.map((w) => [{ en: "English", hi: "Hindi", te: "Telugu" }[w.lang], `${w.listen_s} s`, `${w.think_s} s`, `${w.speak_s} s`, `${w.answer_s} s`, w.words_heard, w.lines_kept]), "Times of the live service"));
}

const SET = { svd: "Voice clinic", svd2: "Voice clinic", emozionalmente: "Actors at home", emozionalmente2: "Actors at home", subesco: "Bengali actors", hesd: "Older speakers", avid: "Readers", mdvr: "London, phone", bengali: "After a stroke" };
const GROUP = { control: "healthy", "weak voice": "weak voice", dysarthria: "dysarthria", "voice disorder": "another disorder", parkinson: "Parkinson's" };

/** Only one person speaks, so every warning about another voice is false. */
function alone(r) {
  const moving = r.overall["new voices, changing on the way"], single = r.overall["new voices, single sentences"];
  const lost = (o, v) => o[v].another_voice_claimed + o[v].called_unclear, both = (d, v) => `${lost(d, v)} of ${d.recordings.toLocaleString("en-US")}`;
  const who = (d) => [SET[d.set], GROUP[d.group]].filter(Boolean).join(", "), rows = (seen) => r.rows.filter((d) => d.alone && d.seen_before === seen).sort((a, b) => (a.what === "one sentence") - (b.what === "one sentence"));
  const people = (seen, caption) => table(["Voices", "What they did", "Version 0.3", "Now"], rows(seen).map((d) => [who(d), d.what, ...["before", "after"].map((v) => `${d[v].people_who_lost_a_number} of ${d.people}`)]), caption);
  return section(r, "A weak moment is now hardly ever taken for somebody else", [
    `Only one person speaks in these recordings, so every warning about another voice is false and every number lost to it is lost for nothing. Where the voice changed on the way, that happened in ${both(moving, "before")} recordings with version 0.3, and in ${both(moving, "after")} now.`,
    `In single sentences it was rare and still is: ${both(single, "before")} with version 0.3, ${both(single, "after")} now.`,
    "A first replacement failed the same kind of test and was thrown away. The rule shown here, its goals and the voices were written down before any of these voices was opened."],
  h("h4", {}, "Who lost a number because their own voice was taken for somebody else's?"), h("p", { class: "small soft" }, "People whose voice changes on the way: vowels in a row at the clinic, sentences in five moods in a row for the others. Fewer is better. Dot: this test. Line: 95% interval."),
  ranges(rows(false).filter((d) => d.what !== "one sentence").flatMap((d) => ["before", "after"].map((v) => [`${who(d)}, ${VERSIONS[v]}`, { called: d[v].people_who_lost_a_number, share: d[v].people_who_lost_a_number / d.people, interval_95: d[v].lost_interval_95, of: d.people }, v === "after"])), null, "lost a number"),
  more("Every group, with single sentences", people(false, "People who lost a number to a false warning")),
  more("The voices that the rule was made on", people(true, "The same on voices used to choose the rule"), h("p", { class: "small" }, "These are no test. They are shown because the first replacement failed on them.")));
}

/** How often the partner would say "Sorry, I couldn't hear you" to somebody who could be heard. */
function talk(r) {
  const held = r.rows.filter((d) => d.held_out), sum = (get) => held.reduce((n, d) => n + get(d), 0), who = (d) => (d.group === "parkinson" ? "With Parkinson's" : "Without Parkinson's");
  return section(r, "The partner now rarely asks people to repeat what it could hear", [
    `${sum((d) => d.people)} people with and without Parkinson's talked freely on a phone, and each piece was taken for one turn of a conversation. None of the pieces is silent, so every “Sorry, I couldn't hear you” is one too many. Version 0.3 would have said it in ${sum((d) => d.before.asked_again)} of ${sum((d) => d.turns)} turns; now it is ${sum((d) => d.after.asked_again)}.`,
    "It used to ask whenever a turn was not stronger than the person's usual reading. Now it asks only when there was next to no sound, or when the voice was clearly below their usual, and never because of a doubt about the measuring."],
  h("h4", {}, "Turns that people would have had to repeat"), h("p", { class: "small soft" }, "Only voices that were never used to choose the rule. Fewer is better."),
  bars(held.flatMap((d) => ["before", "after"].map((v) => [`${who(d)}, ${VERSIONS[v]}`, (100 * d[v].asked_again) / d.turns, v === "after" ? "main" : "quiet"])), 100, "%", { digits: 0 }),
  more("In numbers, and for the voices the rule was made on", table(["Who", "Turns", "Version 0.3", "Now"], r.rows.map((d) => [`${who(d)}, ${d.held_out ? "new voices" : "voices the rule was made on"}`, String(d.turns), String(d.before.asked_again), String(d.after.asked_again)]), "Turns that would have to be repeated")));
}

/* -------------------------------------------------------------------------- page */

// nearest to a patient first
const CHAPTERS = [
  ["patients", [["patients-mdvr", patients], ["patients-bengali", patients], ["alone", alone], ["talk", talk], ["conventional", conventional], ["agreement-mdvr", agreement], ["overload", overload]]],
  ["volunteers", [["heldout", heldout], ["voices", voices], ["browser", browser], ["noise", noise], ["days", days], ["distance", distance], ["devices", devices], ["agreement-fleurs", agreement]]],
  ["synthetic", [["timing", timing]]],
  ["simulated", [["change", change], ["conversation", conversation]]],
  ["service", [["sarvam", sarvam]]],
];

function chapter({ name, sections }) {
  const k = KINDS[name];
  return h("section", { class: "chapter", id: name }, h("header", {}, h("div", {}, h("h2", {}, k.title)), h("dl", {}, h("div", {}, h("dt", {}, "Can show"), h("dd", {}, k.can)), h("div", {}, h("dt", {}, "Cannot show"), h("dd", {}, k.not)))), sections);
}

const opening = (words, all) => h("header", { class: "opening" }, bar(["Try to fool it", "/demo/"], ["Practise", "/"]), h("div", { class: "words" }, h("h1", {}, "How far the proof reaches"), words), shore(all));

function page(found) {
  const chapters = CHAPTERS.map(([name, sections]) => ({ name, sections: sections.filter(([n]) => found[n]).map(([n, draw]) => draw(found[n])) })).filter((c) => c.sections.length);
  const all = chapters.reduce((n, c) => n + c.sections.length, 0);
  return [
    opening(h("p", { class: "lead" }, "Kuhu's measuring has been tested on made-up sounds, on healthy volunteers and on recordings of people with Parkinson's. Whether practising with it helps anyone has not been tested at all."), all),
    overview(chapters, all), people(), against(found), chapters.map(chapter),
    found.sarvam ? null : h("section", { class: "chapter" }, h("header", {}, h("div", {}, kind("open", "not tested"), h("h2", {}, "Real phones, and Sarvam's live service")),
      h("p", {}, "Neither could be reached from the machine that ran these tests. The phone check runs on any phone, and ", h("code", {}, "scripts/check_sarvam.py"), " times the live service with your own key and adds its result to this page."))),
    h("section", { class: "chapter" }, h("header", {}, h("div", {}, h("h2", {}, "Run it yourself")), h("p", {}, "Every number above comes from a script in the folder bench. The recordings are downloaded from their publishers and are not part of Kuhu. Results that rest on recordings for academic use only are left out of this page.")),
      h("pre", { tabindex: "0" }, "pip install -r requirements-bench.txt\npython -m bench.fetch fleurs noise mdvr avid ucla bengali svd svd2 emozionalmente emozionalmente2 subesco hesd\npython -m bench.run_all")),
    h("footer", {}, h("h2", {}, "See for yourself"), h("div", { class: "lines" }, link("ear", "Try to fool it", "/demo/"), link("phone", "Check this phone", "/check/"), link("voice", "Practise", "/"), link("image", "Photographs and licences", "/credits/"))),
  ];
}

/** Rather nothing than a part of the results that someone could take for all of them. */
const dropped = () => opening(h("div", { class: "stack" }, h("p", { class: "lead" }, "The results could not be fetched. The connection may have dropped."), h("div", {}, pill("Try again", () => location.reload(), "main"))), 0);

/** null: this file does not exist.  An answer that never came, or a server in trouble, is an error. */
async function get(name) {
  const answer = await fetch(`results/${name}.json`);
  if (answer.status >= 500) throw new Error(name);
  return answer.ok ? answer.json() : null;
}
async function results() {
  const names = await get("index");
  const files = await Promise.all(names.map(get));
  return Object.fromEntries(names.map((name, i) => [name, files[i]]));
}

applyEase();
const found = await results().catch(() => null);
document.getElementById("app").replaceChildren(h("div", { class: "tale evidence" }, found ? page(found) : dropped()));
document.documentElement.dataset.ready = "1";
if (location.hash) document.getElementById(location.hash.slice(1))?.scrollIntoView();
