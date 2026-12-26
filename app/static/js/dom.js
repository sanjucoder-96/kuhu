// Small helpers.  Text always goes in as text, never as HTML.
const SVG = "http://www.w3.org/2000/svg";
const SVG_TAGS = new Set(["svg", "g", "path", "circle", "rect", "line", "text", "title", "polyline", "ellipse"]);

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

/** A message at the top.  It stays until the next page or for 12 seconds: long enough to read slowly. */
export function tell(text) {
  clearTimeout(hiding);
  notice.textContent = text || "";
  notice.classList.toggle("on", Boolean(text));
  if (text) hiding = setTimeout(() => notice.classList.remove("on"), 12000);
}

const ICONS = {
  sound: "M4 10v4h4l5 4V6L8 10ZM16.5 9a4.5 4.5 0 0 1 0 6M19 6.5a8 8 0 0 1 0 11",
  next: "M5 12h14M13 6l6 6-6 6",
  again: "M5 12a7 7 0 1 0 2.2-5.1M5 4v4h4",
  more: "M9 6l6 6-6 6",
  home: "M4 11l8-7 8 7M6 10v9h12v-9M10 19v-5h4v5",
  voice: "M4 14v-4M8 17V7M12 20V4M16 17V7M20 14v-4",
  gear: "M4 7h9M17 7h3M4 17h3M11 17h9M15 4.5v5M9 14.5v5",
  people: "M9 11a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7ZM3 20c0-4 2.6-6 6-6s6 2 6 6M16 4.6a3.4 3.4 0 0 1 0 6M17.5 14.4c2.2.7 3.5 2.6 3.5 5.6",
  key: "M8 16a4 4 0 1 0 0-8 4 4 0 0 0 0 8ZM12 12h9M17.5 12v3.5M21 12v3",
  hand: "M8 12V6a1.6 1.6 0 0 1 3.2 0v5M11.2 11V4.6a1.6 1.6 0 0 1 3.2 0V11M14.4 11V6a1.6 1.6 0 0 1 3.2 0v8c0 4-2.4 6.5-5.8 6.5-3 0-4.4-1.6-5.6-3.8L4 12.8c-.8-1.6 1.2-2.8 2.4-1.4L8 13.4",
  globe: "M12 20.5a8.5 8.5 0 1 0 0-17 8.5 8.5 0 0 0 0 17ZM3.5 12h17M12 3.5c5 5.4 5 11.6 0 17M12 3.5c-5 5.4-5 11.6 0 17",
  shield: "M12 3.5l7 2.6v5.4c0 4.3-2.8 7.5-7 9-4.2-1.5-7-4.7-7-9V6.1ZM9 12l2.2 2.2L15.3 10",
  cards: "M8 7h11v13H8ZM5 17V4h11",
  phone: "M8 3h8a1.5 1.5 0 0 1 1.5 1.5v15A1.5 1.5 0 0 1 16 21H8a1.5 1.5 0 0 1-1.5-1.5v-15A1.5 1.5 0 0 1 8 3ZM11 18h2",
  call: "M6 3.5h3.3l1.5 4.2-2.1 1.5a12 12 0 0 0 6.1 6.1l1.5-2.1 4.2 1.5V18c0 1.5-1 2.5-2.5 2.5C10.5 20.5 3.5 13.5 3.5 6 3.5 4.5 4.5 3.5 6 3.5Z",
  check: "M4.5 12.5l5 5 10-11",
  chart: "M4 20h16M7 16v-4M12 16V6M17 16V9",
  back: "M19 12H5M11 6l-6 6 6 6",
  leaf: "M5 19C5 10 10 5 20 4c-1 10-6 15-15 15ZM5 19l7-7",
  bin: "M5 7h14M9.5 7V4.5h5V7M7 7l1 13h8l1-13M10.5 11v5M13.5 11v5",
  save: "M12 4v10M7.5 10.5L12 15l4.5-4.5M5 19.5h14",
  leave: "M13 4H5v16h8M10 12h11M17 8l4 4-4 4",
  fine: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18ZM8 14c2 3 6 3 8 0M9 9.5v.5M15 9.5v.5",
  tired: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18ZM8.5 15.5h7M8 10h2.5M13.5 10H16",
  pain: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18ZM8 16.5c2-3 6-3 8 0M8 8.5l2.5 1.5L8 11.5M16 8.5L13.5 10l2.5 1.5",
};
export const icon = (name) => h("svg", { class: "icon", viewBox: "0 0 24 24", "aria-hidden": "true" }, h("path", { d: ICONS[name] }));

export const pill = (text, onclick, kind = "") => h("button", { type: "button", class: `pill ${kind}`, onclick }, text);
export const choice = (text, onclick, props = {}, lead = null) => h("button", { type: "button", class: "choice", onclick, ...props }, lead, h("span", {}, text));
/** A row that leads to another page. */
export const line = (name, text, onclick) => h("button", { type: "button", class: "line", onclick }, icon(name), h("span", {}, text), icon("more"));
export const field = (label, input) => h("label", { class: "field" }, label, input);
export const tick = (text, input) => h("label", { class: "tick" }, input, h("span", {}, text));

export const date = (iso, lang) => new Date(iso).toLocaleDateString(`${lang}-IN`, { day: "numeric", month: "short", year: "numeric" });
