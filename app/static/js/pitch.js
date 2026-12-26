// The live melody line: the pitch of each short block, in semitones.  For the picture only.
// The number that is kept is measured on the server from the whole recording.
const LOW = 65, HIGH = 420, WINDOW_S = 0.064;

/** Returns a function that takes raw blocks and gives semitones above 55 Hz, or null. */
export function pitchReader() {
  let kept = new Float32Array(0);
  return (block, rate) => {
    const step = Math.max(1, Math.floor(rate / 12000)); // 8 to 16 kHz is plenty for the lowest voice tone
    const small = new Float32Array(Math.floor(block.length / step));
    for (let i = 0; i < small.length; i++) {
      let sum = 0;
      for (let k = 0; k < step; k++) sum += block[i * step + k];
      small[i] = sum / step;
    }
    const all = new Float32Array(kept.length + small.length);
    all.set(kept);
    all.set(small, kept.length);
    const r = rate / step;
    const size = Math.ceil(WINDOW_S * r);
    kept = all.slice(-size);
    return kept.length < size ? null : semitones(kept, r);
  };
}

function semitones(x, rate) {
  const from = Math.floor(rate / HIGH), to = Math.min(Math.ceil(rate / LOW), x.length - Math.ceil(rate / 120));
  let mean = 0;
  for (const v of x) mean += v;
  mean /= x.length;
  // YIN: the first dip of the normalised difference, so the octave below is not chosen
  const dips = new Float32Array(to + 2).fill(1);
  const span = x.length - to - 1;
  let running = 0;
  let energy = 0;
  for (let i = 0; i < span; i++) energy += (x[i] - mean) ** 2;
  if (energy / span < 1e-7) return null;
  for (let lag = 1; lag <= to + 1; lag++) {
    let sum = 0;
    for (let i = 0; i < span; i++) sum += (x[i] - x[i + lag]) ** 2;
    running += sum;
    dips[lag] = running ? (sum * lag) / running : 1;
  }
  for (let lag = from; lag <= to; lag++) {
    if (dips[lag] < 0.18 && dips[lag] <= dips[lag + 1]) {
      const [a, b, c] = [dips[lag - 1], dips[lag], dips[lag + 1]];
      const bend = a + c - 2 * b;
      const exact = lag + (bend > 0 ? (0.5 * (a - c)) / bend : 0);
      return 12 * Math.log2(rate / exact / 55);
    }
  }
  return null;
}
