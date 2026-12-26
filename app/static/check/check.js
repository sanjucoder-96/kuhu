// Does this phone change loudness by itself?
//
// Browsers can say that their voice processing is off, and iPhones hardly say anything.  So we
// ask the phone directly: it plays a buzz at two levels, exactly 12 dB apart, and listens to
// itself.  Whatever comes back closer together than that was changed on the way.
// Nothing leaves the phone.  English only: this page is for whoever sets the phone up.
import { applyEase, attempt } from "../js/api.js";
import { dock } from "../js/dock.js";
import { h, icon, pill, show, tell } from "../js/dom.js";
import { MicError, processingState, record } from "../js/mic.js";
import { stage } from "../js/scene.js";
import { audioContext, unlock } from "../js/sound.js";

const STEP_DB = 12;
const SOUND_S = 1.2, GAP_S = 0.5, TIMES = 4; // quiet, strong, quiet, strong ...
const PEAK = 0.7;

/**
 * A voice-like buzz: harmonics between 300 and 3200 Hz, where every phone's loudspeaker works,
 * in syllables.  Voice processing reacts to voices, so a plain tone or hiss would miss it.
 */
function signal(context) {
  const rate = context.sampleRate;
  const buffer = context.createBuffer(1, Math.ceil(TIMES * 2 * (SOUND_S + GAP_S) * rate), rate);
  const out = buffer.getChannelData(0);
  const long = Math.round(SOUND_S * rate);
  const voice = new Float32Array(long);
  let turn = 0;
  for (let n = 0; n < long; n++) {
    const at = n / rate;
    const tone = 150 + 22 * Math.sin(2 * Math.PI * 1.7 * at);
    turn += tone / rate;
    let sum = 0;
    for (let k = 2; k * tone < 3200; k++) if (k * tone > 300) sum += Math.sin(2 * Math.PI * k * turn + k * k * 2.1) / Math.sqrt(k);
    const syllable = 0.25 + 0.75 * Math.sin(Math.PI * 4 * at) ** 2;
    voice[n] = sum * syllable * Math.min(1, n / (0.03 * rate), (long - n) / (0.03 * rate));
  }
  const most = voice.reduce((a, v) => Math.max(a, Math.abs(v)), 0);
  for (let i = 0; i < TIMES * 2; i++) {
    const gain = (i % 2 ? PEAK : PEAK * 10 ** (-STEP_DB / 20)) / most;
    const from = Math.round(i * (SOUND_S + GAP_S) * rate);
    for (let n = 0; n < long; n++) out[from + n] = gain * voice[n];
  }
  return buffer;
}

const mean = (values) => values.reduce((a, b) => a + b, 0) / values.length;
const middle = (values) => [...values].sort((a, b) => a - b)[values.length >> 1];

/** Powers of the quiet and the strong parts, with the room's own noise taken off. */
export function judge(blocks) {
  const period = SOUND_S + GAP_S;
  const part = (from) => (at) => { // which sound is on at this moment, well inside its edges?
    const place = at - from;
    const index = Math.floor(place / period);
    const inside = place - index * period;
    if (place < 0 || index >= TIMES * 2) return null;
    if (inside > 0.25 && inside < 1) return index % 2 ? "strong" : "quiet";
    return inside > SOUND_S + 0.15 && inside < period - 0.05 ? "room" : null;
  };
  let best = null;
  for (let late = 0; late < 1.2; late += 0.04) { // loudspeakers start late, by an unknown time
    const which = part(late);
    const found = { quiet: [], strong: [], room: [] };
    for (const [at, power] of blocks) {
      const kind = which(at);
      if (kind) found[kind].push(power);
    }
    if (!found.room.length || !found.quiet.length || !found.strong.length) continue;
    const [quiet, strong, room] = [mean(found.quiet), mean(found.strong), middle(found.room)]; // sounds: mean power over whole syllables
    const clear = Math.log(strong / room) + Math.log(quiet / room);
    if (!best || clear > best.clear) best = { clear, quiet, strong, room, late };
  }
  if (!best || best.quiet < 2.5 * best.room) return { step: null, over_room_db: best ? 10 * Math.log10(best.quiet / best.room) : null };
  return { step: 10 * Math.log10((best.strong - best.room) / (best.quiet - best.room)), over_room_db: 10 * Math.log10(best.quiet / best.room), late_s: best.late };
}

