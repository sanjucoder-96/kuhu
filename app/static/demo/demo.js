// The demonstration.  Three things that fool a speech app, each to be tried by hand:
// the sound, the calendar and the silence.  The sounds and people here are made up; the
// measuring is the app's own, on the server, and the rule is the app's own rule.
import { call, setLang, state } from "../js/api.js";
import { h } from "../js/dom.js";
import { koel } from "../js/koel.js";
import { MicError, record } from "../js/mic.js";
import { audioContext, unlock } from "../js/sound.js";
import { firstCall, kuhuSays, person, tTestSays } from "./rule.js";
import { average, cut, perform, RATE, speaker } from "./voice.js";

const signed = (v) => `${v > 0.05 ? "+" : v < -0.05 ? "−" : ""}${Math.abs(v).toFixed(1)} dB`;
const LEAST = 1.5; // dB; Kuhu never mentions a smaller change
const act = (id, title, text, ...body) => h("section", { class: "act", id, "aria-labelledby": `${id}-title` }, h("header", {}, h("h2", { id: `${id}-title` }, title), text.map((p) => h("p", {}, p))), body);

/* ------------------------------------------------------------------ 1. the sound */

const TRICKS = [
  ["stronger", "Speak 5 dB stronger", "The only one that changes the voice"],
  ["pauses", "Pause longer", "As on a slow morning"],
  ["fan", "Switch on a fan", "Close to the phone"],
  ["person", "Let someone else talk", "From the next room"],
  ["door", "Slam a door", "Once, in a pause"],
  ["call", "Let the phone even it out", "As it does for calls"],
];
const WHY = {
  very_noisy: "There is too much noise.", noisy: "There is background noise.", processed: "The phone changes loudness by itself.", other_voice: "Somebody else is speaking.", sudden_noise: "A sudden sound got in the way.",
  room_changed: "The room changed meanwhile.", clipped: "The microphone was overloaded.", no_speech: "No speech was found.",
};
/** Where a change in dB sits on the wire. */
const FROM = -4, TO = 10, place = (v) => `${((Math.max(FROM, Math.min(TO, v)) - FROM) / (TO - FROM)) * 100}%`;
const put = (node, v) => { node.style.left = place(v); return node; };

