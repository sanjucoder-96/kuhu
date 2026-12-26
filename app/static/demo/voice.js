// A made-up voice, and the tricks that fool a loudness meter.  Everything here is arithmetic on
// samples; the measuring is done by the server with the app's own code.

export const RATE = 16000;
const at = (seconds) => Math.round(seconds * RATE);
export const db = (power) => 10 * Math.log10(power + 1e-12);
const gain = (decibel) => 10 ** (decibel / 20);

/** The same noise every time, so that a trick gives the same answer twice. */
function dice(seed) {
  let s = seed >>> 0;
  return () => { s = (Math.imul(s, 1664525) + 1013904223) >>> 0; return s / 2147483648 - 1; };
}

const VOWELS = { a: [730, 1190, 2500], i: [300, 2250, 2950], u: [330, 880, 2300], e: [500, 1850, 2550], o: [480, 900, 2450] };

/** Buzz shaped by the mouth: harmonics of a gliding pitch, louder near the vowel's resonances. */
function phrase(vowels, pitch, seed) {
  const each = 0.23, x = new Float32Array(at(vowels.length * each)), noise = dice(seed);
  let turn = 0;
  for (let i = 0; i < x.length; i++) {
    const t = i / RATE, where = t / each, n = Math.min(vowels.length - 1, Math.floor(where)), part = where - n;
    const f0 = pitch * (1.12 - (0.24 * t) / (x.length / RATE) + 0.07 * Math.sin(2 * Math.PI * 1.7 * t));
    turn += f0 / RATE;
    const open = Math.min(1, Math.min(part, 1 - part) / 0.16), strong = 0.25 + 0.75 * open * (n % 2 ? 0.8 : 1);
    let sample = 0;
    for (let k = 1; k * f0 < 3600; k++) {
      let shape = 0.02;
      VOWELS[vowels[n]].forEach((f, j) => { shape += [1, 0.55, 0.28][j] / (1 + ((k * f0 - f) / (90 + 40 * j)) ** 2); });
      sample += (shape / Math.sqrt(k)) * Math.sin(2 * Math.PI * k * turn);
    }
    x[i] = strong * sample + (part < 0.12 ? 0.05 * noise() * (1 - part / 0.12) : 0);
  }
  const edge = at(0.03);
  for (let i = 0; i < edge; i++) { x[i] *= i / edge; x[x.length - 1 - i] *= i / edge; }
  return x;
}

function level(x, target) {
  let power = 0;
  for (const s of x) power += s * s;
  const k = gain(target) / Math.sqrt(power / x.length + 1e-20);
  return x.map((s) => s * k);
}

/** A quiet room: soft noise far below the voice. */
export function room(length, decibel = -68, seed = 7) {
  const noise = dice(seed), k = gain(decibel) * Math.sqrt(3);
  return Float32Array.from({ length }, () => noise() * k);
}

const LINES = [["a", "i", "o", "a", "u"], ["e", "a", "i", "a"], ["o", "a", "e", "u", "a", "i"]];

/** The voice as [phrase, pause, phrase, pause, phrase], still in pieces. */
export function speaker({ pitch = 128, loud = -26, seed = 1 } = {}) {
  return LINES.map((vowels, i) => level(phrase(vowels, pitch, seed + i), loud));
}

/** Pieces with silence between them, and the quiet moment at both ends that the recorder always keeps. */
export function lay(pieces, pause, lead = 0.9, tail = 0.9) {
  const length = at(lead) + pieces.reduce((n, p) => n + p.length, 0) + at(pause) * (pieces.length - 1) + at(tail);
  const x = new Float32Array(length), pauses = [];
  let i = at(lead);
  pieces.forEach((p, n) => {
    x.set(p, i);
    i += p.length;
    if (n < pieces.length - 1) { pauses.push([i, i + at(pause)]); i += at(pause); }
  });
  return { x, pauses };
}

