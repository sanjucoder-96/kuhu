"""How much does an overloaded microphone really change the loudness number?

    python -m bench.overload

Kuhu used to refuse loudness as soon as 0.05% of the samples were stuck at the top.  Here clean voices are cut at full scale by computer, so the true
loudness is known.  The limit was chosen on the "tuning" voices; the "held-out" ones had no say in it.

With --academic there is also a natural test on TORGO: a second microphone stood in the same room.  When the head
microphone is overloaded, its level should fall behind the second one.
"""
import sys
import time
from collections import defaultdict

import numpy as np

from app import acoustics
from bench.common import each, load, save, volunteers, with_room
from bench.recordings import Piece, pieces, recordings

DRIVES = (2, 4, 6, 8, 10)
SHARES = (0, 0.0001, 0.0005, 0.001, 0.003, 0.005, 0.01, 0.02, 0.05, 1)
OLD = 0.0005


def unlimited(x):
    """Loudness and balance as they would be without any limit on overload."""
    kept = acoustics.MAX_CLIPPED, acoustics.MAX_CLIPPED_BALANCE
    acoustics.MAX_CLIPPED = acoustics.MAX_CLIPPED_BALANCE = 9
    try:
        r = acoustics.measure(x, task="speech", processing="off")
    finally:
        acoustics.MAX_CLIPPED, acoustics.MAX_CLIPPED_BALANCE = kept
    return r.values["loudness_db"], r.values["balance_db"]


def cut(job):
    part, source, who, sound = job
    from scipy.signal import resample_poly

    x = sound.load() if isinstance(sound, Piece) else with_room(load(sound, None), 1)
    if acoustics._clipped(x) > 0 or np.abs(x).max() < 1e-3:
        return []  # only voices that were whole to begin with
    x = x / np.abs(x).max()
    true = unlimited(x * 0.5)
    if None in true:
        return []
    fine, out = resample_poly(x, 3, 1), []
    for drive in DRIVES:
        y = np.clip(fine * 10 ** (drive / 20), -1, 1)
        share = float(np.mean(np.abs(y) >= 0.985))
        y = np.clip(resample_poly(y, 1, 3), -1, 1)
        got = unlimited(y)
        if None not in got:
            out.append({"part": part, "source": source, "who": who, "share": max(share, acoustics._clipped(y)),
                        "loudness": got[0] - true[0] - drive - 20 * np.log10(2), "balance": got[1] - true[1]})
    return out


def table(rows):
    out = []
    for low, high in zip(SHARES, SHARES[1:], strict=False):
        some = [r for r in rows if low < r["share"] <= high]
        if some:
            e, b = (np.abs([r[m] for r in some]) for m in ("loudness", "balance"))
            out.append({"from": low, "to": high, "n": len(some), "loudness_middle_db": round(float(np.median([r["loudness"] for r in some])), 2), "loudness_p99_db": round(float(np.percentile(e, 99)), 2),
                        "loudness_worst_db": round(float(e.max()), 2), "balance_p95_db": round(float(np.percentile(b, 95)), 2), "balance_worst_db": round(float(b.max()), 2)})
    return out


def judged(rows, limit):
    """What a limit lets through, and what it turns away although the number was good."""
    e, share = np.abs([r["loudness"] for r in rows]), np.array([r["share"] for r in rows])
    kept, good = share <= limit, e <= 1
    return {"limit": limit, "n": len(rows), "kept": round(float(kept.mean()), 3), "kept_but_wrong_by_more_than_1_db": round(float((kept & ~good).mean()), 4), "worst_kept_db": round(float(e[kept].max()), 2),
            "refused_although_right": round(float((~kept & good).mean()), 3)}


def two_mics(path):
    """The same sentence on the head microphone and on the one across the room."""
    import soundfile

    try:
        if not 2 <= soundfile.info(path).duration <= 20:
            return None
        head, far = load(path, None), load(str(path).replace("wav_headMic", "wav_arrayMic"), None)
    except (soundfile.SoundFileError, OSError):
        return None
    top = np.abs(far).max()
    if top > 0.5 and np.mean(np.abs(far) > 0.97 * top) > 0.002:
        return None  # the second microphone was overloaded itself
    a, b = unlimited(with_room(head, 1))[0], unlimited(with_room(far, 1))[0]
    return None if a is None or b is None else (path.parts[-4], path.parts[-3], acoustics._clipped(head), a - b)


