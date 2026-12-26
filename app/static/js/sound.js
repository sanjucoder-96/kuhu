// Everything that comes out of the loudspeaker, and the one audio context.
//
// iPhones let a page make sound or open the microphone's audio path only from within a tap.
// ``unlock`` is called by the first tap of a visit; the player and the context it wakes are
// then used for the whole visit, also where no tap is involved (hands-free practice).
import { call, state, t } from "./api.js";
import { tell } from "./dom.js";

// an empty sound: 44 bytes of header and one silent sample
const silence = () => URL.createObjectURL(new Blob([Uint8Array.from(atob("UklGRiYAAABXQVZFZm10IBAAAAABAAEAQB8AAIA+AAACABAAZGF0YQIAAAAAAA=="), (c) => c.charCodeAt(0))], { type: "audio/wav" }));
let player;
let context;
let turn = 0; // every new sound, and every hush, makes the older ones void
let ended = -Infinity; // when the app last fell silent, on the clock of performance.now()

const RINGS_MS = 350; // a living room needs this long to swallow the last word

export function unlock() {
  if (!player) {
    player = new Audio();
    player.src = silence();
    player.play().catch(() => {});
  }
  audioContext().resume().catch(() => {});
}

export function audioContext() {
  if (!context || context.state === "closed") context = new (window.AudioContext || window.webkitAudioContext)();
  return context;
}

/** Forget the context: after a phone call or a new headset it may never run again. */
export function freshContext() {
  context?.close().catch(() => {});
  context = null;
  return audioContext();
}

export function hush() {
  turn += 1;
  if ((player && !player.paused) || window.speechSynthesis?.speaking) ended = performance.now();
  if (player && !player.paused) player.pause();
  window.speechSynthesis?.cancel();
}

/**
 * When the app's own voice ended, and from when on a microphone no longer hears it: the loudspeaker is late
 * (wireless ones by a quarter of a second and more), and then the room still rings.
 */
export function ownVoice() {
  const late = 1000 * Math.min(0.6, (context?.outputLatency || 0) + (context?.baseLatency || 0));
  return { ended, gone: ended + late + RINGS_MS };
}

/** Read text aloud: Sarvam when it is there, otherwise a voice on this device. */
export async function speak(text, { quiet = false } = {}) {
  hush();
  const mine = turn;
  if (state.sarvam && state.me) {
    try {
      const url = URL.createObjectURL(await call("POST", "/api/voice", { text }, { seconds: 15 }));
      if (mine !== turn) return void URL.revokeObjectURL(url); // something else began meanwhile
      player ??= new Audio();
      player.src = url;
      const over = new Promise((done) => { player.onended = player.onerror = player.onpause = done; });
      await player.play();
      await over;
      ended = performance.now();
      URL.revokeObjectURL(url);
      return mine === turn;
    } catch { /* fall through to the device's voice */ }
    if (mine !== turn) return false;
  }
  const synth = window.speechSynthesis;
  const voice = synth?.getVoices().find((v) => v.lang.toLowerCase().replace("_", "-").startsWith(state.lang));
  if (!voice) {
    if (!quiet) tell(t("no_voice"));
    return false;
  }
  return new Promise((done) => {
    const line = new SpeechSynthesisUtterance(text);
    line.voice = voice;
    line.lang = voice.lang;
    line.rate = 0.88;
    const end = () => {
      if (mine === turn) ended = performance.now();
      done(mine === turn);
    };
    line.onend = line.onerror = end;
    setTimeout(end, 4000 + text.length * 160); // some browsers never say that they have finished
    synth.speak(line);
  });
}
