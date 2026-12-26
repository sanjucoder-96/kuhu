// One practice visit: comfort check, daily measure, exercises, a conversation, comfort check.
import { attempt, call, ease, state, t } from "./api.js";
import { diagnostics } from "./diagnostics.js";
import { choice, h, icon, pill, show, tell, whenSized } from "./dom.js";
import { dock } from "./dock.js";
import { message, reach } from "./message.js";
import { stayAwake } from "./mic.js";
import { pitchReader } from "./pitch.js";
import { fetchAhead, leafCount, scene, stage } from "./scene.js";
import { hush, speak, unlock } from "./sound.js";
import { capture } from "./take.js";
import { chooseScene } from "./talk.js";
import { step as way } from "./way.js";

const QUIET = { hold: 1.2, train: 1.5, reading: 3 }; // seconds of silence that end a recording

/** A question with large answers. */
function ask(question, answers, { kind = "arch", note, skip } = {}) {
  return new Promise((done) => show(stage({ kind, look: "asking" }, h("h1", {}, question), note,
    h("div", { class: "choices" }, answers.map(([value, text, look]) => choice(text, () => done(value), {}, look && icon(look)))),
    skip ? pill(skip, () => done(null), "plain") : null)));
}
const comfort = (question, options) => ask(question, ["fine", "tired", "pain"].map((k) => [k, t(k), k]), options);

const urgent = () => h("p", { class: "urgent small" }, icon("warn"), h("span", {}, t("urgent")));

export async function startVisit(home, resume = null) {
  unlock(); // inside the tap that got us here
  // the phone's own "Back" leaves the visit as it is, and the first page offers to go on with it
  const run = { usual: {}, stopped: false, left: false, stop: null };
  run.away = () => {
    run.left = true;
    run.stop?.();
    attempt(home);
  };
  way(1, run.away);
  const homeward = { text: t("home"), act: () => attempt(home), look: "next" };
  fetchAhead(["listen", "loudness", "articulation", "pitch", "pacing", "conversation"]); // while the first questions are answered
  let visit;
  try {
    if (resume) visit = await reach(() => call("POST", `/api/visits/${resume}/resume`));
    else {
      const before = await comfort(t("how_throat"), { note: urgent() });
      if (before === "pain") return message(t("rest_today"), homeward, { note: urgent() });
      const medicine = await ask(t("medicine"), ["under2", "2to4", "over4", "none"].map((k) => [k, t(k)]), { kind: "shade", note: h("p", { class: "soft" }, t("medicine_why")), skip: t("skip") });
      visit = await reach(() => call("POST", "/api/visits", { comfort: before, medicine }));
    }
  } catch (error) {
    if (["enough_today", "rest_today"].includes(error.code)) return message(t(error.code), homeward, { note: urgent() });
    await attempt(home);
    return tell(state.words[error.code] || t("offline"));
  }

  if (run.left) return;

  const letSleep = stayAwake();
  Object.assign(run, { visit, total: visit.steps.length + (visit.scenes.length ? 1 : 0) });
  try {
    let strong = 0;
    for (const [index, step] of visit.steps.entries()) {
      // Every second strong-voice try is judged by ear first: not on the very first visit, and
      // not hands-free, where nobody could tap the answer.
      const hidden = step.kind === "loudness" && !visit.first && !ease.hands_free && strong++ % 2 === 1;
      if (visit.done.includes(step.id)) continue;
      await practise(run, step, index, hidden);
      if (run.stopped) break;
    }
    if (!run.stopped && visit.scenes.length) await chooseScene(run);
  } finally {
    letSleep();
    hush();
  }
  if (run.left) return;
  const after = await comfort(t("how_now"), { kind: "dawn" });
  const sum = await attempt(() => reach(() => call("POST", `/api/visits/${visit.id}/finish`, { comfort: after }, { tries: 3 })));
  if (run.left) return;
  if (!sum) return attempt(home);
  const care = after === "pain" ? "rest_today" : after === "tired" ? "rest_after" : null;
  return message(t("well_done"), homeward, {
    kind: "blossom", days: sum.days, more: h("p", {}, sum.met ? t("sum_met", { n: sum.met, of: sum.judged }) : t("sum_none")),
    note: [leafCount(sum.days), care && h("p", { class: "warn" }, icon("note"), h("span", {}, t(care)))],
  });
}

