// Telling a voice from the room while the recording is still running: for the picture, and to know when
// the person has finished.  The server listens again and far more carefully; no number comes from here.

const VOICE_DB = 9; // this far above the room is a voice
const LASTS_S = 0.12; // when it lasts: a key, a cup or a door is over sooner, and must not keep the recording open
const BELOW_DB = 24; // nor must sounds this far below the person's own voice
const SETTLED_S = 0.08; // sound that is clearly below "the room" for this long shows that the room is quieter
const CLEARLY_DB = 2;

const part = (levels, share) => [...levels].sort((a, b) => a - b)[Math.floor(levels.length * share)];

/**
 * ``quiet`` holds the blocks of the quiet moment before speaking, as [level in dB, seconds].
 *
 * Somebody who begins early fills that moment with their own voice.  Taken for the room, it would make the
 * rest of what they say count for nothing, and the recording would not end.  So the quieter part of the moment has
 * a say, the room sinks as soon as something quieter is heard, and then everything so far is judged again.
 */
export function ear(quiet) {
  const blocks = [];
  let room = -75;
  let now, last, spoke, run, top;

  /** The loudest or softest of the latest blocks that make up this much time. */
  const latest = (end, seconds, pick) => {
    let found = blocks[end][0];
    let sum = blocks[end][1];
    for (let i = end - 1; i >= 0 && sum < seconds; i--) {
      found = pick(found, blocks[i][0]);
      sum += blocks[i][1];
    }
    return sum < seconds ? null : found;
  };
  const judge = (i) => {
    const [level, seconds] = blocks[i];
    now += seconds;
    const voice = level > Math.max(room + VOICE_DB, top - BELOW_DB);
    const before = run;
    run = voice ? run + seconds : 0;
    if (run < LASTS_S) return voice;
    spoke += before < LASTS_S ? run : seconds;
    last = now;
    top = Math.max(top, latest(i, LASTS_S, Math.min));
    return voice;
  };
  const again = () => {
    now = last = spoke = run = 0;
    top = -Infinity;
    return blocks.map((_, i) => judge(i)).at(-1);
  };

  blocks.push(...quiet);
  const levels = quiet.map(([level]) => level);
  if (levels.length) room = Math.max(room, Math.min(part(levels, 0.5), part(levels, 0.25) + 4));
  again();
  return {
    /** Was the quiet moment quiet?  A room is steady; somebody who is speaking already is not. */
    calm: !levels.length || part(levels, 0.9) - part(levels, 0.1) < 6,
    /** One more block.  Returns whether it sounds like a voice. */
    hear(level, seconds) {
      blocks.push([level, seconds]);
      const lately = latest(blocks.length - 1, SETTLED_S, Math.max);
      if (lately === null || lately >= room - CLEARLY_DB || room <= -75) return judge(blocks.length - 1);
      room = Math.max(-75, lately + 1);
      return again();
    },
    get room() { return room; },
    /** Seconds of voice so far, and seconds of silence since the last of it. */
    get spoke() { return spoke; },
    get silent() { return now - last; },
  };
}
