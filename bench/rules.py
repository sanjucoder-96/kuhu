"""Rules that decide whether somebody has changed, all for many people at once.

Every rule takes ``v`` (people x check-in days, the rehearsal left out) and returns a score of the
same shape: what the rule knew on that day.  A score at or above the rule's limit is a call.
``base`` is how many first days are the usual.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from app import change

LEAST = change.LEAST["loudness_db"]
LATER, RECENT = change.LATER, change.RECENT


def _sums(v):
    zero = np.zeros((len(v), 1))
    return np.c_[zero, v.cumsum(1)], np.c_[zero, (v**2).cumsum(1)]


def big_enough(v, base, least=LEAST):
    out = np.zeros(v.shape, bool)
    for t in range(base + LATER, v.shape[1] + 1):
        out[:, t - 1] = np.abs(v[:, t - min(RECENT, t - base) : t].mean(1) - v[:, :base].mean(1)) >= least
    return out


def kuhu(v, base=change.BASELINE, least=LEAST):
    """The same arithmetic as ``app.change.evidence``, for one check-in every day."""
    people, days = v.shape
    v = v - v.mean(1, keepdims=True)
    size = change.SIZE
    ready = []
    for r in change.ALIKE:
        c = 1 / np.sqrt(1 - r * r)
        y, one = np.c_[v[:, :1], (v[:, 1:] - r * v[:, :-1]) * c], np.r_[1.0, np.full(days - 1, (1 - r) * c)]
        zero = np.zeros((people, 1))
        ready.append((r, c, y, one, np.c_[zero, np.cumsum(y * one, 1)], np.cumsum(y * y, 1), np.r_[0, np.cumsum(one * one)]))
    out = np.ones(v.shape)
    for t in range(base + 1, days + 1):
        split = np.arange(base, t)
        later = split - base
        weight = np.where(later == 0, change.AT_ONCE, (1 - change.AT_ONCE) / np.maximum(later * (later + 1), 1))
        same, moved = [], []
        for r, c, y, one, sum_y, squares, ones in ready:
            crossed = c * one[split] + ones[t] - ones[split + 1]
            room = c * c + ones[t] - ones[split + 1] - crossed**2 / ones[t]
            pull = y[:, split] * c + sum_y[:, [t]] - sum_y[:, split + 1] - crossed * sum_y[:, [t]] / ones[t]
            left = np.maximum(squares[:, t - 1] - sum_y[:, t] ** 2 / ones[t], 1e-12)
            common = -0.5 * (t - 1) * np.log(1 - r * r) - 0.5 * np.log(ones[t])
            same.append(common - (t - 1) / 2 * np.log(left))
            moved.append(common - 0.5 * np.log1p(room * size) - (t - 1) / 2 * np.log(np.maximum(left[:, None] - pull**2 / (room + 1 / size), 1e-12)))
        best = np.max(same, 0)
        out[:, t - 1] = np.mean([(np.exp(np.minimum(m - best[:, None], 50)) * weight).sum(1) + np.exp(s - best) * (1 - weight.sum()) for s, m in zip(same, moved, strict=True)], 0)
    return out * big_enough(v, base, least)


def kuhu_v02(v, base=5, least=LEAST):
    """v0.2: the same idea, but every day is taken to be unrelated to the day before."""
    v = v - v[:, :base].mean(1, keepdims=True)
    s, q = _sums(v)
    out = np.ones(v.shape)
    for t in range(base + 1, v.shape[1] + 1):
        split = np.arange(base, t)
        later, n2 = split - base, t - split
        weight = np.where(later == 0, 0.4, 0.6 / np.maximum(later * (later + 1), 1))
        a, b = s[:, split] / split, (s[:, [t]] - s[:, split]) / n2
        within = np.maximum(q[:, [t]] - split * a**2 - n2 * b**2, 1e-12)
        size, free = split * n2 / t, t - 2
        t2 = (b - a) ** 2 * size / (within / free)
        log = -0.5 * np.log1p(size * 4) + (free + 1) / 2 * (np.log1p(t2 / free) - np.log1p(t2 / (free * (1 + size * 4))))
        out[:, t - 1] = (np.exp(np.minimum(log, 50)) * weight).sum(1) + 1 - weight.sum()
    return out * big_enough(v, base, least)


def kuhu_v01(v, base=5):
    """v0.1: first five against last five, with an assumed 2 dB of variation mixed in."""
    out, first = np.zeros(v.shape), v[:, :base]
    for t in range(base + RECENT, v.shape[1] + 1):
        last = v[:, t - RECENT : t]
        ss = ((first - first.mean(1, keepdims=True)) ** 2).sum(1) + ((last - last.mean(1, keepdims=True)) ** 2).sum(1)
        error = np.sqrt((4 * 2.0**2 + ss) / (4 + base + RECENT - 2) * (1 / base + 1 / RECENT))
        d = np.abs(last.mean(1) - first.mean(1))
        out[:, t - 1] = np.where(d >= LEAST, d / error, 0)
    return out


def off_the_usual(v, base=change.BASELINE):
    """What a simple app does: how many decibels today is from the usual."""
    out = np.zeros(v.shape)
    out[:, base:] = np.abs(v[:, base:] - v[:, :base].mean(1, keepdims=True))
    return out


def control_chart(v, base=change.BASELINE):
    """Shewhart chart: how many of the usual days' standard deviations today is away."""
    return off_the_usual(v, base) / np.maximum(v[:, :base].std(1, ddof=1, keepdims=True), 1e-9)


