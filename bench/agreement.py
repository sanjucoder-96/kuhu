"""Do Kuhu's numbers agree with tools that other people made and tested?

    python -m bench.agreement            every set of recordings that has been downloaded
    python -m bench.agreement mdvr       one set

Pitch is compared with Praat's autocorrelation method and with pYIN, pauses with the Silero
speech detector and with Praat's silence finder.  None of them is the truth, so the tools are
also compared with each other: the gap between two good tools is the best agreement anyone can
ask for.
"""
import sys
import time
from collections import Counter

import numpy as np

from app import acoustics
from bench.common import DATA, RATE, each, save
from bench.recordings import SETS, chosen, held_out, pieces

PER_PERSON = 4
PYIN_REACH_DB = 20
SILERO = None


def semitones(f):
    return 12 * np.log2(f / np.median(f))


def spread_of(f):
    """The same definition as Kuhu's: the middle 80% of the melody, in semitones."""
    low, high = np.percentile(semitones(f), [10, 90])
    return float((high - low) / 2.563)


def silero_pauses(x):
    global SILERO
    import torch
    from silero_vad import get_speech_timestamps, load_silero_vad

    if SILERO is None:
        torch.set_num_threads(1)
        SILERO = load_silero_vad(onnx=True)
    parts = get_speech_timestamps(torch.tensor(x, dtype=torch.float32), SILERO, sampling_rate=RATE, min_silence_duration_ms=250, speech_pad_ms=0, min_speech_duration_ms=60)
    if not parts:
        return None
    gaps = [(b["start"] - a["end"]) / RATE for a, b in zip(parts, parts[1:], strict=False)]
    return sum(g for g in gaps if g >= 0.25) / ((parts[-1]["end"] - parts[0]["start"]) / RATE)


def praat_pauses(sound):
    from parselmouth.praat import call

    grid = call(sound, "To TextGrid (silences)", 65, 0.0, -25, 0.25, 0.06, "pause", "speech")
    parts = [(call(grid, "Get label of interval", 1, i), call(grid, "Get start time of interval", 1, i), call(grid, "Get end time of interval", 1, i))
             for i in range(1, call(grid, "Get number of intervals", 1) + 1)]
    speech = [i for i, part in enumerate(parts) if part[0] == "speech"]
    if not speech:
        return None
    parts = parts[speech[0] : speech[-1] + 1]
    return sum(end - start for label, start, end in parts if label == "pause") / (parts[-1][2] - parts[0][1])


def one(job):
    import librosa
    import parselmouth

    x = job.load()
    if np.abs(x).max() < 1e-4:
        return None
    began = time.perf_counter()
    result = acoustics.measure(x, task="speech", processing="off")
    row = {"group": job.group, "speaker": job.speaker, "lang": job.lang, "problems": result.problems, "cost": (time.perf_counter() - began) / (len(x) / RATE), "kuhu": result.values}
    sound = parselmouth.Sound(x, RATE)
    praat = sound.to_pitch_ac(0.01, 65, pitch_ceiling=420).selected_array["frequency"]
    pyin, voiced, _ = librosa.pyin(x, fmin=65, fmax=420, sr=RATE, frame_length=1024, hop_length=160)
    # pYIN has no idea of level: in a silent stretch it calls faint hum a voice at 65 Hz, its lowest allowed pitch
    level = acoustics._power_db(x)
    count = min(len(level), len(pyin))
    pyin, voiced = pyin[:count], voiced[:count] & (level[:count] > np.percentile(level, 97) - PYIN_REACH_DB)
    for name, f in (("praat", praat[praat > 0]), ("pyin", pyin[np.isfinite(pyin) & voiced])):
        if len(f) > 30:
            row[name] = {"pitch_hz": float(np.median(f)), "pitch_sd_st": spread_of(f)}
    row["silero"], row["silences"] = silero_pauses(x), praat_pauses(sound)
    return row


