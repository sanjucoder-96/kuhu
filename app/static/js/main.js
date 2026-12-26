// Start-up, signing in, and the pages a person moves between.
import { applyEase, attempt, call, setLang, state, t } from "./api.js";
import { field, h, icon, line, pill, show, tell, tick } from "./dom.js";
import { dock } from "./dock.js";
import { progressPage } from "./progress.js";
import { scene } from "./scene.js";
import { settingsPage } from "./settings.js";
import { hush } from "./sound.js";
import { therapistHome } from "./therapist.js";
import { steadyTaps } from "./touch.js";
import { startVisit } from "./visit.js";

const NAMES = { en: "English", hi: "हिंदी", te: "తెలుగు" };
let greeting;

export const flags = (after) => h("div", { class: "flags", role: "group", "aria-label": t("language") },
  Object.entries(NAMES).map(([code, name]) => h("button", {
    type: "button", lang: code, "aria-pressed": String(code === state.lang),
    onclick: () => attempt(async () => { await setLang(code); await after(code); }),
  }, name)));

function welcome() {
  clearInterval(greeting);
  const view = scene({ mode: "lane", target: { usual: 0, gain: 4, ceiling: 9 }, dawn: 0.38 });
  const bar = dock();
  bar.offer({ text: t("practise"), act: () => join("person"), look: "next" });
  show(h("div", { class: "stage" },
    h("div", { class: "scene-box" }, view.node, h("div", { class: "over-sky" }, h("span", { class: "wordmark" }, "Kuhu"))),
    h("div", { class: "sheet" }, flags(welcome), h("h1", {}, t("tagline")), h("p", { class: "soft" }, t("intro")),
      h("div", { class: "lines" }, line("key", t("have_key"), signIn), line("people", t("therapist"), () => join("therapist")),
        h("a", { class: "line", href: "/memory/" }, icon("cards"), h("span", {}, t("memory_link")), icon("more")),
        h("a", { class: "line", href: "/check/" }, icon("phone"), h("span", {}, t("check_phone")), icon("more")),
        h("a", { class: "line", href: "/evidence/" }, icon("chart"), h("span", {}, t("tested")), icon("more"))),
      h("p", { class: "small soft" }, t("not_medical"))),
    bar.node));
  setTimeout(() => view.greet(), 700);
  greeting = setInterval(() => (view.node.isConnected ? view.greet() : clearInterval(greeting)), 7000);
}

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
  show(h("form", { class: "page", onsubmit: (e) => { e.preventDefault(); open(); } },
    h("h1", {}, t("key_label")), field(h("span", { class: "hide" }, t("key_label")), key),
    h("button", { class: "capsule" }, t("open")), pill(t("back"), welcome, "plain")));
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
  show(h("form", { class: "page", onsubmit: (e) => { e.preventDefault(); go(); } },
    h("h1", {}, person ? t("about_you") : "For therapists"),
    h("p", { class: "warn" }, person ? t("not_medical") : "A prototype, not a medical device. No speech therapist has reviewed its default limits and exercises yet."),
    field(person ? t("your_name") : "Your name, as people will see it", name),
    person ? null : field("Code from whoever runs this Kuhu. Leave it empty to look around with simulated people only.", code),
    tick(person ? t("agree_store") : "I will open the records only of people who agreed to it.", agree),
    person && state.sarvam ? tick(t("agree_send"), send) : null,
    h("button", { class: "capsule" }, t("begin")), pill(t("back"), welcome, "plain")));
}

/** The key is shown once.  Nobody can look it up afterwards, us included. */
export const newKey = (key, then) => show(h("div", { class: "page" }, h("h1", {}, t("keep_key")), h("p", { class: "key", translate: "no" }, key), h("p", {}, t("keep_key_why")),
  h("button", { type: "button", class: "capsule", onclick: () => attempt(then) }, t("written"))));

const tabs = (here) => h("nav", { class: "tabs" }, [["home", home, "home"], ["progress", progress, "voice"], ["settings", settings, "gear"]].map(([name, go, look]) =>
  h("button", { type: "button", "aria-current": name === here ? "page" : null, onclick: () => attempt(go) }, icon(look), h("span", {}, t(name)))));
const framed = (here, page) => show(h("div", { class: "framed" }, page, tabs(here)));

async function home() {
  hush();
  const [me, next] = await Promise.all([call("GET", "/api/me"), call("GET", "/api/visits/next")]);
  state.me = me;
  const note = me.notes[0];
  const bar = dock();
  if (next.resume) bar.offer({ text: t("resume"), act: () => startVisit(home, next.resume), look: "next" });
  else if (!next.wait) bar.offer({ text: t("start_today"), act: () => startVisit(home), look: "next" });
  const about = next.resume ? t("resume_why") : next.wait ? t(next.wait) : t("about_minutes");
  framed("home", h("div", { class: "stage home" },
    scene({ mode: "listen", dawn: next.wait ? 1 : 0.12, days: next.days, pose: next.wait ? "asleep" : "rest" }).node,
    h("div", { class: "sheet" }, h("h1", {}, t("hello", { name: me.name })), h("p", {}, about),
      next.days ? h("p", { class: "leaf-count" }, icon("leaf"), h("b", {}, String(next.days)), h("span", { class: "soft" }, t("leaf_days"))) : null,
      note ? h("div", { class: "result plain" }, h("h3", {}, t("note_from", { name: note.therapist })), h("p", {}, note.text)) : null,
      h("p", { class: "small soft" }, t("urgent"))),
    bar.node));
}

async function progress() {
  framed("progress", h("div", { class: "page" }, await progressPage()));
}

async function settings() {
  const me = (state.me = await call("GET", "/api/me"));
  framed("settings", settingsPage(me, { again: settings, leave, flags, newKey, framed: (page) => framed("settings", page) }));
}

async function leave() {
  hush();
  await call("DELETE", "/api/session").catch(() => {});
  state.me = null;
  welcome();
}

async function start() {
  state.me = await call("GET", "/api/me");
  if (state.me.role === "therapist") return therapistHome({ leave, newKey });
  await setLang(state.me.lang);
  return home();
}

applyEase();
steadyTaps();
window.speechSynthesis?.getVoices(); // ask early: some browsers load voices late
window.addEventListener("pagehide", hush);
await attempt(async () => {
  await setLang(state.lang);
  document.getElementById("skip").textContent = t("skip_to");
  state.sarvam = (await call("GET", "/api/status")).sarvam;
  try {
    await start();
  } catch (error) {
    if (error.status !== 401) throw error;
    welcome(); // nobody is signed in on this device
  }
});
