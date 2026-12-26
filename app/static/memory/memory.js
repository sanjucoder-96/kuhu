// Memory cards: a caregiver-led aid that is separate from the speech practice.
//
// It imports nothing from the practice, asks for no microphone, scores nothing and sends
// nothing: the server gives this page a policy that forbids every connection.  The cards live
// in this browser only.
import { ICONS } from "./icons.js";
import { WORDS } from "./words.js";

const NAMES = { en: "English", hi: "हिंदी", te: "తెలుగు" };
const page = document.getElementById("page");
// what somebody chose in the practice on this phone holds here too: language, larger letters, stronger contrast, less movement
const chosen = (name) => { try { return localStorage.getItem(`kuhu.${name}`); } catch { return null; } };
let lang = chosen("lang") ?? navigator.language.slice(0, 2);
if (!WORDS[lang]) lang = "en";
for (const name of ["big_text", "contrast", "calm"]) document.documentElement.classList.toggle(name, chosen(name) === "1");
if (chosen("contrast") === null) document.documentElement.classList.toggle("contrast", matchMedia("(prefers-contrast: more)").matches); // as the phone is set
const t = (name) => WORDS[lang][name];

function h(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(props)) {
    if (value === null || value === undefined || value === false) continue;
    if (name.startsWith("on")) node.addEventListener(name.slice(2), value);
    else node.setAttribute(name, value === true ? "" : value);
  }
  node.append(...children.flat().filter((c) => c !== null && c !== undefined && c !== false));
  return node;
}
function icon(name) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg"), path = document.createElementNS("http://www.w3.org/2000/svg", "path");
  path.setAttribute("d", ICONS[name]);
  for (const [k, v] of Object.entries({ class: "icon", viewBox: "0 0 256 256", "aria-hidden": "true" })) svg.setAttribute(k, v);
  svg.append(path);
  return svg;
}
const capsule = (text, onclick, look) => h("button", { type: "button", class: "capsule", onclick }, look === "next" ? null : icon(look), h("span", {}, text), look === "next" ? icon(look) : null);
const dock = (button) => h("div", { class: "dock" }, h("div", { class: "row" }, button));
/** Parijat flowers on a courtyard in the morning: the ground on which the family's own photos lie. */
const flowers = (wide) => h("img", { class: "still", alt: "", src: wide ? "/img/parijat-wide.webp" : "/img/parijat-820.webp", srcset: wide ? null : "/img/parijat-820.webp 820w, /img/parijat-1300.webp 1300w", sizes: wide ? null : "(min-width: 900px) 58vw, 100vw" });
const scene = (...inner) => h("div", { class: "scene-box" }, h("div", { class: "scene", "aria-hidden": "true" }, flowers()), inner);
const pill = (text, onclick, kind = "") => h("button", { type: "button", class: `pill ${kind}`, onclick }, text);

/** ``away``: 0 for the album, 1 for a page opened from it, which the phone's own "Back" closes again. */
function show(away, ...nodes) {
  document.documentElement.lang = lang;
  document.title = t("title");
  page.replaceChildren(...nodes);
  window.scrollTo(0, 0);
  const title = page.querySelector("h1");
  title.tabIndex = -1;
  title.focus({ preventScroll: true });
  depth = away;
  if (at() < away) history.pushState({ step: away }, "");
  else if (at() > away) move(away - at());
}
let depth = 0;
let ours = 0; // moves through the history that this page has asked for itself
const at = () => history.state?.step ?? 0;
const move = (by) => { ours += 1; history.go(by); };
window.addEventListener("popstate", () => {
  if (ours) ours -= 1;
  else if (at() > depth) move(depth - at());
  else if (at() < depth) drawer();
});

function cards(mode, work) {
  return new Promise((done, fail) => {
    const open = indexedDB.open("kuhu-memory", 1);
    open.onupgradeneeded = () => open.result.createObjectStore("cards", { keyPath: "id", autoIncrement: true });
    open.onerror = () => fail(open.error);
    open.onsuccess = () => {
      const change = open.result.transaction("cards", mode);
      const request = work(change.objectStore("cards"));
      change.oncomplete = () => { open.result.close(); done(request.result); };
      change.onerror = change.onabort = () => { open.result.close(); fail(change.error); };
    };
  });
}

/** Shrink a photo so that a phone can keep many of them.  This also drops its hidden place and time. */
async function shrink(file) {
  const image = await createImageBitmap(file, { imageOrientation: "from-image" });
  const scale = Math.min(1, 1400 / Math.max(image.width, image.height));
  const canvas = h("canvas", { width: Math.round(image.width * scale), height: Math.round(image.height * scale) });
  canvas.getContext("2d").drawImage(image, 0, 0, canvas.width, canvas.height);
  return new Promise((done) => canvas.toBlob(done, "image/jpeg", 0.85));
}