function soundAct() {
  const tricks = new Set(), tried = new Map(), bird = koel("rest");
  let pieces = speaker(), usual = null, shown = null, asked = 0, playing = null, mine = false;

  const pin = h("span", { class: "pin" }, h("i", {}), h("span", {}, "Simple app"));
  const truth = h("span", { class: "truth" }, h("i", {}), h("span", {}, "Truth"));
  const perch = h("span", { class: "bird" }, bird.node, h("span", { class: "says" }, "Kuhu"));
  const wire = h("div", { class: "wire", "aria-hidden": "true" }, [-4, -2, 0, 2, 4, 6, 8, 10].map((v) => put(h("span", { class: "notch" }, v > 0 ? `+${v}` : v < 0 ? `−${-v}` : "0"), v)), truth, pin, perch);
  const picture = h("canvas", { class: "wave", "aria-hidden": "true" });
  const cell = (name, look) => { const value = h("b", { class: "value" }, "…"), verdict = h("span", { class: "judged" }); return { node: h("div", { class: `read ${look}` }, h("span", { class: "who" }, name), value, verdict), value, verdict }; };
  const real = cell("The truth", "is-truth"), simple = cell("A simple app: average level", "is-simple"), kuhu = cell("Kuhu", "is-kuhu");
  const tally = h("p", { class: "tally" }), spoken = h("p", { class: "hide", role: "status" });
  const listen = h("button", { type: "button", class: "press", onclick: play }, "Hear it");
  const own = h("button", { type: "button", class: "press", onclick: useMine }, "Use my own voice");
  const chips = TRICKS.map(([name, title, note]) => h("button", { type: "button", class: "trick", "aria-pressed": "false", onclick: (e) => {
    tricks.has(name) ? tricks.delete(name) : tricks.add(name);
    e.currentTarget.setAttribute("aria-pressed", String(tricks.has(name)));
    update();
  } }, h("b", {}, title), h("span", {}, note)));

  const measure = (r) => call("POST", `/api/demo/measure?processing=${r.processing}`, wav(r.sound), { tries: 2 });

  async function update() {
    const turn = ++asked;
    stop();
    shown = perform(pieces, tricks);
    draw(picture, shown);
    put(truth, shown.truth);
    try {
      if (!usual) {
        const plain = perform(pieces, new Set());
        const got = await measure(plain);
        if (got.values.loudness_db === null) return trouble(got.problems);
        usual = { simple: average(plain.sound), kuhu: got.values.loudness_db };
      }
      const got = tricks.size ? await measure(shown) : { values: { loudness_db: usual.kuhu }, problems: [] };
      if (turn === asked) tell(got);
    } catch (error) {
      if (turn !== asked) return;
      kuhu.value.textContent = "…";
      kuhu.verdict.textContent = error.code === "slow_down" ? "That was a lot of tries. Wait a few minutes." : "The server could not be reached. Try again.";
    }
  }

  function tell(got) {
    const right = (v) => Math.abs(v - shown.truth) <= LEAST, says = (v) => (Math.abs(v) < LEAST ? "“No change”" : v > 0 ? "“Your voice got stronger”" : "“Your voice got weaker”");
    const s = average(shown.sound) - usual.simple, k = got.values.loudness_db === null ? null : got.values.loudness_db - usual.kuhu;
    real.value.textContent = shown.truth ? signed(shown.truth) : "No change";
    real.verdict.textContent = shown.truth ? "It really is stronger" : "It is the very same voice";
    simple.value.textContent = signed(s);
    simple.verdict.replaceChildren(h("i", { class: right(s) ? "ok" : "no" }, right(s) ? "Right. " : "Fooled. "), says(s));
    kuhu.value.textContent = k === null ? "No number" : signed(k);
    kuhu.verdict.replaceChildren(...(k === null ? [h("i", { class: "aside" }, "Not fooled. "), WHY[got.problems[0]] ?? ""] : [h("i", { class: right(k) ? "ok" : "no" }, right(k) ? "Right. " : "Fooled. "), says(k)]));
    put(pin, s);
    perch.classList.toggle("silent", k === null);
    if (k !== null) put(perch, k);
    bird.pose(k === null ? "listen" : "rest");
    if (tricks.size) tried.set([...tricks].sort().join() + mine, [right(s), k === null ? null : right(k)]);
    const all = [...tried.values()], fooled = [all.filter(([a]) => !a).length, all.filter(([, b]) => b === false).length], none = all.filter(([, b]) => b === null).length;
    tally.textContent = all.length ? `${all.length} of 63 combinations tried. Simple app fooled: ${fooled[0]}. Kuhu fooled: ${fooled[1]}. Kuhu gave no number: ${none}.` : "Switch on a trick, or several.";
    spoken.textContent = `Truth: ${real.value.textContent}. Simple app: ${simple.value.textContent}, ${right(s) ? "right" : "fooled"}. Kuhu: ${kuhu.value.textContent}${k === null ? `, ${WHY[got.problems[0]] ?? ""}` : right(k) ? ", right" : ", fooled"}.`;
  }

  function trouble(problems) {
    kuhu.value.textContent = "No number";
    kuhu.verdict.textContent = `${WHY[problems[0]] ?? ""} Record again in a quieter moment.`;
  }

  function stop() {
    playing?.stop();
    playing = null;
    listen.textContent = "Hear it";
  }
  async function play() {
    if (playing) return stop();
    unlock();
    const context = audioContext(), buffer = context.createBuffer(1, shown.sound.length, RATE), source = context.createBufferSource();
    buffer.copyToChannel(shown.sound, 0);
    source.buffer = buffer;
    source.connect(context.destination);
    source.onended = () => { if (playing === source) stop(); };
    source.start();
    playing = source;
    listen.textContent = "Stop";
  }

  async function useMine() {
    if (mine) { mine = false; pieces = speaker(); usual = null; own.textContent = "Use my own voice"; return update(); }
    unlock();
    stop();
    own.disabled = true;
    own.textContent = "Wait for the quiet moment…";
    try {
      const got = await record({ maxSeconds: 12, quietSeconds: 2, onReady: () => { own.textContent = "Say two or three short sentences"; } });
      const found = cut(unwav(await got.wav.arrayBuffer()));
      if (found.length < 2) throw new MicError("no_speech");
      pieces = found;
      mine = true;
      usual = null;
      own.textContent = "Back to the made-up voice";
      await update();
    } catch (error) {
      if (!(error instanceof MicError)) throw error;
      own.textContent = "Use my own voice";
      kuhu.verdict.textContent = state.words[error.message] ?? "Two sentences with a short pause between them are needed.";
    } finally { own.disabled = false; }
  }

  addEventListener("resize", () => shown && draw(picture, shown));
  queueMicrotask(update);
  return act("sound", "Fool the ear", ["A voice was recorded on the first day. Today it is recorded again. Did it change? Add tricks and compare what two apps say."],
    h("div", { class: "ear" }, wire, picture, h("div", { class: "readouts" }, real.node, simple.node, kuhu.node), h("div", { class: "tricks", role: "group", "aria-label": "Tricks" }, chips),
      h("div", { class: "presses" }, listen, own), tally, spoken),
    h("p", { class: "note" }, "The voice, the fan and the rest are made up in your browser, and so is the phone that evens things out. The measuring is Kuhu's own: the sound goes to this Kuhu server, is measured and is dropped. An error of up to 1.5 dB counts as right."));
}