def jobs(name: str):
    found = [p for p in pieces(name, PER_PERSON) if held_out(name, p.speaker)]
    if name != "fleurs":
        return found
    return [p for lang in ("hi", "te", "en") for p in [p for p in found if p.lang == lang][:40]]


def compare(rows, first, second, measure, relative=False):
    pairs = [(r[first][measure], r[second][measure]) for r in rows if r.get(first) and r.get(second) and r[first].get(measure) and r[second].get(measure)]
    if len(pairs) < 5:
        return None
    a, b = np.array(pairs).T
    gap = (a / b - 1) * 100 if relative else a - b
    return {"n": len(pairs), "bias": round(float(gap.mean()), 3), "median": round(float(np.median(np.abs(gap))), 3), "p95": round(float(np.percentile(np.abs(gap), 95)), 3)}


def compare_pauses(rows, first, second):
    pairs = [(first(r), second(r)) for r in rows]
    pairs = [p for p in pairs if None not in p]
    if len(pairs) < 6:
        return None
    a, b = np.array(pairs).T
    return {"n": len(pairs), "bias": round(float((a - b).mean()), 4), "median": round(float(np.median(np.abs(a - b))), 4),
            "p95": round(float(np.percentile(np.abs(a - b), 95)), 4), "correlation": round(float(np.corrcoef(a, b)[0, 1]), 3)}


def summary(rows):
    kuhu, silero, praat = (lambda r: r["kuhu"].get("pause_share")), (lambda r: r["silero"]), (lambda r: r["silences"])
    same = [r for r in rows if kuhu(r) is not None]  # all three pairs on the same pieces
    return {
        "pieces": len(rows), "speakers": len({r["speaker"] for r in rows}),
        "answered": {m: round(sum(r["kuhu"].get(m) is not None for r in rows) / len(rows), 3) for m in ("loudness_db", "pitch_sd_st", "pause_share")},
        "why_not": dict(Counter(p for r in rows for p in r["problems"]).most_common(6)),
        "pitch_percent": {"Kuhu and Praat": compare(rows, "kuhu", "praat", "pitch_hz", True), "Kuhu and pYIN": compare(rows, "kuhu", "pyin", "pitch_hz", True), "Praat and pYIN": compare(rows, "praat", "pyin", "pitch_hz", True)},
        "pitch_spread_st": {"Kuhu and Praat": compare(rows, "kuhu", "praat", "pitch_sd_st"), "Kuhu and pYIN": compare(rows, "kuhu", "pyin", "pitch_sd_st"), "Praat and pYIN": compare(rows, "praat", "pyin", "pitch_sd_st")},
        "pause_share": {"Kuhu and Praat": compare_pauses(same, kuhu, praat), "Kuhu and Silero": compare_pauses(same, kuhu, silero), "Praat and Silero": compare_pauses(same, praat, silero)},
    }


def main() -> None:
    names = chosen(sys.argv[1:], ("fleurs", "mdvr", "torgo", "italian"))
    for name in names:
        started = time.time()
        rows = [r for r in each(one, jobs(name)) if r]
        if not rows:
            raise SystemExit(f"{SETS[name].title} is not here. Run: python -m bench.fetch {name}")
        groups = {g: summary([r for r in rows if r["group"] == g]) for g in sorted({r["group"] for r in rows}, key=lambda g: (g == "control", g))}
        for group, found in groups.items():
            print(name, group, {k: v for k, v in found.items()})
        save(f"agreement-{name}", SETS[name].evidence, f"{SETS[name].title}: {SETS[name].about}", [{"group": g, **v} for g, v in groups.items()], started=started, sets=(name,),
             cost_ms_per_second=round(1000 * float(np.mean([r["cost"] for r in rows])), 1),
             limits=["Agreement with other software, not with a therapist's ear.", "Pieces of about 14 seconds: cut from long recordings, or short sentences put in a row.",
                     f"Frames more than {PYIN_REACH_DB} dB below the voice are left out for pYIN, which otherwise takes faint hum for a voice."] + list(SETS[name].left_out))


if __name__ == "__main__":
    DATA.mkdir(parents=True, exist_ok=True)
    main()
