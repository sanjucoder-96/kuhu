// One practice visit: comfort check, daily measure, exercises, a conversation, comfort check.
import { attempt, call, ease, state, t } from "./api.js";
import { choice, h, icon, show, tell } from "./dom.js";
import { dock } from "./dock.js";
import { stayAwake } from "./mic.js";
import { pitchReader } from "./pitch.js";
import { scene } from "./scene.js";
import { hush, speak, unlock } from "./sound.js";
import { capture } from "./take.js";
import { chooseScene } from "./talk.js";

const QUIET = { hold: 1.2, train: 1.5, reading: 3 }; // seconds of silence that end a recording

/** A question with large answers and a picture of the bird. */
function ask(question, answers, { dawn = 0, note, skip } = {}) {
  return new Promise((done) => {
    const foot = skip ? h("button", { type: "button", class: "pill plain", onclick: () => done(null) }, skip) : null;
    show(h("div", { class: "stage asking" }, scene({ mode: "listen", dawn }).node,
      h("div", { class: "sheet" }, h("h1", {}, question), note, h("div", { class: "choices" }, answers.map(([value, text, look]) => choice(text, () => done(value), {}, look && icon(look)))), foot)));
  });
}
const comfort = (question, options) => ask(question, ["fine", "tired", "pain"].map((k) => [k, t(k), k]), options);

function message(text, home, { note, dawn = 1, pose = "asleep", days, more } = {}) {
  const bar = dock();
  bar.offer({ text: t("home"), act: () => attempt(home), look: "next" });
  show(h("div", { class: "stage" }, scene({ mode: "listen", dawn, pose, days }).node, h("div", { class: "sheet" }, h("h1", {}, text), more, note), bar.node));
}
const urgent = () => h("p", { class: "urgent small" }, t("urgent"));

export async function startVisit(home, resume = null) {
  unlock(); // inside the tap that got us here
  let visit;
  try {
    if (resume) visit = await call("POST", `/api/visits/${resume}/resume`);
    else {
      const before = await comfort(t("how_throat"), { note: urgent() });
      if (before === "pain") return message(t("rest_today"), home, { note: urgent(), dawn: 0.2 });
      const medicine = await ask(t("medicine"), ["under2", "2to4", "over4", "none"].map((k) => [k, t(k)]), { note: h("p", { class: "soft" }, t("medicine_why")), skip: t("skip") });
      visit = await call("POST", "/api/visits", { comfort: before, medicine });
    }
  } catch (error) {
    if (["enough_today", "rest_today"].includes(error.code)) return message(t(error.code), home, { note: urgent(), dawn: 0.2 });
    await attempt(home);
    return tell(state.words[error.code] || t("offline"));
  }

  const letSleep = stayAwake();
  const run = { visit, usual: {}, stopped: false, total: visit.steps.length + (visit.scenes.length ? 1 : 0) };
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
  const after = await comfort(t("how_now"), { dawn: 0.95 });
  const sum = await attempt(() => call("POST", `/api/visits/${visit.id}/finish`, { comfort: after }, { tries: 3 }));
  if (!sum) return attempt(home);
  const care = after === "pain" ? "rest_today" : after === "tired" ? "rest_after" : null;
  return message(t("well_done"), home, {
    days: sum.days, pose: "rest", more: h("p", {}, sum.met ? t("sum_met", { n: sum.met, of: sum.judged }) : t("sum_none")),
    note: [h("p", { class: "leaf-count" }, icon("leaf"), h("b", {}, String(sum.days)), h("span", { class: "soft" }, t("leaf_days"))), care && h("p", { class: "warn" }, t(care))],
  });
}

const BREATH = "M2 9C6 3 10 3 14 8S22 13 26 6";
/** Text with " / " shown as breath marks that fill in as the pauses are heard. */
function phrase(text) {
  const marks = [];
  const nodes = text.split(" / ").flatMap((part, i) => {
    if (!i) return [part];
    const mark = h("span", { class: "breath", role: "img", "aria-label": "," }, h("svg", { viewBox: "0 0 28 14" }, h("path", { d: BREATH })));
    marks.push(mark);
    return [" ", mark, " ", part];
  });
  return { nodes, marks };
}

/** Counts real pauses inside the phrase while the person speaks. */
function pauseCounter(marks) {
  let silent = 0;
  let spoken = 0;
  let next = 0;
  return (voice, seconds) => {
    if (voice) {
      spoken += seconds;
      if (silent > 0.25 && spoken > 0.4 && next < marks.length) marks[next++].classList.add("taken");
      silent = 0;
    } else silent += seconds;
  };
}

