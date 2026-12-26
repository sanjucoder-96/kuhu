// Memory cards: a caregiver-led aid that is separate from the speech practice.
//
// It imports nothing from the practice, asks for no microphone, scores nothing and sends
// nothing: the server gives this page a policy that forbids every connection.  The cards live
// in this browser only.
import { WORDS } from "./words.js";

const NAMES = { en: "English", hi: "हिंदी", te: "తెలుగు" };
const page = document.getElementById("page");
let lang = (() => { try { return localStorage.getItem("kuhu.lang"); } catch { return null; } })();
if (!WORDS[lang]) lang = "en";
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
const capsule = (text, onclick) => h("button", { type: "button", class: "capsule", onclick }, h("span", {}, text));
const pill = (text, onclick, kind = "") => h("button", { type: "button", class: `pill ${kind}`, onclick }, text);

function show(...nodes) {
  document.documentElement.lang = lang;
  document.title = t("title");
  page.replaceChildren(...nodes);
  window.scrollTo(0, 0);
  const title = page.querySelector("h1");
  title.tabIndex = -1;
  title.focus({ preventScroll: true });
}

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
const print = (card) => {
  urls.push(URL.createObjectURL(card.photo));
  return h("div", { class: "paper" }, h("img", { src: urls.at(-1), alt: card.who }));
};

async function drawer() {
  urls.forEach((u) => URL.revokeObjectURL(u));
  urls = [];
  const all = await cards("readonly", (s) => s.getAll()).catch(() => []);
  const flags = h("div", { class: "flags", role: "group", "aria-label": "Language" }, Object.entries(NAMES).map(([code, name]) =>
    h("button", { type: "button", lang: code, "aria-pressed": String(code === lang), onclick: () => { lang = code; drawer(); } }, name)));
  show(h("div", { class: "page" }, flags, h("h1", {}, t("title")), h("p", {}, t("intro")), h("p", { class: "small soft" }, t("not")),
    all.length ? h("div", { class: "prints" }, all.map((card, i) => h("button", { type: "button", class: "print", onclick: () => look(all, i) }, print(card), h("b", {}, card.who)))) : h("p", {}, t("empty")),
    h("a", { class: "pill plain", href: "/" }, t("home"))), h("div", { class: "dock" }, h("div", { class: "row" }, capsule(t("add"), add))));
}

function add() {
  const photo = h("input", { type: "file", accept: "image/*" });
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
  const field = (text, input) => h("label", { class: "field" }, text, input);
  show(h("div", { class: "page" }, h("h1", {}, t("add")), field(t("photo"), photo), field(t("who"), who), field(t("story"), story), problem, capsule(t("save"), save), pill(t("close"), drawer, "plain")));
}

function look(all, index) {
  const card = all[index];
  const lines = t("starters");
  let at = 0;
  let sure = false;
  const line = h("p", { "aria-live": "polite" }, lines[0]);
  const remove = pill(t("remove"), async () => {
    if (!sure) {
      sure = true;
      remove.textContent = t("sure");
      return;
    }
    await cards("readwrite", (s) => s.delete(card.id));
    drawer();
  }, "plain");
  show(h("div", { class: "look" }, print(card),
    h("div", { class: "sheet" }, h("h1", {}, card.who), card.story ? h("p", {}, card.story) : null,
      h("div", { class: "say-this" }, h("p", { class: "small soft" }, t("say")), line), pill(t("other"), () => { line.textContent = lines[++at % lines.length]; }),
      h("p", { class: "small soft" }, t("tip")), pill(t("close"), drawer, "plain"), remove),
    all.length > 1 ? h("div", { class: "dock" }, h("div", { class: "row" }, capsule(t("next"), () => look(all, (index + 1) % all.length)))) : null));
}

drawer();
