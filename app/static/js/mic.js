// Microphone -> 16 kHz mono WAV, with the browser's own voice processing switched off.
//
// Automatic gain control can hide a real change in loudness completely (bench/browser.py), so
// we ask for it to be off, read back what the browser says it did, and pass that on.
// The server decides what may be scored.
import { audioContext, freshContext } from "./sound.js";

const RATE = 16000;
const READY_S = 0.7; // a quiet moment first, so the room's own noise can be measured

export class MicError extends Error {}

/**
 * "off": the browser confirms that all three are off.
 * "unverified": it confirms what it can (Safari knows only echo cancellation, and switching
 *   that off also ends its gain control, but it does not say so).  The server then scores
 *   loudness only while the room's own level stays steady.
 * "on": something is on.   "unknown": it says nothing.
 */
export function processingState(settings) {
  const flags = [settings.echoCancellation, settings.autoGainControl, settings.noiseSuppression, settings.voiceIsolation];
  const off = (f) => f === false || f === "none";
  if (flags.some((f) => f !== undefined && !off(f))) return "on";
  if (flags.slice(0, 3).every(off)) return "off";
  return off(flags[0]) ? "unverified" : "unknown";
}

/** Pages opened inside WhatsApp, Instagram and the like often have no microphone at all. */
export const insideAnotherApp = (agent = navigator.userAgent) => /FBAN|FBAV|Instagram|WhatsApp|Line\/|; wv\)/.test(agent);

const db = (power) => 10 * Math.log10(power + 1e-12);

async function openMic() {
  if (!window.isSecureContext) throw new MicError("mic_insecure");
  if (!navigator.mediaDevices?.getUserMedia) throw new MicError(insideAnotherApp() ? "mic_in_app" : "mic_missing");
  try {
    if (navigator.audioSession) navigator.audioSession.type = "play-and-record";
    return await navigator.mediaDevices.getUserMedia({
      audio: { channelCount: 1, echoCancellation: false, autoGainControl: false, noiseSuppression: false, voiceIsolation: false },
    });
  } catch (error) {
    const codes = { NotAllowedError: insideAnotherApp() ? "mic_in_app" : "mic_denied", SecurityError: "mic_denied", NotFoundError: "mic_missing", OverconstrainedError: "mic_missing" };
    throw new MicError(codes[error.name] || "mic_failed");
  }
}

const within = (promise, ms) => Promise.race([promise, new Promise((_, fail) => setTimeout(() => fail(new MicError("mic_failed")), ms))]);

/** Raw blocks of samples from the stream: a worklet, or the older way where that is missing. */
async function listen(context, stream, onBlock) {
  const source = context.createMediaStreamSource(stream);
  const mute = context.createGain();
  mute.gain.value = 0;
  let tap;
  if (context.audioWorklet) {
    await context.audioWorklet.addModule(new URL("./pcm-worklet.js", import.meta.url));
    tap = new AudioWorkletNode(context, "pcm-tap");
    tap.port.onmessage = ({ data }) => onBlock(data);
  } else {
    tap = context.createScriptProcessor(2048, 1, 1);
    tap.onaudioprocess = (e) => onBlock(e.inputBuffer.getChannelData(0).slice());
  }
  source.connect(tap);
  tap.connect(mute);
  mute.connect(context.destination);
  return () => {
    if (tap.port) tap.port.onmessage = null;
    else tap.onaudioprocess = null;
    source.disconnect();
    tap.disconnect();
    mute.disconnect();
  };
}

/**
 * Record until the person stops speaking, taps stop, or time runs out.
 * onReady: the person may start.  onLevel(dB, isVoice): the live level, about 25 times a second.
 * onBlock(samples, rate, seconds): the raw sound, for pictures of it.
 * onPause(makeWav): the person has been silent for ``pauseAfter`` seconds but is not cut off yet.
 */