function practise(run, step, index, hidden) {
  return new Promise((done) => {
    const { limits } = run.visit;
    const usual = run.usual.loudness_db;
    const target = step.kind === "loudness" && usual != null ? { usual, gain: limits.gain_db, ceiling: limits.ceiling_db } : null;
    const mist = hidden && Boolean(target);
    const mode = step.check ? "listen" : step.kind === "pitch" ? "tune" : "lane";
    const view = scene({ mode, target, hidden: mist, dawn: index / run.total });
    const range = target && !mist ? { low: usual - 14, high: usual + limits.ceiling_db + 3, from: usual + limits.gain_db - 1, to: usual + limits.ceiling_db } : null;
    const task = mist ? "do_hidden" : step.kind === "loudness" && !target ? "do_first" : `do_${step.kind}`;
    const { nodes, marks } = phrase(step.text);
    const line = h("p", { class: "live-line", role: "status" });
    const result = h("div", { role: "status" });
    const bar = dock();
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
    const next = () => {
      over = true;
      hush();
      done();
    };
    const hear = { text: t("hear_it"), act: () => speak(step.text.replaceAll(" / ", ", ")), look: "sound" };
    const again = { text: t("again"), act: () => go(), look: "again" };
    const onward = { text: t("next"), act: next, look: "next" };

    async function ready() {
      bar.offer({ text: t("speak"), act: () => go(), look: "speak" }, hear);
      if (!ease.hands_free) return;
      const heard = (await speak(t(task), { quiet: true })) !== false && (await speak(step.text.replaceAll(" / ", ", "), { quiet: true })) !== false;
      if (!over && !stopper && heard) go();
    }

    async function go() {
      stopper = new AbortController();
      result.replaceChildren();
      stage.classList.remove("judged");
      marks.forEach((m) => m.classList.remove("taken"));
      view.clear();
      const read = mode === "tune" ? pitchReader() : null;
      const count = pauseCounter(marks);
      let before = 0;
      const answer = await capture(`/api/visits/${run.visit.id}/recordings?step=${step.id}`, { dock: bar, line, gone }, {
        quietSeconds: QUIET[step.kind] ?? 3, range, stopper,
        onLevel: (level, voice, strength) => {
          const now = performance.now();
          count(voice, before ? (now - before) / 1000 : 0);
          before = now;
          return view.voice(level, voice, strength);
        },
        onBlock: read && ((block, rate, now) => view.note(read(block, rate), now)),
      });
      stopper = null;
      view.quiet();
      if (over) return;
      if (!answer) {
        bar.offer({ text: t("speak"), act: () => go(), look: "speak" }, hear); // the person decides, also hands-free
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
      return verdict(answer);
    }

    function askFelt() {
      bar.empty();
      return new Promise((felt) => {
        const question = h("h2", { tabindex: "-1" }, t("felt_q"));
        stage.classList.add("judged");
        result.replaceChildren(h("div", { class: "stack" }, question, h("div", { class: "choices" }, [1, 2, 3, 4].map((n) => choice(t(`felt${n}`), () => felt(n))))));
        question.focus();
        question.scrollIntoView({ block: "start" });
      });
    }

    function verdict(answer, extra) {
      const retry = answer.feedback === "again";
      const kind = answer.met === true ? "good" : answer.met === false || retry ? "" : "plain";
      result.replaceChildren(h("div", { class: `result ${kind}` },
        h("strong", {}, t(`f_${answer.feedback}`)), extra ? h("p", {}, extra) : null,
        answer.caught ? h("p", {}, t("caught", { n: answer.caught.words, of: answer.caught.of })) : null,
        answer.problems.map((p) => h("p", { class: "small" }, t(`w_${p}`)))));
      stage.classList.add("judged");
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

    const stage = h("div", { class: `stage ${step.kind === "reading" ? "reads" : ""}` },
      h("div", { class: "scene-box" }, view.node,
        h("div", { class: "over-sky" }, h("span", { class: "tag" }, t("step_of", { n: index + 1, of: run.total })), h("button", { type: "button", class: "leave", onclick: leave }, t("end_visit")))),
      h("div", { class: "sheet" },
        h("p", { class: "kind" }, step.check ? t("check_in") : t(`p_${step.kind}`)),
        h("h1", { class: "task" }, step.cue ? `${t(task)} ${step.cue}` : t(task)),
        h("p", { class: `say ${step.kind === "reading" || step.text.length > 70 ? "long" : ""}`, lang: state.lang }, nodes),
        step.check && index === 0 ? h("p", { class: "small soft" }, `${t("check_why")} ${t("phone_place")}`) : null,
        line, result),
      bar.node);
    show(stage);
    ready();
  });
}