function draw(canvas, { voice, added, sound }) {
  const ratio = devicePixelRatio || 1, W = canvas.clientWidth, H = canvas.clientHeight, g = canvas.getContext("2d");
  canvas.width = W * ratio;
  canvas.height = H * ratio;
  g.scale(ratio, ratio);
  const bars = Math.floor(W / 5), each = sound.length / bars;
  const most = (x, i) => { let top = 0; for (let j = Math.floor(i * each); j < (i + 1) * each; j += 3) top = Math.max(top, Math.abs(x[j])); return top; };
  for (const [x, colour] of [[added, "#8f99cf"], [voice, "#ffc67d"]]) {
    g.fillStyle = colour;
    for (let i = 0; i < bars; i++) { const tall = Math.min(1, most(x, i) * 2.6) ** 0.7 * H; if (tall > 1) { g.beginPath(); g.roundRect(i * 5, (H - tall) / 2, 3, tall, 1.5); g.fill(); } }
  }
}

function wav(x) {
  const view = new DataView(new ArrayBuffer(44 + x.length * 2)), text = (at, s) => [...s].forEach((c, i) => view.setUint8(at + i, c.charCodeAt(0)));
  text(0, "RIFF"); text(8, "WAVEfmt "); text(36, "data");
  [[4, 36 + x.length * 2], [16, 16], [24, RATE], [28, RATE * 2], [40, x.length * 2]].forEach(([at, v]) => view.setUint32(at, v, true));
  [[20, 1], [22, 1], [32, 2], [34, 16]].forEach(([at, v]) => view.setUint16(at, v, true));
  x.forEach((s, i) => view.setInt16(44 + i * 2, Math.max(-1, Math.min(1, s)) * 32767, true));
  return new Blob([view.buffer], { type: "audio/wav" });
}
const unwav = (buffer) => Float32Array.from(new Int16Array(buffer, 44), (s) => s / 32768);

/* --------------------------------------------------------------- 2. the calendar */

