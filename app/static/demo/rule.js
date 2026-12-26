// The rule for "has this really changed?", as in app/change.py, and the textbook test that many
// trackers use.  tests/browser/test_demo.py checks both against the Python they are copied from.

export const BASELINE = 7, REHEARSAL = 1, RECENT = 5, LATER = 3;
const SIZE = 4, ALIKE = [0, 0.2, 0.4, 0.6], AT_ONCE = 0.4, CLEAR = 5, LEAST_DB = 1.5;
const sum = (list) => list.reduce((a, b) => a + b, 0);

/** How much better "something changed after some day" explains the values than "nothing changed". */
export function evidence(values, baseline = BASELINE) {
  const n = values.length;
  if (n <= baseline) return 1;
  const middle = sum(values) / n, v = values.map((x) => x - middle), least = 1e-9 * sum(v.map((x) => x * x)) + 1e-300;
  const weights = [];
  let rest = 1;
  for (let later = 0; later < n - baseline; later++) {
    weights.push(later === 0 ? AT_ONCE : (1 - AT_ONCE) / (later * (later + 1)));
    rest -= weights.at(-1);
  }
  const same = [], moved = [];
  for (const alike of ALIKE) {
    // take away what each day owes to the one before; what is left is independent
    const scale = v.map((_, i) => (i ? 1 / Math.sqrt(1 - alike * alike) : 1)), owed = (i) => (i ? alike : 0);
    const y = v.map((x, i) => (x - owed(i) * (i ? v[i - 1] : 0)) * scale[i]), one = v.map((_, i) => (1 - owed(i)) * scale[i]);
    const allOne = sum(one.map((o) => o * o)), allY = sum(one.map((o, i) => o * y[i])), left = Math.max(sum(y.map((x) => x * x)) - allY ** 2 / allOne, least);
    const common = sum(scale.map(Math.log)) - 0.5 * Math.log(allOne), steady = common - ((n - 1) / 2) * Math.log(left);
    const terms = [[steady, Math.max(rest, 0)]];
    let afterOne = 0, afterY = 0;
    for (let split = n - 1; split >= baseline; split--) { // a change just before day ``split``
      const c = scale[split], o = one[split], crossed = c * o + afterOne, size = c * c + afterOne - crossed ** 2 / allOne;
      const pull = c * y[split] + afterY - (crossed * allY) / allOne, stillLeft = Math.max(left - pull ** 2 / (size + 1 / SIZE), least);
      terms.push([common - 0.5 * Math.log1p(size * SIZE) - ((n - 1) / 2) * Math.log(stillLeft), weights[split - baseline]]);
      afterOne += o * o;
      afterY += o * y[split];
    }
    same.push(steady);
    moved.push(terms);
  }
  const best = Math.max(...same);
  return sum(moved.flat().map(([log, w]) => w * Math.exp(Math.min(log - best, 50)))) / ALIKE.length;
}

/** Kuhu after this check-in: does it say that loudness changed?  The first check-in is a rehearsal. */
export function kuhuSays(values) {
  const v = values.slice(REHEARSAL), later = v.slice(BASELINE).slice(-RECENT);
  if (later.length < LATER) return false;
  const difference = sum(later) / later.length - sum(v.slice(0, BASELINE)) / BASELINE;
  return Math.abs(difference) >= LEAST_DB && evidence(v) >= CLEAR;
}

/** Two-sided p of Student's t, by adding up the curve. */
export function pOfT(t, df) {
  const end = Math.atan(Math.abs(t) / Math.sqrt(df)), steps = 400, f = (a) => Math.cos(a) ** (df - 1); // t = sqrt(df) tan(a)
  const area = (to) => { let s = f(0) + f(to); for (let i = 1; i < steps; i++) s += (i % 2 ? 4 : 2) * f((to * i) / steps); return (s * to) / steps / 3; };
  return Math.max(0, 1 - area(end) / area(Math.PI / 2));
}

/** The usual t-test of all later days against the first seven, looked at after this check-in. */
export function tTestSays(values) {
  const v = values.slice(REHEARSAL), a = v.slice(0, BASELINE), b = v.slice(BASELINE);
  if (b.length < LATER) return false;
  const mean = (x) => sum(x) / x.length, [ma, mb] = [mean(a), mean(b)], df = v.length - 2;
  const spread = (sum(a.map((x) => (x - ma) ** 2)) + sum(b.map((x) => (x - mb) ** 2))) / df;
  return pOfT((mb - ma) / Math.sqrt(spread * (1 / a.length + 1 / b.length)), df) < 0.05;
}

const bell = () => Math.sqrt(-2 * Math.log(1 - Math.random())) * Math.cos(2 * Math.PI * Math.random());

/** One made-up person's loudness, a number for each check-in, with 2 dB of day-to-day variation. */
export function person({ alike, step, days = 31, after = REHEARSAL + BASELINE, spread = 2 }) {
  const out = [];
  let mood = bell();
  for (let day = 0; day < days; day++) {
    if (day) mood = alike * mood + Math.sqrt(1 - alike * alike) * bell();
    out.push(spread * mood + (day >= after ? step : 0));
  }
  return out;
}

/** The first check-in after which a rule speaks up, or null. */
export function firstCall(says, values) {
  for (let day = REHEARSAL + BASELINE + LATER; day <= values.length; day++) if (says(values.slice(0, day))) return day;
  return null;
}
