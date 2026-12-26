// Small helpers.  Text always goes in as text, never as HTML.
import { ICONS } from "./icons.js";

const SVG = "http://www.w3.org/2000/svg";
const SVG_TAGS = new Set(["svg", "g", "path", "circle", "rect", "line", "text", "title", "polyline", "polygon", "ellipse", "defs", "linearGradient", "stop"]);

export function h(tag, props = {}, ...children) {
  const node = SVG_TAGS.has(tag) ? document.createElementNS(SVG, tag) : document.createElement(tag);
  for (const [name, value] of Object.entries(props || {})) {
    if (value === undefined || value === null || value === false) continue;
    if (name.startsWith("on")) node.addEventListener(name.slice(2), value);
    else if (name === "value") node.value = value;
    else node.setAttribute(name, value === true ? "" : value);
  }
  node.append(...children.flat(3).filter((c) => c !== null && c !== undefined && c !== false));
  return node;
}

const app = document.getElementById("app");
const notice = document.getElementById("notice");
let hiding;

/** Replace the page, move the keyboard and the screen reader to its start. */
export function show(...nodes) {
  tell("");
  app.replaceChildren(...nodes.filter(Boolean));
  window.scrollTo(0, 0);
  const title = app.querySelector("h1") || app;
  title.setAttribute("tabindex", "-1");
  title.focus({ preventScroll: true });
}

/** A message at the top.  It stays until the next page, until it is touched, or for as long as
 *  slow reading takes: a second for each word, and 12 at the least. */
export function tell(text) {
  clearTimeout(hiding);
  notice.textContent = text || "";
  notice.classList.toggle("on", Boolean(text));
  if (text) hiding = setTimeout(putAway, Math.max(12, text.split(" ").length) * 1000);
}
const putAway = () => notice.classList.remove("on");
notice?.addEventListener("click", putAway);

export const icon = (name) => h("svg", { class: "icon", viewBox: "0 0 256 256", "aria-hidden": "true" }, h("path", { d: ICONS[name] }));

const met = new Set(); // pictures that have already been on this page

/**
 * A picture that comes out of the mist once it has loaded.  One that was here before is there at once.
 * ``after``: another picture that has to be here first, so that the two do not share a slow line.
 */
export function picture(name, { after = null, src, srcset = null, sizes = null, ...props }) {
  const known = met.has(name);
  const file = { sizes, srcset, src };
  const node = h("img", { alt: "", decoding: known ? "sync" : "async", draggable: "false", ...props, ...(after ? {} : file) }); // "loading" before "src", or nothing is lazy
  for (const event of after ? ["load", "error"] : []) after.addEventListener(event, () => Object.entries(file).forEach(([key, value]) => value && node.setAttribute(key, value)), { once: true });
  if (known) return node;
  node.classList.add("coming");
  node.addEventListener("load", () => { met.add(name); node.classList.replace("coming", "here"); }, { once: true });
  return node;
}

/**
 * A photograph.  The files are square ("name-820", "name-1300") unless ``wide``.
 * The pictures set the mood and never carry information, so screen readers pass them by.
 */
export function photo(name, { wide = false, sizes = "(min-width: 900px) 58vw, 100vw", eager = false, large = 1300, ...props } = {}) {
  const from = (size) => `/img/${name}-${size}.webp`;
  const file = wide ? { src: from("wide") } : { sizes, srcset: `${from(820)} 820w, ${from(large)} ${large}w`, src: from(820) };
  return picture(name, { loading: eager ? null : "lazy", fetchpriority: eager ? "high" : null, ...file, ...props });
}
export const wordmark = () => h("span", { class: "wordmark" }, h("img", { src: "/img/mark.svg", alt: "", width: 40, height: 40 }), "Kuhu");

/** The top of a public page: the way home, and one or two others. */
export const bar = (...ways) => h("div", { class: "top" }, h("a", { class: "wordmark", href: "/" }, h("img", { src: "/img/mark.svg", alt: "", width: 40, height: 40 }), "Kuhu"), h("nav", {}, ways.map(([text, href]) => h("a", { href }, text))));

export const pill = (text, onclick, kind = "") => h("button", { type: "button", class: `pill ${kind}`, onclick }, text);
/** The way back stands at the top of a page, where it can be seen without scrolling. */
export const goBack = (text, onclick, kind = "plain") => h("button", { type: "button", class: `pill back ${kind}`, onclick }, icon("back"), h("span", {}, text));
export const choice = (text, onclick, props = {}, lead = null) => h("button", { type: "button", class: "choice", onclick, ...props }, lead, h("span", {}, text));
/** A row that leads to another page. */
export const line = (name, text, onclick) => h("button", { type: "button", class: "line", onclick }, icon(name), h("span", {}, text), icon("more"));
export const link = (name, text, href) => h("a", { class: "line", href }, icon(name), h("span", {}, text), icon("more"));
export const field = (label, input) => h("label", { class: "field" }, h("span", {}, label), input);
export const tick = (text, input) => h("label", { class: "tick" }, input, h("span", {}, text));

/** Draw once ``node`` has a width, and again when that changes: a turned phone, a closed part of the page that opens. */
export const whenSized = (node, draw) => new ResizeObserver(() => requestAnimationFrame(draw)).observe(node);

export const date = (iso, lang) => new Date(iso).toLocaleDateString(`${lang}-IN`, { day: "numeric", month: "short", year: "numeric" });
