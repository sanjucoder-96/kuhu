"""Overloaded microphones and different microphones.

Part one plays voices too loudly into a 48 kHz recorder that clips, hard or softly, before
the sound reaches the app: is the overload noticed, and how wrong would loudness have been?
Part two passes the same voice through different simulated microphones: which numbers survive
a change of phone, and which must never be compared across one?

    python -m bench.devices
"""
import sys
import time

import numpy as np

from app.acoustics import measure
from bench.common import RATE, each, load, save, spread, volunteers, with_room

OVERLOAD = (-6, 0, 3, 6, 12)
MEASURES = ("loudness_db", "balance_db", "pitch_hz", "pitch_sd_st", "pause_share")


def clip_job(job):
    index, path = job
    from scipy.signal import resample_poly

    x = with_room(load(path)[: 11 * RATE], index)
    fine = resample_poly(x, 3, 1)
    fine /= np.abs(fine).max()
    reference = measure(resample_poly(fine * 0.4, 1, 3), task="speech", processing="off").values["loudness_db"]
    rows = []
    for kind in ("hard", "soft"):
        for over in OVERLOAD:
            loud = fine * 10 ** (over / 20)
            y = np.clip(loud, -1, 1) if kind == "hard" else np.tanh(loud * 1.0) if over > -6 else loud
            share = float(np.mean(np.abs(y) >= 0.99))
            y = np.clip(resample_poly(y, 1, 3), -1, 1)
            alone = measure(y, task="speech", processing="off")
            helped = measure(y, task="speech", processing="off", clipped=share)
            # what would have been shown if nobody had noticed
            from app import acoustics

            kept, acoustics.MAX_CLIPPED = acoustics.MAX_CLIPPED, 9
            unseen = measure(y, task="speech", processing="off").values["loudness_db"]
            acoustics.MAX_CLIPPED = kept
            true = None if reference is None else reference + over - 20 * np.log10(0.4)
            rows.append({"kind": kind, "over": over, "server": "clipped" in alone.problems, "both": "clipped" in helped.problems,
                         "error": None if unseen is None or true is None else unseen - true})
    return rows


def through(x, kind):
    """Rough shapes of real capture paths; not models of any product."""
    from scipy.signal import butter, sosfilt

    f = lambda order, hz, how: butter(order, hz, how, fs=RATE, output="sos")  # noqa: E731
    if kind == "bright phone, 4 dB hotter":
        return (sosfilt(f(2, 180, "highpass"), x) + 0.5 * sosfilt(f(2, [2500, 6000], "bandpass"), x)) * 10 ** (4 / 20)
    if kind == "dull tablet, 5 dB quieter":
        return sosfilt(f(1, 2500, "lowpass"), sosfilt(f(1, 90, "highpass"), x)) * 10 ** (-5 / 20)
    if kind == "thin old phone":
        return sosfilt(f(3, 320, "highpass"), x)
    if kind == "Bluetooth headset (telephone band)":
        return sosfilt(f(6, 3400, "lowpass"), sosfilt(f(3, 300, "highpass"), x))
    raise ValueError(kind)


KINDS = ("bright phone, 4 dB hotter", "dull tablet, 5 dB quieter", "thin old phone", "Bluetooth headset (telephone band)")


def device_job(job):
    index, path = job
    x = with_room(load(path)[: 11 * RATE], index)
    usual = measure(x, task="speech", processing="off").values
    rows = []
    for kind in KINDS:
        r = measure(through(x, kind), task="speech", processing="off")
        rows.append({"device": kind, "narrow": bool(r.quality.get("narrowband"))} | {
            m: (r.values[m] - usual[m] if m != "pitch_hz" else 100 * (r.values[m] / usual[m] - 1))
            if r.values[m] is not None and usual[m] is not None else None for m in MEASURES})
    return rows


def main():
    started = time.time()
    people = [(i, p) for i, (_, p) in enumerate(volunteers("test", 14))]
    clipped, devices = sum(each(clip_job, people), []), sum(each(device_job, people), [])
    overload = []
    for kind in ("hard", "soft"):
        for over in OVERLOAD:
            some = [r for r in clipped if r["kind"] == kind and r["over"] == over]
            line = {"clipping": kind, "over_full_scale_db": over, "n": len(some), "noticed_by_server": round(np.mean([r["server"] for r in some]), 3),
                    "noticed_with_recorder": round(np.mean([r["both"] for r in some]), 3), "loudness_error_if_missed": spread(r["error"] for r in some),
                    "loudness_error_when_not_noticed": spread(r["error"] for r in some if not r["both"])}
            overload.append(line)
            print(f"{kind:5} {over:+3d} dB  noticed by server {line['noticed_by_server']:4.0%}, with the recorder's help {line['noticed_with_recorder']:4.0%}   loudness wrong by {line['loudness_error_if_missed']}, by {line['loudness_error_when_not_noticed']} when not noticed")
    table = []
    for kind in KINDS:
        some = [r for r in devices if r["device"] == kind]
        line = {"device": kind, "n": len(some), "narrowband_noticed": round(np.mean([r["narrow"] for r in some]), 3)} | {
            m: {"mean": round(float(np.mean([r[m] for r in some if r[m] is not None] or [np.nan])), 3), **spread(r[m] for r in some)} for m in MEASURES}
        table.append(line)
        print(f"{kind:36}" + "  ".join(f"{m} {line[m]['mean']:+.2f} (95% {line[m].get('p95')})" for m in MEASURES), f"narrow {line['narrowband_noticed']:.0%}")
    save("devices", "volunteers", f"{len(people)} volunteers' recordings, overloaded and passed through simulated microphones.", table, started=started, overload=overload,
         sets=("fleurs",), limits=["Microphones are simple filters, not measurements of real phones."])


if __name__ == "__main__":
    main(*sys.argv[1:])
