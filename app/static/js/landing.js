// The first page: what Kuhu is, the five ways of practising, and what it does not promise.
import { attempt, setLang, state, t } from "./api.js";
import { dock } from "./dock.js";
import { h, icon, line, link, photo, picture, pill, show, wordmark } from "./dom.js";
import { scene } from "./scene.js";

const NAMES = { en: "English", hi: "हिंदी", te: "తెలుగు" };
export const flags = (after) => h("div", { class: "flags", role: "group", "aria-label": t("language") },
  Object.entries(NAMES).map(([code, name]) => h("button", {
    type: "button", lang: code, "aria-pressed": String(code === state.lang),
    onclick: () => attempt(async () => { await setLang(code); await after(code); }),
  }, name)));

const WAYS = [["loudness", "grove", "perch-rest"], ["pitch", "valley", "fly"], ["articulation", "pond"], ["pacing", "peepal"], ["conversation", "partner"]];

export function landing({ again, practise, signIn, therapist }) {
  const begin = { text: t("practise"), act: practise, look: "next" };
  const bar = dock();
  bar.offer(begin);
  const koel = scene({ kind: "call" }).node;
  const after = koel.querySelector("img");
  const frame = (name, props, bird) => h("div", { class: "frame" }, photo(name, { after, ...props }), bird ? picture(bird, { class: bird, after, loading: "lazy", src: `/img/${bird}.webp` }) : null);
  show(h("div", { class: "landing" },
    h("header", { class: "hero" },
      h("div", { class: "top" }, wordmark(), flags(again)),
      h("div", { class: "scene-box" }, koel),
      h("div", { class: "sheet" }, h("h1", {}, t("tagline")), h("p", { class: "lead" }, t("intro")),
        h("div", { class: "cta" }, h("button", { type: "button", class: "capsule", onclick: practise }, h("span", {}, t("practise")), icon("next")), pill(t("have_key"), signIn, "plain")),
        h("div", { class: "lines only-phone" }, line("key", t("have_key"), signIn)),
        h("p", { class: "koel-line" }, t("koel_line")))),
    h("section", { class: "ways", "aria-labelledby": "ways" }, h("h2", { id: "ways" }, t("ways")),
      WAYS.map(([kind, name, bird], i) => h("figure", {}, frame(name, { sizes: i ? "(min-width: 900px) 40vw, 100vw" : "(min-width: 900px) 58vw, 100vw" }, bird), h("figcaption", {}, h("h3", {}, t(`p_${kind}`)), h("p", {}, t(`way_${kind}`)))))),
    h("section", { class: "honest", "aria-labelledby": "honest" }, frame("shore", { wide: true }),
      h("div", { class: "words" }, h("h2", { id: "honest" }, t("honest")), h("p", {}, t("honest_why")), h("p", {}, t("not_medical")),
        h("div", { class: "lines" }, link("chart", t("tested"), "/evidence/"), link("ear", t("try_fool"), "/demo/")))),
    h("section", { class: "others" },
      h("article", {}, frame("leaves", { sizes: "(min-width: 900px) 44vw, 100vw" }), h("p", {}, t("therapist_why")), h("div", { class: "lines" }, line("people", t("therapist"), therapist))),
      h("article", {}, frame("parijat", { sizes: "(min-width: 900px) 44vw, 100vw" }), h("p", {}, t("memory_why")), h("div", { class: "lines" }, link("cards", t("memory_link"), "/memory/")))),
    h("footer", {}, h("p", { class: "small soft" }, t("urgent")),
      h("div", { class: "lines" }, link("phone", t("check_phone"), "/check/"), link("image", t("credits"), "/credits/"))),
    bar.node));
}