/** Text with " / ": every phrase on a line of its own with a leaf at its end, which turns green as the pause is heard. */
function phrase(text) {
  const parts = text.split(" / ");
  if (parts.length === 1) return { nodes: [text], marks: [] };
  const marks = parts.slice(1).map(() => h("span", { class: "breath", role: "img", "aria-label": "," }, icon("leaf")));
  const nodes = parts.flatMap((part, i) => {
    if (!marks[i]) return [h("span", { class: "group" }, part)];
    const last = part.lastIndexOf(" ") + 1; // the leaf never stands on a line without a word
    return [h("span", { class: "group" }, part.slice(0, last), h("span", { class: "tail" }, part.slice(last), marks[i])), " "];
  });
  return { nodes, marks };
}

/** A phrase stays on its line: before one breaks, all letters shrink, at the most to about the size of the reading text. */
function keepWhole(words) {
  const groups = [...words.querySelectorAll(".group")];
  if (!groups.length) return;
  const fit = () => {
    words.style.setProperty("--fit", 1);
    words.classList.add("measured");
    const room = words.clientWidth;
    const widest = Math.max(...groups.map((g) => g.scrollWidth));
    words.classList.remove("measured");
    words.style.setProperty("--fit", widest > room ? Math.max(0.72, (room - 2) / widest).toFixed(3) : 1);
  };
  fit();
  whenSized(words, fit);
}

/** Counts real pauses inside the phrase while the person speaks. */
function pauseCounter(marks, heard) {
  let silent = 0;
  let spoken = 0;
  let next = 0;
  return (voice, seconds) => {
    if (voice) {
      spoken += seconds;
      if (silent > 0.25 && spoken > 0.4 && next < marks.length) { marks[next++].classList.add("taken"); heard(); }
      silent = 0;
    } else silent += seconds;
  };
}

/** How far the visit has come, where that can be said, and the way out.  Both stand on the photograph. */
export const overScene = (tag, leave, part) => [
  part === undefined ? null : ((way) => { way.style.setProperty("transform", `scaleX(${part.toFixed(3)})`); return way; })(h("i", { class: "way", "aria-hidden": "true" })),
  h("div", { class: "over-scene" }, tag ? h("span", { class: "tag" }, tag) : null, h("button", { type: "button", class: "end-visit", onclick: leave }, t("end_visit"))),
];