def natural():
    sittings = defaultdict(list)
    for r in each(two_mics, [r.path for r in recordings("torgo")]):
        if r:
            sittings[r[:2]].append(r[2:])
    rows = []
    for (speaker, _), of in sittings.items():
        whole = [d for share, d in of if share == 0]
        if len(whole) >= 8:
            rows += [(speaker, share, d - np.median(whole)) for share, d in of]
    out = []
    for low, high, name in ((-1, 0, "none"), (0, OLD, "up to 0.05% (never refused)"), (OLD, acoustics.MAX_CLIPPED, "0.05% to 0.3% (refused by v0.2, measured now)"), (acoustics.MAX_CLIPPED, 1, "over 0.3% (refused)")):
        some = np.array([d for _, share, d in rows if low < share <= high])
        if len(some):
            out.append({"overload": name, "sentences": len(some), "speakers": len({w for w, share, _ in rows if low < share <= high}), "level_against_second_mic_db": round(float(np.median(some)), 2),
                        "p10": round(float(np.percentile(some, 10)), 2), "p90": round(float(np.percentile(some, 90)), 2)})
    return out


def torgo_job(piece):
    x = piece.load()
    r = acoustics.measure(x, task="speech", processing="off")
    return piece.group, piece.speaker, r.quality.get("overload", acoustics._clipped(x)), r.values["loudness_db"] is not None, r.problems


def refusals():
    """The 44%: every TORGO piece of the v0.2 report, under both limits."""
    out = []
    got = each(torgo_job, pieces("torgo", 6))
    for group in ("dysarthria", "control"):
        for part, want in (("all speakers", (0, 1)), ("held-out speakers (even numbers)", (0,)), ("tuning speakers (odd numbers)", (1,))):
            mine = [r for r in got if r[0] == group and int(r[1][-1]) % 2 in want]
            before = sum(r[2] > OLD or not r[3] for r in mine)
            now = sum(not r[3] for r in mine)
            out.append({"group": group, "part": part, "pieces": len(mine), "refused_before": before, "refused_now": now, "over_one_percent": sum(r[2] > 0.01 for r in mine),
                        "by_speaker": {s: f"{sum(not r[3] for r in mine if r[1] == s)} of {sum(r[1] == s for r in mine)}" for s in sorted({r[1] for r in mine})}})
    return out


def study(sets, jobs):
    rows = [r for of in each(cut, jobs) for r in of]
    out = {}
    for part in ("tuning", "held-out"):
        mine = [r for r in rows if r["part"] == part]
        out[part] = {"voices": len({(r["source"], r["who"]) for r in mine}), "table": table(mine), "limits": [judged(mine, limit) for limit in (OLD, 0.001, acoustics.MAX_CLIPPED, 0.005, 0.01)]}
        print(", ".join(sets), part, out[part]["voices"], "voices")
        for r in (*out[part]["table"], *out[part]["limits"]):
            print("  ", r)
    return out


def main():
    started = time.time()
    side = lambda s: "tuning" if int(s[-1]) % 2 else "held-out"  # noqa: E731
    jobs = [("tuning", "fleurs", f.stem, f) for _, f in volunteers("tune", 12)] + [("held-out", "fleurs", f.stem, f) for _, f in volunteers("test", 12)]
    jobs += [(side(p.speaker), "mdvr", p.speaker, p) for p in pieces("mdvr", 3)]
    jobs += [("held-out", "avid", r.speaker, r.path) for r in recordings("avid") if r.path.stem.endswith("_s1_para1_loud")]
    got = study(("FLEURS", "MDVR-KCL", "AVID"), jobs)
    save("overload", "patients", "Clean voices of volunteers and of people with Parkinson's, cut at full scale by computer.", got["held-out"]["table"], started=started, sets=("fleurs", "mdvr", "avid"),
         held_out=got["held-out"], tuning=got["tuning"], used=acoustics.MAX_CLIPPED, before=OLD,
         limits=["Peaks are cut hard here. Microphones that round them off are a separate, weaker spot (see the microphones section)."])
    if "--academic" in sys.argv and any(recordings("torgo")):
        started = time.time()
        got = study(("TORGO",), [(side(p.speaker), "torgo", p.speaker, p) for p in pieces("torgo", 6)])
        mics, turned_away = natural(), refusals()
        for r in (*mics, *turned_away):
            print(r)
        save("overload-torgo", "patients", "TORGO: the recordings that were overloaded when they were made.", got["held-out"]["table"], started=started, sets=("torgo",), held_out=got["held-out"], tuning=got["tuning"],
             second_microphone=mics, refusals=turned_away, limits=["The second microphone hears the room as well, so single sentences differ by about 2 dB."])


if __name__ == "__main__":
    main()