def reliable_change(v, base=change.BASELINE):
    """Jacobson and Truax: today against the usual, both with the usual days' error of measurement."""
    return control_chart(v, base) / np.sqrt(2)


def t_test(v, base=change.BASELINE):
    """An ordinary t-test of all later days against the usual, done again at every check-in; 1 / p."""
    from scipy.stats import t as student

    s, q = _sums(v)
    out = np.zeros(v.shape)
    for t in range(base + LATER, v.shape[1] + 1):
        a, n2 = s[:, base] / base, t - base
        b = (s[:, t] - s[:, base]) / n2
        ss = np.maximum(q[:, t] - base * a**2 - n2 * b**2, 1e-12)
        out[:, t - 1] = 1 / np.maximum(2 * student.sf(np.abs(b - a) / np.sqrt(ss / (t - 2) * (1 / base + 1 / n2)), t - 2), 1e-12)
    return out


def rank_test(v, base=change.BASELINE):
    """The same with the Mann-Whitney test; 1 / p."""
    from scipy.stats import mannwhitneyu

    out = np.zeros(v.shape)
    for t in range(base + LATER, v.shape[1] + 1):
        out[:, t - 1] = 1 / np.maximum(mannwhitneyu(v[:, :base], v[:, base:t], axis=1, method="asymptotic").pvalue, 1e-12)
    return out


def trend(v, base=change.BASELINE):
    """A straight line through all days so far, tested again at every check-in; 1 / p."""
    from scipy.stats import t as student

    out = np.zeros(v.shape)
    for t in range(base + LATER, v.shape[1] + 1):
        x = np.arange(t) - (t - 1) / 2
        y = v[:, :t] - v[:, :t].mean(1, keepdims=True)
        slope = y @ x / (x @ x)
        left = np.maximum(((y - slope[:, None] * x) ** 2).sum(1), 1e-12)
        out[:, t - 1] = 1 / np.maximum(2 * student.sf(np.abs(slope) / np.sqrt(left / (t - 2) / (x @ x)), t - 2), 1e-12)
    return out


def cusum(v, base=change.BASELINE):
    """Tabular CUSUM with half a standard deviation of slack, both directions."""
    z = (v - v[:, :base].mean(1, keepdims=True)) / np.maximum(v[:, :base].std(1, ddof=1, keepdims=True), 1e-9)
    out, up, down = np.zeros(v.shape), np.zeros(len(v)), np.zeros(len(v))
    for t in range(base, v.shape[1]):
        up, down = np.maximum(0, up + z[:, t] - 0.5), np.maximum(0, down - z[:, t] - 0.5)
        out[:, t] = np.maximum(up, down)
    return out


@dataclass(frozen=True)
class Rule:
    score: object
    limit: float
    base: int
    strict: tuple[float, ...]  #: other limits to try, from lax to strict
    known_as: str  #: where such a rule is used

    def called(self, v, limit: float | None = None):
        return self.score(v, self.base) >= (self.limit if limit is None else limit)


RULES = {
    "Kuhu v0.3": Rule(kuhu, change.CLEAR, change.BASELINE, (1.5, 2, 3, 4, 5, 7, 10, 20, 50), "this version"),
    "Kuhu v0.2": Rule(kuhu_v02, 10, 5, (3, 4, 6, 8, 10, 14, 20, 40, 100), "the version before"),
    "Kuhu v0.1": Rule(kuhu_v01, 3, 5, (1.8, 2.2, 2.6, 3.0, 3.4, 3.8, 4.4), "the first version"),
    "t-test at every visit": Rule(t_test, 20, change.BASELINE, (10, 20, 50, 100, 300, 1000, 5000), "p < 0.05, the usual test of two means"),
    "Mann-Whitney at every visit": Rule(rank_test, 20, change.BASELINE, (10, 20, 50, 100, 200, 400), "p < 0.05, the usual test without a bell shape"),
    "Trend line at every visit": Rule(trend, 20, change.BASELINE, (10, 20, 50, 100, 300, 1000, 5000), "p < 0.05 for the slope of a straight line"),
    "CUSUM": Rule(cusum, 5, change.BASELINE, (3, 4, 5, 7, 10, 15, 25), "quality control, limit 5, slack 0.5"),
    "Reliable change index": Rule(reliable_change, 1.96, change.BASELINE, (1.5, 1.96, 2.5, 3, 4, 6), "clinical psychology, limit 1.96"),
    "2 SD off the usual": Rule(control_chart, 2, change.BASELINE, (1.5, 2, 2.5, 3, 4, 6), "control chart, warning limit"),
    "3 SD off the usual": Rule(control_chart, 3, change.BASELINE, (2, 2.5, 3, 4, 6, 8), "control chart, action limit"),
    "2 dB off the usual": Rule(off_the_usual, 2, change.BASELINE, (1, 2, 3, 4, 6, 8, 10), "a simple app"),
}


def interval(hits: int, n: int) -> list[float]:
    """Exact 95% interval for a share (Clopper and Pearson)."""
    from scipy.stats import beta

    low = float(beta.ppf(0.025, hits, n - hits + 1)) if hits else 0.0
    high = float(beta.ppf(0.975, hits + 1, n - hits)) if hits < n else 1.0
    return [round(low, 4), round(high, 4)]