let urls = [];
/** ``alt``: what the picture shows, where its name does not stand right beside it. */
const print = (card, alt = "") => {
  urls.push(URL.createObjectURL(card.photo));
  return h("div", { class: "paper" }, h("img", { src: urls.at(-1), alt }));
};

async function drawer() {
  urls.forEach((u) => URL.revokeObjectURL(u));
  urls = [];
  const all = await cards("readonly", (s) => s.getAll()).catch(() => []);
  const flags = h("div", { class: "flags", role: "group", "aria-label": "Language" }, Object.entries(NAMES).map(([code, name]) =>
    h("button", { type: "button", lang: code, "aria-pressed": String(code === lang), onclick: () => { lang = code; drawer(); } }, name)));
  const home = h("a", { class: "pill plain back", href: "/" }, icon("back"), h("span", {}, t("home")));
  const words = [h("h1", {}, t("title")), h("p", {}, t("intro")), h("p", { class: "small soft" }, t("not"))];
  if (!all.length) return show(0, h("div", { class: "stage forms" }, scene(h("div", { class: "over-scene" }, flags)), h("div", { class: "sheet" }, words, h("p", { class: "empty" }, t("empty")), h("div", {}, home)), dock(capsule(t("add"), add, "plus"))));
  // once there are cards, the photos are what the page is for, and adding one steps aside
  return show(0, h("div", { class: "album" }, h("header", {}, flowers(true), flags), h("div", { class: "opening" }, h("div", { class: "words" }, words), h("button", { type: "button", class: "pill add", onclick: add }, icon("plus"), h("span", {}, t("add")))),
    h("div", { class: "prints" }, all.map((card, i) => h("button", { type: "button", class: "print", onclick: () => look(all, i) }, print(card), h("b", {}, card.who)))), h("div", {}, home)));
}

function add() {
  const seen = h("span", { class: "chosen" }, icon("image"), h("span", {}, t("pick")));
  const photo = h("input", { type: "file", accept: "image/*", onchange: () => {
    const file = photo.files[0];
    if (!file) return;
    urls.push(URL.createObjectURL(file));
    seen.replaceChildren(h("img", { src: urls.at(-1), alt: "" }));
  } });
  const who = h("input", { type: "text", maxlength: 80 });
  const story = h("input", { type: "text", maxlength: 160 });
  const problem = h("p", { class: "warn", role: "alert", hidden: true });
  const say = (text) => { problem.hidden = false; problem.textContent = text; };
  const save = async () => {
    if (!photo.files[0] || !who.value.trim()) return say(t("need"));
    let small;
    try {
      small = await shrink(photo.files[0]);
    } catch {
      return say(t("need")); // not a picture this browser can read
    }
    try {
      await cards("readwrite", (s) => s.add({ photo: small, who: who.value.trim(), story: story.value.trim() }));
    } catch {
      return say(t("saved_here"));
    }
    return drawer();
  };
  const field = (text, ...input) => h("label", { class: "field" }, h("span", {}, text), input);
  show(1, h("div", { class: "stage forms plain" }, scene(), h("div", { class: "sheet" }, h("h1", {}, t("add")), field(t("photo"), h("span", { class: "pick" }, seen, photo)), field(t("who"), who), field(t("story"), story),
    problem, h("button", { type: "button", class: "capsule", onclick: save }, h("span", {}, t("save"))), pill(t("close"), drawer, "plain"))));
}

function look(all, index) {
  const card = all[index];
  const lines = t("starters");
  let at = 0;
  let sure = false;
  const line = h("p", { class: "say", "aria-live": "polite" }, lines[0]);
  const remove = pill(t("remove"), async () => {
    if (!sure) {
      sure = true;
      remove.textContent = t("sure");
      remove.classList.add("sure");
      return;
    }
    await cards("readwrite", (s) => s.delete(card.id));
    drawer();
  }, "danger");
  show(1, h("div", { class: "stage look" }, h("div", { class: "scene-box" }, print(card)),
    h("div", { class: "sheet" }, h("h1", {}, card.who), card.story ? h("p", {}, card.story) : null,
      h("div", { class: "say-this" }, h("p", { class: "small soft" }, t("say")), line, pill(t("other"), () => { line.textContent = lines[++at % lines.length]; })),
      h("p", { class: "small soft" }, t("tip")), h("div", { class: "two" }, pill(t("close"), drawer), remove)),
    all.length > 1 ? dock(capsule(t("next"), () => look(all, (index + 1) % all.length), "next")) : null));
}

drawer();