function calendarAct() {
  const set = { alike: 0.3, step: 0 };
  let days = null, running = 0;
  const chart = h("div", { class: "month" }), crowds = h("div", { class: "crowds" }), words = h("p", { class: "tally", role: "status" });
  const group = (name, label, options) => h("fieldset", {}, h("legend", {}, label), options.map(([value, text]) => h("label", { class: "option" },
    h("input", { type: "radio", name, checked: set[name] === value, onchange: () => { set[name] = value; one(); crowds.replaceChildren(); words.textContent = ""; } }), h("span", {}, text))));

  function one() {
    days = person(set);
    const W = 640, H = 230, low = -9, high = 15, x = (i) => 24 + (i / 30) * (W - 48), y = (v) => H - 26 - ((Math.max(low, Math.min(high, v)) - low) / (high - low)) * (H - 70);
    const calls = [["t‑test", firstCall(tTestSays, days), "is-simple"], ["Kuhu", firstCall(kuhuSays, days), "is-kuhu"]];
    chart.replaceChildren(h("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": `Loudness on 31 days. ${calls.map(([n, d]) => (d ? `${n} announces a change on day ${d}` : `${n} says nothing`)).join(". ")}.` },
      h("rect", { class: "learn", x: x(0) - 10, y: 30, width: x(7) - x(0) + 20, height: H - 56, rx: 10 }), h("text", { x: x(0) - 4, y: 22 }, "learning the usual"),
      set.step ? [h("line", { class: "step", x1: x(7.5), x2: x(7.5), y1: 30, y2: H - 26 }), h("text", { x: x(7.5) + 8, y: 22 }, `really ${set.step} dB stronger from here`)] : null,
      days.map((v, i) => h("circle", { class: "day", cx: x(i), cy: y(v), r: 6 })),
      calls.map(([name, d, look], i) => (d ? h("g", { class: `flag ${look}` }, h("line", { x1: x(d - 1), x2: x(d - 1), y1: 42 + i * 26, y2: y(days[d - 1]) - 8 }), h("text", { x: x(d - 1) + (d > 22 ? -8 : 8), y: 50 + i * 26, "text-anchor": d > 22 ? "end" : "start" }, `${name}: “changed”`)) : null)),
      h("text", { x: x(0) - 4, y: H - 4 }, "day 1"), h("text", { x: x(30), y: H - 4, "text-anchor": "end" }, "day 31")),
    h("p", {}, calls.map(([name, d], i) => [i ? " " : null, h("b", {}, `${name}: `), d ? `announces a change on day ${d}${set.step ? "." : ", and is wrong."}` : set.step ? "has not noticed yet." : "stays quiet, and is right."])));
  }

  async function hundred() {
    const mine = ++running, called = [0, 0], says = [tTestSays, kuhuSays], look = ["is-simple", "is-kuhu"], bad = set.step === 0, set0 = { ...set };
    const dots = says.map(() => Array.from({ length: 100 }, () => h("i", {})));
    const counts = says.map(() => h("b", { class: "value" }, "0"));
    crowds.replaceChildren(...says.map((_, r) => h("div", { class: `crowd ${look[r]}${bad ? " bad" : ""}` }, h("span", { class: "who" }, ["A t‑test after each visit", "Kuhu"][r]), h("span", {}, counts[r], " of 100"), h("div", { class: "heads", "aria-hidden": "true" }, dots[r]))));
    for (let n = 0; n < 100; n++) {
      const them = person(set0);
      says.forEach((rule, r) => { if (firstCall(rule, them)) { dots[r][called[r]].className = "on"; counts[r].textContent = ++called[r]; } });
      if (n % 5 === 4) await new Promise((done) => setTimeout(done, matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : 45));
      if (mine !== running) return;
    }
    words.textContent = bad ? `Nobody's voice changed. The t‑test told ${called[0]} of 100 people that it did, Kuhu ${called[1]}.` : `Everybody's voice changed. After 23 more check-ins the t‑test had noticed ${called[0]} of 100, Kuhu ${called[1]}.`;
  }

  queueMicrotask(one);
  return act("calendar", "Fool the calendar", ["Loudness differs from day to day, and a good day often follows a good day. Look at the numbers every day and sooner or later they seem to show something. A tracker that only asks “is it different by now?” is fooled this way."],
    h("div", { class: "calendar" }, h("div", { class: "options" }, group("step", "What really happens", [[0, "Nothing"], [3, "3 dB stronger"], [5, "5 dB stronger"], [8, "8 dB stronger"]]), group("alike", "Is a day like the day before?", [[0, "Not at all"], [0.3, "A little"], [0.6, "A lot"]])),
      chart, h("div", { class: "presses" }, h("button", { type: "button", class: "press", onclick: () => { one(); } }, "Another person"), h("button", { type: "button", class: "press strong", onclick: hundred }, "A month for 100 people")), crowds, words),
    h("p", { class: "note" }, "These are simulated people, whose loudness varies by 2 dB (standard deviation) from day to day. The rule is the one in the app; a test keeps the two the same. Kuhu pays for its quiet: choose 3 dB and see how many real changes it has not noticed after a month."));
}

/* ---------------------------------------------------------------- 3. the silence */