export async function listenToItself(onReady = () => {}, onAsk = () => {}) {
  const context = audioContext();
  const source = context.createBufferSource();
  source.buffer = signal(context);
  source.connect(context.destination);
  const blocks = [];
  let began = 0;
  const take = await record({
    quietSeconds: 60, maxSeconds: TIMES * 2 * (SOUND_S + GAP_S) + 2.2,
    onAsk, onReady: () => { source.start(); onReady(); },
    onBlock: (data, rate, now) => {
      began ||= now - data.length / rate;
      let sum = 0;
      for (const s of data) sum += s * s;
      blocks.push([now - began - data.length / rate / 2, sum / data.length + 1e-12]);
    },
  });
  source.disconnect();
  return { ...judge(blocks), take };
}

const round = (v) => (v === null || v === undefined ? null : Math.round(v * 10) / 10);

function verdict(step, state) {
  if (step === null) return ["", "Not clear", "The sound did not come back strongly enough over the noise of the room. Turn the volume up to three quarters, find a quieter room, take off headphones and try again."];
  if (Math.abs(step - STEP_DB) <= 2) return ["good", "This phone keeps loudness as it is", state === "off" ? "Loudness practice can be scored here." : "The browser does not confirm it, but the test does. Kuhu still scores with care on this browser."];
  return ["", "This phone changes loudness", `Two sounds 12 dB apart came back ${round(step)} dB apart. Loudness numbers from this phone and browser should not be used. Try another browser, or switch off "voice isolation" and similar settings.`];
}

function page(result) {
  const bar = dock();
  const run = async () => {
    unlock();
    const say = (asks) => bar.busy(asks ? "Choose “Allow” for the microphone" : "Listening to itself. About 16 seconds.");
    say(false);
    try {
      const found = await listenToItself(undefined, say);
      page(found);
    } catch (error) {
      if (!(error instanceof MicError)) throw error;
      page();
      tell({ mic_denied: "The microphone is blocked. Allow it in the browser's settings, then try again.", mic_in_app: "The microphone does not work inside this app. Open this page in Chrome or Safari.",
        mic_silent: "The microphone is on but sends no sound. Close this browser fully and open it again.", mic_insecure: "The microphone needs a secure (https) address." }[error.message] || "The microphone did not start. Close other apps that use it and try again.");
    }
  };
  bar.offer({ text: result ? "Run it again" : "Start the check", act: run, look: "speak" });
  let report = null;
  if (result) {
    const { settings, rate, worklet } = result.take.details;
    const state = processingState(settings);
    const [kind, title, why] = verdict(result.step, state);
    const facts = [
      ["Step heard (12 dB was played)", result.step === null ? "not clear" : `${round(result.step)} dB`], ["Quiet sound above the room", `${round(result.over_room_db)} dB`],
      ["Browser says voice processing is", { off: "off", unverified: "off, as far as it can say", on: "on", unknown: "not known" }[state]],
      ...["autoGainControl", "noiseSuppression", "echoCancellation", "voiceIsolation"].map((n) => [n, String(settings[n] ?? "not reported")]),
      ["Sample rate", `${rate} Hz`], ["Sound path", worklet ? "AudioWorklet" : "ScriptProcessor (older)"], ["Too strong at any moment", result.take.clipped > 0.003 ? "yes" : "no"],
      ["Browser", navigator.userAgent], ["Screen kept on", "wakeLock" in navigator ? "supported" : "not supported"],
    ];
    const copy = pill("Copy this report", () => attempt(async () => {
      await navigator.clipboard.writeText(facts.map((f) => f.join(": ")).join("\n"));
      copy.textContent = "Copied";
    }));
    report = [h("div", { class: `result ${kind}` }, icon(kind ? "check" : result.step === null ? "ear" : "warn"), h("strong", {}, title), h("p", {}, why)),
      h("div", {}, copy), h("details", { class: "report" }, h("summary", {}, "What the report says"), h("table", {}, h("tbody", {}, facts.map(([a, b]) => h("tr", {}, h("th", { scope: "row" }, a), h("td", {}, b))))))];
  }
  show(stage({ kind: "listen", look: "forms", bar }, h("h1", {}, "Check this phone's microphone"), report ?? [
    h("p", {}, "The phone plays a soft and a strong buzz, exactly 12 dB apart, and listens to itself. If they come back closer together, the phone is changing loudness, and practice numbers from it would be wrong."),
    h("p", { class: "soft" }, "Put it on a table in a quiet room, volume at three quarters, no headphones. Nothing is stored or sent.")],
  h("div", {}, h("a", { class: "pill plain back", href: "/" }, icon("back"), h("span", {}, "Back to Kuhu")))));
}

applyEase();
if (document.getElementById("app")) page();
