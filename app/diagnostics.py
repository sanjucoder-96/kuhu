"""What the measuring heard, and why it withheld a number.  For developers, in English only.

    python -m app.diagnostics recording.wav
    python -m app.diagnostics recording.wav --task hold --playback 0.2

The server adds the same to its answers when it runs with KUHU_DIAGNOSTICS=1; it is off otherwise.
Levels, times and pitch are all there is: no sound and no words.  Nothing of it is stored.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np

from . import acoustics
from .frames import HOP, runs

STEP_S = 0.05


def _round(value: float | None, digits: int = 1) -> float | None:
    return None if value is None or not np.isfinite(value) else round(float(value), digits)


def _intervals(trace: dict[str, Any]) -> list[dict[str, Any]]:
    """Every quiet voice and every sudden noise, in the order of time."""
    top, found = trace["top"], []
    for s in trace["voices"].stretches:
        found.append({
            "from_s": _round(s.start * HOP, 2), "to_s": _round(s.end * HOP, 2), "kind": s.kind, "below_voice_db": _round(top - s.db), "pitch_hz": _round(s.pitch),
            "pitch_off_st": _round(s.off_st), "apart_s": _round(s.apart, 2), "why": s.why})
    for start, end in runs(trace["stray"]) if "stray" in trace else ():
        found.append({
            "from_s": _round(start * HOP, 2), "to_s": _round(end * HOP, 2), "kind": "sudden_noise", "below_voice_db": _round(top - trace["db"][start:end].max()),
            "pitch_hz": None, "pitch_off_st": None, "apart_s": None, "why": "loud, but not near any voice"})
    return sorted(found, key=lambda one: one["from_s"])


def _why(result: acoustics.Result, name: str, code: str) -> str:
    """One reason in full, with the numbers it rests on."""
    if name in result.either and code in ("unclear_voice", "other_voice"):
        a, b = (_round(v, 2) for v in result.either[name])
        return f"{a} with the quiet voice, {'nothing' if b is None else b} without it"
    q = result.quality
    detail = {
        "other_voice": ("other_voice_db", "that voice is {:.1f} dB below the person's"),
        "very_noisy": ("speech_to_noise", f"the voice is {{:.1f}} dB above the room, and {acoustics.SNR_ANY:.0f} are needed"),
        "noisy": ("speech_to_noise", f"the voice is {{:.1f}} dB above the room; loudness and pitch need {acoustics.SNR_VOICE:.0f}, pauses {acoustics.SNR_PAUSES:.0f}"),
        "room_changed": ("room_shift_db", "the room moved by {:.1f} dB"),
        "clipped": ("overload", "{:.2%} of the samples are at the top"),
        "no_speech": ("voice_s", "{:.2f} s of voice"),
        "too_short": ("voice_s", "{:.2f} s of voice"),
    }.get(code)
    text = {**acoustics.PROBLEMS, **acoustics.NO_FAULT}[code]
    return f"{text}: {detail[1].format(q[detail[0]])}" if detail and q.get(detail[0]) is not None else text


def explain(result: acoustics.Result) -> dict[str, Any]:
    trace, quality = result.trace, result.quality
    db, room, heard, speech = trace["db"], trace.get("room"), trace.get("voices"), trace.get("speech")
    each = int(STEP_S / HOP)
    envelope = 10 * np.log10((10 ** (db[: len(db) // each * each].reshape(-1, each) / 10)).mean(1))
    return {
        "seconds": _round(result.seconds, 2), "task": trace["task"], "processing": trace["processing"], "overload": _round(quality.get("overload"), 5),
        "snr_db": _round(quality.get("speech_to_noise")),
        "room": {"level_db": _round(quality.get("room_db")), "shift_db": _round(quality.get("room_shift_db")), "calibration": room.calibration if room else "missing"},
        "voice": {"top_db": _round(trace["top"]), "from_s": _round(speech[0] * HOP, 2) if speech else None, "to_s": _round(speech[1] * HOP, 2) if speech else None,
                  "voiced_s": _round(result.voice_s, 2), "pitch_hz": _round(heard.usual_hz) if heard else None},
        "intervals": _intervals(trace) if heard else [],
        "noticed": result.noticed,
        "withheld": {name: {"code": codes[0], "detail": _why(result, name, codes[0])} for name, codes in result.reasons.items()},
        "envelope": {"step_s": STEP_S, "db": [_round(v) for v in envelope]},
    }


def main(arguments: list[str] | None = None) -> None:
    ask = argparse.ArgumentParser(prog="python -m app.diagnostics", description="Say what Kuhu's measuring makes of a recording (WAV, 16 kHz, mono, 16 bit).")
    ask.add_argument("file", type=Path)
    ask.add_argument("--task", choices=sorted(acoustics.NAMES), default="speech")
    ask.add_argument("--processing", choices=acoustics.PROCESSING, default="off", help="what the browser said about its own voice processing")
    ask.add_argument("--playback", type=float, help="seconds between the end of the app's own voice and the recording")
    ask.add_argument("--json", action="store_true", help="everything, as the server sends it")
    chosen = ask.parse_args(arguments)
    try:
        samples = acoustics.read_wav(chosen.file.read_bytes(), max_seconds=600)
    except (OSError, acoustics.BadRecording) as exc:
        sys.exit(f"{chosen.file}: {exc}")
    result = acoustics.measure(samples, task=chosen.task, processing=chosen.processing, since_playback=chosen.playback)
    told = explain(result)
    if chosen.json:
        print(json.dumps(told, indent=1))
        return
    print(f"{told['seconds']} s, voice {told['snr_db']} dB above the room, quiet moment before it: {told['room']['calibration']}, noticed: {', '.join(told['noticed']) or 'nothing'}")
    for one in told["intervals"]:
        pitch = "" if one["pitch_hz"] is None else f", {one['pitch_hz']:.0f} Hz ({one['pitch_off_st']:+.1f} semitones)"
        print(f"  {one['from_s']:6.2f} to {one['to_s']:6.2f} s  {one['kind']:14} {one['below_voice_db']} dB below the voice{pitch}: {one['why']}")
    for name, value in result.values.items():
        print(f"  {name:18} {_round(value, 2) if value is not None else 'withheld, ' + told['withheld'][name]['detail'] if name in told['withheld'] else 'not asked for'}")


if __name__ == "__main__":
    main()