const FIXED = 1.5, KUHU = 3, STARTS = 1.2, THINKS = 2.4; // seconds
function silenceAct() {
  let speaking = false, since = 0, timer = null, ended = [true, true], thought = null, dropped = 0;
  const lane = (name, look) => { const fill = h("span", { class: "part" }), line = h("p", { class: "line-said" }, ""); return { node: h("div", { class: `lane ${look}` }, h("span", { class: "who" }, name), h("div", { class: "wait", "aria-hidden": "true" }, fill), line), fill, line }; };
  const fixed = lane(`An assistant that waits ${FIXED} s`, "is-simple"), kuhu = lane(`Kuhu, for someone who pauses for up to 1.8 s: waits ${KUHU} s`, "is-kuhu");
  const button = h("button", { type: "button", class: "press strong speaks", onclick: tap }, "Start speaking");
  const said = h("p", { class: "tally", role: "status" }, "Press to speak, press again to pause, and take as long as you like between words.");

  function tap() {
    if (speaking) { speaking = false; since = performance.now(); button.textContent = "Go on speaking"; timer ??= setInterval(tick, 50); return; }
    if (ended[0] && ended[1]) { ended = [false, false]; dropped = 0; thought = null; fixed.line.textContent = kuhu.line.textContent = "listening"; said.textContent = "You are speaking. Press to pause."; }
    speaking = true;
    if (thought !== null && !ended[1]) { dropped += 1; thought = null; kuhu.line.textContent = "drops its half-made answer and goes on listening"; }
    button.textContent = "Pause";
    for (const l of [fixed, kuhu]) l.fill.style.width = "0%";
  }
  function tick() {
    if (speaking) return;
    const quiet = (performance.now() - since) / 1000;
    if (!ended[0]) {
      fixed.fill.style.width = `${Math.min(1, quiet / FIXED) * 100}%`;
      if (quiet >= FIXED) { ended[0] = true; fixed.line.textContent = "“Thank you. I will answer that now.”"; said.textContent = "The first assistant thinks that you have finished. Were you? Go on speaking."; }
    }
    if (!ended[1]) {
      kuhu.fill.style.width = `${Math.min(1, quiet / KUHU) * 100}%`;
      if (quiet >= STARTS && thought === null) { thought = since + STARTS * 1000; kuhu.line.textContent = "already thinks of an answer, in case you have finished"; }
      if (quiet >= KUHU) {
        ended[1] = true;
        const left = Math.max(0, STARTS + THINKS - KUHU);
        kuhu.line.textContent = `takes your turn as finished, and answers ${left.toFixed(1)} s later instead of ${THINKS} s${dropped ? `. It dropped ${dropped} half-made ${dropped === 1 ? "answer" : "answers"} on the way` : ""}`;
        said.textContent = `After a silence of ${KUHU} s even Kuhu takes it that you have finished.`;
        clearInterval(timer);
        timer = null;
        button.textContent = "Start again";
      }
    }
  }
  return act("silence", "Fool the silence", ["Parkinson's can put long pauses inside a sentence. An assistant that takes silence for the end answers too early, and the person gives up. Say something slowly, and pause where it is hard."],
    h("div", { class: "silence" }, button, fixed.node, kuhu.node, said),
    h("p", { class: "note" }, `A drawing of the timing only: nothing is recorded, and nobody thinks here. In the app the wait is learnt from the longest pauses in the person's own reading. The ${THINKS} s of thinking are an assumption, not a measured time of Sarvam's service.`));
}

/* -------------------------------------------------------------------------- page */

await setLang("en").catch(() => {}); // the words for microphone trouble
document.getElementById("app").replaceChildren(h("div", { class: "demo" },
  h("header", { class: "top" }, h("a", { class: "back", href: "/" }, "Kuhu"), h("h1", {}, "Try to fool it"),
    h("p", { class: "lead" }, "Kuhu tells people with Parkinson's how their voice is doing. A slammed door, a fan or a helpful phone can make such an app say something untrue. Here you may try.")),
  soundAct(), calendarAct(), silenceAct(),
  h("footer", {}, h("h2", {}, "What this does not show"), h("p", {}, "That Kuhu is hard to fool does not mean that it helps. Nobody has yet tested whether practising with it does anyone good."),
    h("p", { class: "links" }, h("a", { href: "/evidence/" }, "How far the proof reaches"), h("a", { href: "/check/" }, "Check this phone"), h("a", { href: "/" }, "Practise")))));
document.documentElement.dataset.ready = "1";
if (location.hash) document.getElementById(location.hash.slice(1))?.scrollIntoView();