export async function record({ quietSeconds = 2.5, maxSeconds = 55, pauseAfter = 1.1, onReady = () => {}, onLevel = () => {}, onBlock, onPause, signal }) {
  const stream = await openMic();
  const track = stream.getAudioTracks()[0];
  let context = audioContext();
  let stopListening = () => {};
  const chunks = [];
  const count = { samples: 0, clipped: 0 };
  let interrupted = false;
  const settings = track.getSettings?.() ?? {};

  try {
    await within(context.resume(), 1500).catch(() => {});
    if (context.state !== "running") {
      context = freshContext();
      await within(context.resume(), 3000);
    }
    await new Promise((resolve, reject) => {
      const rate = context.sampleRate;
      const began = performance.now();
      const quiet = [];
      let floor = 0;
      let ready = false;
      let spoke = 0;
      let lastVoice = 0;
      let paused = false;
      let done = false;
      let heardAnything = false;
      const finish = (error) => {
        if (done) return;
        done = true;
        clearInterval(watch);
        document.removeEventListener("visibilitychange", hidden);
        context.removeEventListener("statechange", stalled);
        error ? reject(error) : resolve();
      };
      const cut = () => { interrupted = true; finish(new MicError("cut_off")); };
      const hidden = () => document.hidden && cut(); // a call, another app, the lock button
      const stalled = () => context.state !== "running" && cut(); // iPhone: "interrupted" by a call or Siri
      document.addEventListener("visibilitychange", hidden);
      context.addEventListener("statechange", stalled);
      track.addEventListener("ended", cut); // unplugged, or permission taken back
      track.addEventListener("mute", () => setTimeout(() => track.muted && cut(), 400));
      signal?.addEventListener("abort", () => (count.samples ? finish() : finish(new MicError("cut_off"))));
      // the sound path can stop without any event: compare with the clock
      const watch = setInterval(() => {
        const behind = (performance.now() - began) / 1000 - count.samples / rate;
        if (!count.samples && behind > 4) finish(new MicError("mic_failed"));
        else if (count.samples && behind > 2.5) cut();
      }, 500);

      listen(context, stream, (data) => {
        if (done) return;
        chunks.push(data);
        count.samples += data.length;
        const now = count.samples / rate;
        let sum = 0;
        for (const s of data) {
          sum += s * s;
          if (s >= 0.985 || s <= -0.985) count.clipped += 1;
        }
        const level = db(sum / data.length);
        if (sum > 0) heardAnything = true;
        if (!ready) {
          if (now > 0.15 && heardAnything) quiet.push(level); // the first blocks can be start-up silence
          if (now > 3 && !heardAnything) return finish(new MicError("mic_silent"));
          if (now < READY_S || !heardAnything) return;
          ready = true;
          floor = Math.max(-75, quiet.sort((a, b) => a - b)[quiet.length >> 1] ?? -75);
          navigator.vibrate?.(40);
          onReady();
          return;
        }
        const voice = level > floor + 9;
        if (voice) {
          spoke += data.length / rate;
          lastVoice = now;
          paused = false;
        }
        onLevel(level, voice);
        onBlock?.(data, rate, now);
        const silent = now - lastVoice;
        if (onPause && !paused && spoke > 0.6 && silent > pauseAfter && silent < quietSeconds - 0.3) {
          paused = true;
          onPause(() => toWav(chunks, count.samples, rate));
        }
        const waitedInVain = spoke < 0.2 && now > 12;
        if ((spoke > 0.3 && silent > quietSeconds) || now > maxSeconds || waitedInVain) finish();
      }).then((stop) => { stopListening = stop; if (done) stop(); }, () => finish(new MicError("mic_failed")));
    });
  } finally {
    stopListening();
    stream.getTracks().forEach((s) => s.stop());
    if (navigator.audioSession) navigator.audioSession.type = "playback";
  }
  return {
    wav: toWav(chunks, count.samples, context.sampleRate), processing: processingState(settings), interrupted,
    clipped: count.samples ? count.clipped / count.samples : 0, device: `${track.label}|${context.sampleRate}|${navigator.platform || ""}`,
    details: { settings, rate: context.sampleRate, worklet: Boolean(context.audioWorklet) },
  };
}