/** Find the phrases in a real recording, so that its pauses can be made longer too. */
export function cut(x) {
  const step = at(0.02), levels = [];
  for (let i = 0; i + step <= x.length; i += step) { let p = 0; for (let j = i; j < i + step; j++) p += x[j] * x[j]; levels.push(db(p / step)); }
  const sorted = [...levels].sort((a, b) => a - b), top = sorted[Math.floor(sorted.length * 0.95)], floor = sorted[Math.floor(sorted.length * 0.1)];
  const edge = Math.max(top - 24, floor + 6), pieces = [];
  let from = null, last = 0;
  levels.forEach((l, i) => {
    if (l > edge) { from ??= i; last = i; }
    else if (from !== null && i - last > 12) { pieces.push([from, last]); from = null; }
  });
  if (from !== null) pieces.push([from, last]);
  return pieces.filter(([a, b]) => b - a > 6).map(([a, b]) => x.slice(Math.max(0, (a - 3) * step), Math.min(x.length, (b + 4) * step)));
}

const mix = (x, y, from = 0) => { for (let i = 0; i < y.length && from + i < x.length; i++) x[from + i] += y[i]; };

/** A fan: noise with more low tones than high ones, and the hum of its motor. */
function fan(length, decibel) {
  const noise = dice(11), x = new Float32Array(length);
  let slow = 0;
  for (let i = 0; i < length; i++) { slow = 0.93 * slow + 0.07 * noise(); x[i] = slow + 0.012 * Math.sin((2 * Math.PI * 100 * i) / RATE); }
  return level(x, decibel);
}

function door(decibel) {
  const noise = dice(23), x = new Float32Array(at(0.4));
  let slow = 0;
  for (let i = 0; i < x.length; i++) { slow = 0.8 * slow + 0.2 * noise(); x[i] = (slow + 0.5 * Math.sin((2 * Math.PI * 70 * i) / RATE)) * Math.exp(-i / at(0.07)); }
  return level(x, decibel);
}

/** What call software does: follow the voice and turn it towards one fixed level. */
function evenOut(x, target) {
  const out = new Float32Array(x.length), slow = Math.exp(-1 / at(0.25));
  let power = gain(target) ** 2, k = 1;
  for (let i = 0; i < x.length; i++) {
    if (Math.abs(x[i]) > gain(-50)) power = slow * power + (1 - slow) * x[i] * x[i]; // it holds still in silence
    k += (Math.min(gain(24), Math.max(gain(-24), gain(target) / Math.sqrt(power))) - k) * 0.002;
    out[i] = Math.max(-0.98, Math.min(0.98, x[i] * k));
  }
  return out;
}

/** Put the chosen tricks on.  ``clean`` and ``added`` are kept apart for the picture. */
export function perform(pieces, tricks) {
  const has = (name) => tricks.has(name), voice = pieces.map((p) => (has("stronger") ? p.map((s) => s * gain(5)) : p));
  const { x, pauses } = lay(voice, has("pauses") ? 1.6 : 0.45), added = new Float32Array(x.length);
  let loud = 0;
  for (const p of pieces) for (const s of p) loud += s * s;
  const usual = db(loud / pieces.reduce((n, p) => n + p.length, 0));
  if (has("fan")) mix(added, fan(x.length, usual - 5));
  if (has("door")) mix(added, door(usual + 9), pauses[0]?.[0] ?? at(0.9));
  if (has("person")) lay(speaker({ pitch: 205, loud: usual - 2, seed: 5 }), 0.3, 0).x.forEach((s, i, all) => { const j = i + (pauses[0]?.[0] ?? at(1.2)) - at(0.1); if (j < added.length && i < all.length - at(0.9)) added[j] += s; });
  let sound = room(x.length);
  mix(sound, x);
  mix(sound, added);
  if (has("call")) sound = evenOut(sound, usual); // it did so on the first day too, so that day looks the same
  return { sound, voice: x, added, processing: has("call") ? "on" : "off", truth: has("stronger") ? 5 : 0 };
}

/** The average level of the whole recording: what a simple loudness app shows. */
export function average(x) {
  let power = 0;
  for (const s of x) power += s * s;
  return db(power / x.length);
}
