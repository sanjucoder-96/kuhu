// Sharing, making things easier, language, and a person's own data.  One subject per page.
import { attempt, call, ease, setEase, state, t } from "./api.js";
import { choice, date, field, goBack, h, icon, line, link, pill, tick } from "./dom.js";
import { stage } from "./scene.js";

export function settingsPage(me, { again, leave, flags, newKey, framed }) {
  const back = () => goBack(t("back"), () => attempt(again));
  const open = (...nodes) => framed(stage({ kind: "garden", look: "forms plain" }, back(), ...nodes));
  const day = (iso) => date(iso, state.lang);

  // -------------------------------------------------------------- sharing takes two steps
  function sharing() {
    const code = h("input", { type: "text", autocapitalize: "characters", autocomplete: "off", spellcheck: "false", maxlength: 20 });
    const check = () => attempt(async () => {
      const who = await call("POST", "/api/share/check", { code: code.value.trim().padEnd(4) });
      let days = 180;
      const lengths = h("div", { class: "choices", role: "group", "aria-label": t("share_long") }, [90, 180, 365].map((n) => choice(t(`d${n}`), (e) => {
        days = n;
        for (const b of lengths.children) b.setAttribute("aria-pressed", String(b === e.currentTarget));
      }, { "aria-pressed": String(n === days) }, h("i", { class: "mark" }))));
      open(h("h1", {}, t("share_with", { name: who.name })), h("p", {}, t("share_why")), h("p", { class: "warn small" }, icon("shield"), h("span", {}, t("therapist_unchecked"))), h("h2", {}, t("share_long")), lengths,
        h("button", { type: "button", class: "capsule", onclick: () => attempt(async () => { await call("POST", "/api/share", { code: code.value.trim(), therapist: who.id, days }); await again(); }) }, h("span", {}, t("share"))),
        pill(t("not_them"), () => attempt(again), "wide"));
    });
    open(h("h1", {}, t("share_title")), h("p", {}, t("share_why")),
      h("form", { class: "stack", onsubmit: (e) => { e.preventDefault(); check(); } }, field(t("share_code"), code), h("button", { class: "capsule" }, h("span", {}, t("check_code")))),
      me.therapists.map((x) => h("div", { class: "stack tight ruled" }, h("p", {}, t("sees_until", { name: x.name, date: day(x.ends) })),
        pill(t("stop_sharing", { name: x.name }), () => attempt(async () => { await call("DELETE", `/api/share/${x.id}`); await again(); }), "wide"))),
      h("p", { class: "soft" }, me.limits_by ? t("limits_by", { name: me.limits_by }) : t("defaults")),
      h("h2", {}, t("opened_title")),
      me.opened.length ? h("ul", { class: "opened" }, me.opened.map((o) => h("li", {}, `${o.who}, ${day(o.at)}`))) : h("p", { class: "soft" }, t("opened_none")));
  }

  function easier() {
    const box = (name, why) => tick([h("strong", {}, t(name)), why ? h("span", { class: "small soft why" }, t(why)) : null], h("input", { type: "checkbox", checked: ease[name], onchange: (e) => setEase(name, e.currentTarget.checked) }));
    open(h("h1", {}, t("easier")), h("div", { class: "ticks" }, box("big_text"), box("contrast"), box("calm"), box("hands_free", "hands_free_why"),
      link("phone", t("check_phone"), "/check/")));
  }

  const language = () => open(h("h1", {}, t("language")), flags(async (lang) => { await call("PATCH", "/api/me", { lang }); await again(); }));

  function data() {
    const send = h("input", { type: "checkbox", checked: me.send_audio, onchange: async () => {
      const want = send.checked;
      const saved = await attempt(() => call("PATCH", "/api/me", { send_audio: want }));
      if (saved) me.send_audio = saved.send_audio;
      send.checked = me.send_audio; // show what is true on the server, not what was tapped
    } });
    let sure = false;
    const erase = pill(t("delete_all"), () => attempt(async () => {
      if (!sure) {
        sure = true;
        erase.textContent = t("delete_sure");
        erase.classList.add("sure");
        return setTimeout(() => { sure = false; erase.textContent = t("delete_all"); }, 10000);
      }
      await call("DELETE", "/api/me");
      return leave();
    }), "danger wide");
    open(h("h1", {}, t("my_data")),
      state.sarvam || me.send_audio ? tick(t("send_on"), send) : null,
      h("p", { class: "soft" }, t("kept_for", { n: me.keep_days })),
      pill(t("download"), () => attempt(download), "wide"),
      h("div", { class: "stack tight" }, h("p", { class: "soft" }, t("new_key_why")), pill(t("new_key"), () => attempt(async () => newKey((await call("POST", "/api/me/key")).key, again)), "wide")),
      erase);
  }

  return stage({ kind: "garden", look: "forms" }, h("h1", {}, t("settings")), h("div", { class: "lines" },
    line("people", t("share_title"), sharing), line("hand", t("easier"), easier), line("globe", t("language"), language), line("shield", t("my_data"), data),
    line("leave", t("sign_out"), leave)));
}

async function download() {
  const data = await call("GET", "/api/me/export");
  const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }));
  const link = h("a", { href: url, download: "my-voice-data.json" });
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 5000);
}