function toWav(chunks, length, rate) {
  const all = new Float32Array(length);
  let at = 0;
  for (const c of chunks) {
    if (at + c.length > length) break;
    all.set(c, at);
    at += c.length;
  }
  return encode(resample(all, rate));
}

const gcd = (a, b) => (b ? gcd(b, a % b) : a);
const tables = new Map();

/** Low-pass and resample to 16 kHz: a windowed sinc whose weights are worked out once per rate. */
export function resample(input, from) {
  if (from === RATE) return input;
  const common = gcd(RATE, from);
  const up = RATE / common;
  const down = from / common;
  const cut = Math.min(1, RATE / from) * 0.94;
  const reach = Math.ceil(12 / cut);
  const width = 2 * reach + 1;
  if (!tables.has(from)) {
    const table = new Float32Array(up * width);
    for (let phase = 0; phase < up; phase++) {
      let total = 0;
      for (let k = 0; k < width; k++) {
        const distance = k - reach - phase / up;
        const x = distance * cut;
        const sinc = x === 0 ? 1 : Math.sin(Math.PI * x) / (Math.PI * x);
        const w = Math.abs(distance) >= reach ? 0 : sinc * (0.5 + 0.5 * Math.cos((Math.PI * distance) / reach));
        table[phase * width + k] = w;
        total += w;
      }
      for (let k = 0; k < width; k++) table[phase * width + k] /= total;
    }
    tables.set(from, table);
  }
  const table = tables.get(from);
  const out = new Float32Array(Math.floor((input.length * up) / down));
  for (let i = 0; i < out.length; i++) {
    const position = i * down;
    const first = Math.floor(position / up) - reach;
    const row = (position % up) * width;
    let sum = 0;
    for (let k = Math.max(0, -first); k < width && first + k < input.length; k++) sum += input[first + k] * table[row + k];
    out[i] = sum;
  }
  return out;
}

function encode(samples) {
  const view = new DataView(new ArrayBuffer(44 + samples.length * 2));
  const text = (at, s) => [...s].forEach((c, i) => view.setUint8(at + i, c.charCodeAt(0)));
  text(0, "RIFF");
  view.setUint32(4, 36 + samples.length * 2, true);
  text(8, "WAVEfmt ");
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true);
  view.setUint16(22, 1, true);
  view.setUint32(24, RATE, true);
  view.setUint32(28, RATE * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  text(36, "data");
  view.setUint32(40, samples.length * 2, true);
  for (let i = 0; i < samples.length; i++) view.setInt16(44 + i * 2, Math.max(-1, Math.min(1, samples[i])) * 32767, true);
  return new Blob([view.buffer], { type: "audio/wav" });
}

/**
 * How strong the voice is just now, on the scale of the server's loudness: it follows the strong
 * part of the words, not every gap.  On 30 real recordings it sat 0.6 dB below the final
 * measure in the middle (SD 0.8).  For the picture only.
 */
export function follower() {
  let level = null;
  return (db, voice) => {
    if (level === null) level = voice ? db : null;
    else if (db > level) level += 0.3 * (db - level);
    else level += 0.02 * (Math.max(db, level - 12) - level);
    return level === null ? null : level + 1.2;
  };
}

/** Keep the screen on during practice, where the phone allows it. */
export function stayAwake() {
  let lock;
  let over = false;
  const ask = async () => {
    try {
      if (!over && !document.hidden) lock = await navigator.wakeLock?.request("screen");
    } catch { /* low battery or not supported: the screen may dim, nothing is lost */ }
  };
  document.addEventListener("visibilitychange", ask);
  ask();
  return () => {
    over = true;
    document.removeEventListener("visibilitychange", ask);
    lock?.release().catch(() => {});
  };
}