function practise(run, step, index, hidden) {
  return new Promise((done) => {
    const { limits } = run.visit;
    const usual = run.usual.loudness_db;
    const target = step.kind === "loudness" && usual != null ? { usual, gain: limits.gain_db, ceiling: limits.ceiling_db } : null;
    const mist = hidden && Boolean(target);
    const view = scene({ kind: step.check ? "listen" : step.kind, target, hidden: mist });
    const range = target && !mist ? { low: usual - 14, high: usual + limits.ceiling_db + 3, from: usual + limits.gain_db - 1, to: usual + limits.ceiling_db } : null;
    const task = mist ? "do_hidden" : step.kind === "loudness" && !target ? "do_first" : `do_${step.kind}`;
    const { nodes, marks } = phrase(step.text);
    const words = h("p", { id: "say", class: `say ${step.kind === "reading" || step.text.length > 70 ? "long" : ""}`, lang: state.lang }, nodes);
    const line = h("p", { class: "live-line", role: "status" });
    const result = h("div", { role: "status" });
    const bar = dock(line);
    let stopper = null;
    let over = false;
    let missed = 0;

    const gone = () => over;
    const leave = () => {
      over = true;
      run.stopped = true;
      stopper?.abort();
      hush();
      done();
    };
    run.stop = leave;
    const next = () => {
      over = true;
      hush();
      done();
    };
    const hear = { text: t("hear_it"), act: () => speak(step.text.replaceAll(" / ", ", ")), look: "sound" };
    const again = { text: t("again"), act: () => go(), look: "again" };
    const onward = { text: t("next"), act: next, look: "next" };
    const mine = { text: t("speak"), act: () => go(), look: "speak", about: "say" };

    async function ready() {
      bar.offer(mine, hear);
      if (!ease.hands_free) return;
      const heard = (await speak(t(task), { quiet: true })) !== false && (await speak(step.text.replaceAll(" / ", ", "), { quiet: true })) !== false;
      if (!over && !stopper && heard) go();
    }

    async function go() {
      stopper = new AbortController();
      result.replaceChildren();
      page.classList.remove("judged");
      marks.forEach((m) => m.classList.remove("taken"));
      view.clear();
      const read = step.kind === "pitch" ? pitchReader() : null;
      const count = pauseCounter(marks, () => view.breath());
      let before = 0;
      const answer = await capture(`/api/visits/${run.visit.id}/recordings?step=${step.id}`, { dock: bar, line, words, gone }, {
        quietSeconds: QUIET[step.kind] ?? 3, range, stopper,
        onLevel: (level, voice, strength) => {
          const now = performance.now();
          count(voice, before ? (now - before) / 1000 : 0);
          before = now;
          const said = view.voice(level, voice, strength);
          line.classList.add("on");
          line.classList.toggle("over", said === "over");
          return said;
        },
        onBlock: read && ((block, rate, now) => view.note(read(block, rate), now)),
      });
      stopper = null;
      line.classList.remove("on", "over");
      view.quiet();
      if (over) return;
      if (!answer) {
        bar.offer(mine, hear); // the person decides, also hands-free
        return;
      }
      if (answer.enough) {
        result.replaceChildren(h("div", { class: "result plain" }, h("strong", {}, t("enough_tries"))));
        return bar.offer(onward);
      }
      if (answer.usual) run.usual = answer.usual;
      if (mist && answer.felt_truth) {
        const felt = await askFelt();
        if (over) return;
        await attempt(() => call("PUT", `/api/recordings/${answer.id}/felt`, { felt }, { tries: 3 }));
        view.reveal(answer.above_usual_db);
        return verdict(answer, t(felt === answer.felt_truth ? "felt_match" : "felt_miss", { truth: t(`felt${answer.felt_truth}`) }));
      }
      if (step.kind === "loudness") view.reveal(answer.above_usual_db);
      if (["not_measured", "again"].includes(answer.feedback)) view.unsure();
      return verdict(answer);
    }

    function askFelt() {
      bar.empty();
      return new Promise((felt) => {
        const question = h("h2", { tabindex: "-1" }, t("felt_q"));
        page.classList.add("judged");
        result.replaceChildren(h("div", { class: "stack" }, question, h("div", { class: "choices" }, [1, 2, 3, 4].map((n) => choice(t(`felt${n}`), () => felt(n))))));
        question.focus();
        question.scrollIntoView({ block: "start" });
      });
    }

    function verdict(answer, extra) {
      const retry = answer.feedback === "again";
      const kind = answer.met === true ? "good" : answer.met === false || retry ? "" : "plain";
      result.replaceChildren(h("div", { class: `result ${kind}` }, icon(retry ? "ear" : kind === "good" ? "leaf" : kind ? "check" : "again"),
        h("strong", {}, t(`f_${answer.feedback}`)), extra ? h("p", {}, extra) : null,
        answer.caught ? h("p", {}, t("caught", { n: answer.caught.words, of: answer.caught.of })) : null,
        answer.problems.map((p) => h("p", { class: "small soft" }, t(`w_${p}`)))), ...[diagnostics(answer)].filter(Boolean));
      page.classList.add("judged");
      result.firstChild.scrollIntoView({ block: "nearest" });
      // The daily measure is repeated only when something went wrong: picking the best of three
      // would make every day look better than it was.
      const mayRepeat = answer.more_tries > 0 && (!step.check || answer.problems.length > 0);
      const [first, second] = retry && mayRepeat ? [again, onward] : [onward, mayRepeat ? again : null];
      const last = index === run.visit.steps.length - 1;
      const said = ease.hands_free ? speak(t(`f_${answer.feedback}`), { quiet: true }) : null;
      if (retry) missed += 1;
      const then = async () => {
        await said;
        if (!over && ease.hands_free && !stopper) (retry && mayRepeat && missed < 2 ? go : next)();
      };
      if (step.check || (last && !run.visit.scenes.length)) {
        bar.offer(first, second);
        if (said) said.then(() => setTimeout(then, 1200));
      } else bar.rest(limits.rest_s, first, second, then);
    }

    const page = stage({ view, bar, look: step.kind === "reading" ? "reads" : "", over: overScene(t("step_of", { n: index + 1, of: run.total }).replaceAll(" ", "\u00a0"), leave, (index + 1) / run.total) },
      h("p", { class: "kind" }, step.check ? t("check_in") : t(`p_${step.kind}`)),
      h("h1", { class: "task" }, step.cue ? `${t(task)} ${step.cue}` : t(task)),
      words,
      step.check && index === 0 ? h("p", { class: "small soft" }, `${t("check_why")} ${t("phone_place")}`) : null,
      result);
    show(page);
    keepWhole(words);
    ready();
  });
}
