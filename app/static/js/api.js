// Talks to our own server and holds the screen words.  Who is signed in is known only to the
// server: the session is in a cookie that scripts cannot read.
import { tell } from "./dom.js";

const read = (name) => { try { return localStorage.getItem(`kuhu.${name}`); } catch { return null; } };
const write = (name, value) => { try { localStorage.setItem(`kuhu.${name}`, value); } catch { /* private mode */ } };

/** What has to be said when not even the words can be fetched.  A test keeps it the same as in app/content. */
const FIRST = {
  en: { offline: "The connection dropped. Please try again.", again: "Try again", wait: "Wait" },
  hi: { offline: "संपर्क टूट गया। फिर कोशिश कीजिए।", again: "फिर से", wait: "रुकिए" },
  te: { offline: "కనెక్షన్ తెగింది. మళ్ళీ ప్రయత్నించండి.", again: "మళ్ళీ", wait: "ఆగండి" },
};
const first = read("lang") || guess();
export const state = { lang: first, words: FIRST[first] || {}, sarvam: false, me: null };

/** How this device shows things.  Kept here, not on the server.  A phone that is set to more contrast gets it here too, until somebody chooses. */
export const ease = Object.fromEntries(["big_text", "contrast", "calm", "hands_free"].map((n) => [n, read(n) === "1"]));
if (read("contrast") === null) ease.contrast = matchMedia("(prefers-contrast: more)").matches;
export function setEase(name, on) {
  ease[name] = on;
  write(name, on ? "1" : "0");
  applyEase();
}
export function applyEase() {
  for (const [name, on] of Object.entries(ease)) document.documentElement.classList.toggle(name, on);
}

function guess() {
  const code = (navigator.language || "en").slice(0, 2);
  return code in FIRST ? code : "en";
}

export async function setLang(lang) {
  state.words = await call("GET", `/api/words/${lang}`);
  state.lang = lang;
  write("lang", lang);
  document.documentElement.lang = lang;
}

export function t(name, values = {}) {
  const text = state.words[name] ?? name;
  return typeof text === "string" ? text.replace(/\{(\w+)\}/g, (_, k) => values[k] ?? "") : text;
}

export class ApiError extends Error {
  constructor(status, code) {
    super(code);
    this.status = status;
    this.code = code;
  }
}

const wait = (ms) => new Promise((done) => setTimeout(done, ms));

const SLOW = 500; // ms, after which a tap that nothing answers begins to look like one that was missed
const LONG_AGO = 5000; // ms, after which a request has some other reason than the last tap
let touched = { control: null, at: 0 };
const waits = new WeakMap(); // for how many answers a control is waiting
window.addEventListener("click", (event) => { touched = { control: event.target.closest?.("button, a"), at: performance.now() }; }, true);

/** When the server takes its time, the control that was touched shows that it was heard.  Returns what ends the sign. */
function heard() {
  const { control, at } = touched;
  const passed = performance.now() - at;
  if (!control || passed > LONG_AGO) return () => {};
  waits.set(control, (waits.get(control) || 0) + 1);
  const sign = setTimeout(() => control.setAttribute("aria-busy", "true"), Math.max(0, SLOW - passed)); // several requests in a row make one long wait
  return () => {
    clearTimeout(sign);
    waits.set(control, waits.get(control) - 1);
    if (!waits.get(control)) control.removeAttribute("aria-busy");
  };
}

/**
 * ``tries``: how often to send again when the connection drops.  Only for requests that are
 * safe to repeat (reading, or uploads that carry their own number).
 */
export async function call(...request) {
  const answered = heard();
  try {
    return await send(...request);
  } finally {
    answered();
  }
}
async function send(method, path, body, { tries = method === "GET" ? 2 : 1, seconds = 45 } = {}) {
  const headers = method === "GET" ? {} : { "X-Kuhu": "1" };
  const raw = body instanceof Blob;
  if (raw) headers["Content-Type"] = "audio/wav";
  else if (body) headers["Content-Type"] = "application/json";
  let response;
  for (let attempt = 1; ; attempt++) {
    try {
      response = await fetch(path, { method, headers, body: raw ? body : body && JSON.stringify(body), signal: AbortSignal.timeout?.(seconds * 1000) });
      if (response.status < 502 || attempt >= tries) break;
    } catch {
      if (attempt >= tries) throw new ApiError(0, "offline");
    }
    await wait(700 * attempt);
  }
  if (!response.ok) {
    const detail = await response.json().then((d) => d.detail).catch(() => null);
    throw new ApiError(response.status, typeof detail === "string" ? detail : "failed");
  }
  if (response.status === 204) return null;
  return response.headers.get("Content-Type")?.includes("json") ? response.json() : response.blob();
}

/** Run something for a tap, with a message if it fails. */
export async function attempt(work) {
  try {
    return await work();
  } catch (error) {
    if (!(error instanceof ApiError)) console.error(error);
    if (error.status === 401 && state.me) return void location.reload(); // signed out elsewhere
    tell(state.words[error.code] || t("offline"));
    return undefined;
  }
}
