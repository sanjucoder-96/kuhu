// Start-up, signing in, and the pages a person moves between.
import { applyEase, attempt, call, setLang, state, t } from "./api.js";
import { field, h, icon, pill, show, tell, tick, wordmark } from "./dom.js";
import { dock } from "./dock.js";
import { flags, landing } from "./landing.js";
import { reach } from "./message.js";
import { progressPage } from "./progress.js";
import { garland, leafCount, stage } from "./scene.js";
import { settingsPage } from "./settings.js";
import { hush } from "./sound.js";
import { therapistHome } from "./therapist.js";
import { steadyTaps } from "./touch.js";
import { startVisit } from "./visit.js";
import { stay, step, steps } from "./way.js";

const goHome = () => attempt(home);
function welcome() {
  landing({ again: welcome, practise: () => join("person"), signIn, therapist: () => join("therapist") });
  step();
}

/** A form beside a photograph. */
function form(kind, onsubmit, ...words) {
  show(h("form", { onsubmit: (e) => { e.preventDefault(); onsubmit(); } }, stage({ kind, look: "forms" }, ...words)));
  step(1, welcome);
}
const submit = (text) => h("button", { class: "capsule" }, h("span", {}, text), icon("next"));

function signIn() {
  const key = h("input", { type: "text", autocomplete: "off", autocapitalize: "none", spellcheck: "false" });
  const open = async () => {
    try {
      await call("POST", "/api/session", { key: key.value.trim() });
    } catch (error) {
      return tell(error.status === 401 || error.status === 422 ? t("bad_key") : state.words[error.code] || t("offline"));
    }
    return attempt(start);
  };
  form("dawn", open, h("h1", {}, t("key_label")), field(h("span", { class: "hide" }, t("key_label")), key), submit(t("open")), pill(t("back"), welcome, "plain"));
}

function join(role) {
  const person = role === "person";
  const name = h("input", { type: "text", maxlength: 60, autocomplete: "given-name" });
  const code = h("input", { type: "text", maxlength: 40, autocomplete: "off", autocapitalize: "characters", spellcheck: "false" });
  const agree = h("input", { type: "checkbox" });
  const send = h("input", { type: "checkbox" });
  const go = () => attempt(async () => {
    if (!name.value.trim() || !agree.checked) return tell(t("must_agree"));
    let made;
    try {
      made = await call("POST", "/api/accounts", {
        role, name: name.value, lang: state.lang, agree: true, send_audio: send.checked, utc_offset: -new Date().getTimezoneOffset(), code: person ? "" : code.value,
      });
    } catch (error) {
      if (error.code !== "wrong_code") throw error;
      return tell("That code did not match. Leave it empty to look around with simulated people.");
    }
    return newKey(made.key, start);
  });
  form(person ? "mango" : "leaves", go,
    h("h1", {}, person ? t("about_you") : "For therapists"),
    h("p", { class: "soft" }, person ? t("not_medical") : "A prototype, not a medical device. No speech therapist has reviewed its default limits and exercises yet."),
    field(person ? t("your_name") : "Your name, as people will see it", name),
    person ? null : field("Code from whoever runs this Kuhu. Leave it empty to look around with simulated people only.", code),
    h("div", { class: "ticks" }, tick(person ? t("agree_store") : "I will open the records only of people who agreed to it.", agree), person && state.sarvam ? tick(t("agree_send"), send) : null),
    submit(t("begin")), pill(t("back"), welcome, "plain"));
}

/** The key is shown once.  Nobody can look it up afterwards, us included. */
export function newKey(key, then) {
  show(stage({ kind: "dawn", look: "forms" }, h("h1", {}, t("keep_key")), h("p", { class: "key", translate: "no" }, key), h("p", {}, t("keep_key_why")),
    h("button", { type: "button", class: "capsule", onclick: () => attempt(then) }, h("span", {}, t("written")), icon("next"))));
  step(Math.max(1, steps()), stay);
}

const tabs = (here) => h("nav", { class: "tabs" }, wordmark(), [["home", home, "home"], ["progress", progress, "voice"], ["settings", settings, "gear"]].map(([name, go, look]) =>
  h("button", { type: "button", "aria-current": name === here ? "page" : null, onclick: () => attempt(go) }, icon(look), h("span", {}, t(name)))));
const framed = (here, page) => show(h("div", { class: "framed" }, tabs(here), page));

async function home() {
  hush();
  const [me, next] = await reach(() => Promise.all([call("GET", "/api/me"), call("GET", "/api/visits/next")]), step);
  state.me = me;
  const note = me.notes[0];
  const bar = dock();
  if (next.resume) bar.offer({ text: t("resume"), act: () => startVisit(home, next.resume), look: "next" });
  else if (!next.wait) bar.offer({ text: t("start_today"), act: () => startVisit(home), look: "next" });
  const about = next.resume ? t("resume_why") : next.wait ? t(next.wait) : t("about_minutes");
  framed("home", stage({ kind: next.wait ? "rest" : "mango", look: next.days ? "home strung" : "home", bar, over: next.days ? garland(next.days) : null },
    h("h1", {}, t("hello", { name: me.name })), h("p", {}, about),
    h("p", { class: "small soft" }, t("urgent")), // before all that is only nice to read: a small phone may show no more
    next.days ? leafCount(next.days) : null,
    note ? h("div", { class: "result letter" }, h("h3", {}, t("note_from", { name: note.therapist })), h("p", {}, note.text)) : null));
  step();
}

async function progress() {
  framed("progress", await progressPage());
  step(1, goHome);
}

async function settings() {
  const me = (state.me = await call("GET", "/api/me"));
  const part = (page) => {
    framed("settings", page);
    step(2, () => attempt(settings));
  };
  framed("settings", settingsPage(me, { again: settings, leave, flags, newKey, framed: part }));
  step(1, goHome);
}

async function leave() {
  hush();
  await call("DELETE", "/api/session").catch(() => {});
  state.me = null;
  welcome();
}

async function start(me = null) {
  state.me = me || (await call("GET", "/api/me"));
  if (state.me.role === "therapist") return therapistHome({ leave, newKey });
  if (state.me.lang !== state.lang) await setLang(state.me.lang);
  return home();
}

applyEase();
steadyTaps();
window.speechSynthesis?.getVoices(); // ask early: some browsers load voices late
window.addEventListener("pagehide", hush);
document.documentElement.lang = state.lang;
await attempt(() => reach(async () => {
  // all at once, because every answer takes its time on a slow phone; 401: nobody is signed in on this device
  const nobody = (error) => { if (error.status !== 401) throw error; };
  const [status, me] = await Promise.all([call("GET", "/api/status"), call("GET", "/api/me").catch(nobody), setLang(state.lang)]);
  document.getElementById("skip").textContent = t("skip_to");
  Object.assign(state, { sarvam: status.sarvam, diagnostics: Boolean(status.diagnostics) });
  return me ? start(me) : welcome();
}, step));
