// The practice conversation across the lane.
//
// Taking turns: the person may answer while the partner is still speaking (the voice stops at
// once); their own pauses decide how long the app waits; and during a pause it already sends
// what it has, so the answer is usually ready when the turn is really over.
import { attempt, call, ease, t } from "./api.js";
import { choice, h, pill, show } from "./dom.js";
import { dock } from "./dock.js";
import { scene } from "./scene.js";
import { hush, speak } from "./sound.js";
import { capture } from "./take.js";

export function chooseScene(run) {
  return new Promise((done) => show(h("div", { class: "stage asking" }, scene({ mode: "talk", dawn: 0.85 }).node,
    h("div", { class: "sheet" }, h("h1", {}, t("choose_scene")), h("p", { class: "soft" }, t("scene_note")),
      h("div", { class: "choices" }, run.visit.scenes.map((s) => choice(s.title, () => talk(run, s).then((said) => (said ? done() : chooseScene(run).then(done)))))),
      pill(t("no_scene"), done, "plain")))));
}

/** Returns false when the conversation could not start. */
async function talk(run, topic) {
  const path = `/api/visits/${run.visit.id}/talk/${topic.id}`;
  const opening = await attempt(() => call("POST", path));
  if (!opening) return false;
  const { gain_db: gain, ceiling_db: ceiling } = run.visit.limits;
  const usual = run.usual.loudness_db;
  await new Promise((done) => {
    const view = scene({ mode: "talk", dawn: 0.9 });
    const said = h("div", { class: "said" });
    const line = h("p", { class: "live-line", role: "status" });
    const how = h("p", { class: "small soft" });
    const bar = dock();
    let stopper = null;
    let over = false;
    let now = opening;

    const leave = () => {
      over = true;
      stopper?.abort();
      hush();
      done();
    };

    async function partner(turn) {
      now = turn;
      said.append(h("p", {}, turn.say));
      while (said.children.length > 2) said.firstChild.remove();
      if (turn.finished) bar.offer({ text: t("finish"), act: leave, look: "next" });
      else offer();
      how.textContent = t(turn.live ? "live" : "scripted");
      line.textContent = !turn.finished && turn.hint ? t("idea", { hint: turn.hint }) : "";
      view.partner(true);
      const heard = await speak(turn.say, { quiet: true });
      view.partner(false);
      if (over || !heard || !ease.hands_free || stopper) return;
      if (turn.finished) setTimeout(() => over || leave(), 2500);
      else answer();
    }

    const offer = () => bar.offer({ text: t("speak"), act: answer, look: "speak" }, { text: t("hear_it"), act: () => speak(now.say), look: "sound" });

    async function answer() {
      if (stopper) return;
      stopper = new AbortController();
      const patience = now.patience ?? 2.5;
      const turn = await capture(`${path}/turn?turn=${now.turn}`, { dock: bar, line, gone: () => over }, {
        quietSeconds: patience, pauseAfter: Math.max(0.7, patience * 0.4), maxSeconds: 28, stopper, busy: "partner_thinks",
        range: usual == null ? null : { low: usual - 14, high: usual + ceiling + 3, from: usual + gain * 0.5 - 1, to: usual + ceiling },
        onLevel: (level, voice, strength) => { view.voice(level, voice, strength); return usual != null && strength > usual + ceiling ? "over" : null; },
        onPause: opening.ahead ? (makeWav) => call("POST", `${path}/ahead?turn=${now.turn}`, makeWav()).catch(() => {}) : undefined,
      });
      stopper = null;
      view.quiet();
      if (over) return;
      if (!turn) return offer();
      if (turn.alarm) await alarm(turn.alarm, stage);
      partner(turn);
    }

    const stage = h("div", { class: "stage" },
      h("div", { class: "scene-box" }, view.node, h("div", { class: "over-sky" }, h("span", { class: "tag" }, topic.title), h("button", { type: "button", class: "leave", onclick: leave }, t("end_visit")))),
      h("div", { class: "sheet" }, h("h1", { class: "hide" }, topic.title), h("div", { role: "log" }, said), line, how), bar.node);
    show(stage);
    partner(opening);
  });
  return true;
}

/** Something the person said sounded like a real emergency or real distress. */
function alarm(kind, back) {
  hush();
  return new Promise((done) => {
    const go = () => { show(back); done(); };
    const link = (number) => h("a", { class: "capsule danger", href: `tel:${number}` }, h("span", {}, t("call", { n: number })));
    show(h("div", { class: "page", role: "alertdialog", "aria-labelledby": "alarm" }, h("h1", { id: "alarm" }, t(`a_${kind}`)), h("p", {}, t(`a_${kind}_why`)),
      kind === "distress" ? link("14416") : null, link("112"), pill(t("carry_on"), go, "wide")));
  });
}
