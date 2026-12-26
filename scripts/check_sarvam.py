"""Try every Sarvam call that Kuhu makes, with your own key, and time them.

    python scripts/check_sarvam.py                    # about 30 short calls
    python scripts/check_sarvam.py --rounds 10        # steadier timings, more credits
    python scripts/check_sarvam.py --voices voices/   # also save every fixed sentence as WAV,
                                                      # for a native speaker to listen to

Each round makes a sentence with text to speech, listens to it with speech to text, and asks
the conversation partner for a reply.  A made-up voice is an easy listener's test: it says
that the calls work and how long they take, not how well a real person is understood.

The timings are saved for the page /evidence/.  Your key and the sentences are not.
"""
import argparse
import asyncio
import io
import sys
import time
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from app import partner, words  # noqa: E402
from app.config import load  # noqa: E402
from app.sarvam import Sarvam, SarvamError  # noqa: E402
from bench.common import save  # noqa: E402

MEANING = {"key": "the key is missing or wrong (.env, SARVAM_API_KEY)", "credits": "the account has no credits left", "busy": "Sarvam is busy or the rate limit was reached",
           "limit": "Kuhu's own limit was reached (KUHU_CALLS_PER_MINUTE)", "slow": "no answer in time", "failed": "the request was refused"}


def to_16k(data: bytes) -> bytes:
    with wave.open(io.BytesIO(data)) as w:
        x, rate = np.frombuffer(w.readframes(w.getnframes()), np.int16)[:: w.getnchannels()], w.getframerate()
    x = np.interp(np.arange(0, len(x) / rate, 1 / 16000), np.arange(len(x)) / rate, x).astype(np.int16)
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(np.r_[x, np.zeros(8000, np.int16)].tobytes())
    return out.getvalue()


async def one_round(sarvam: Sarvam, lang: str, n: int) -> dict:
    content = words.content(lang)
    texts = [item["text"] for level in content["loudness"].values() for item in level]
    text, scene = texts[n % len(texts)], content["scenes"][n % len(content["scenes"])]
    took: dict[str, float] = {}

    async def timed(name, call):
        began = time.perf_counter()
        answer = await call
        took[name] = time.perf_counter() - began
        return answer

    sound = to_16k(await timed("speak", sarvam.speak(text, lang)))
    heard = await timed("listen", sarvam.transcribe(sound, lang))
    got, of = words.caught(text, heard)
    chat = [{"role": "user", "content": "(The chat starts.)"}, {"role": "assistant", "content": scene["lines"][0]}, {"role": "user", "content": heard or text}]
    line = await timed("think", sarvam.reply(partner.instructions(scene["partner"], lang, False), chat))
    kept, why = partner.allowed(line, lang, scene["id"], False)
    return {"took": took, "got": got, "of": of, "line": line, "kept": bool(kept), "why": why}


async def save_voices(sarvam: Sarvam, folder: Path) -> None:
    for lang in ("en", "hi", "te"):
        (folder / lang).mkdir(parents=True, exist_ok=True)
        texts = sorted(words.written(lang))
        for n, text in enumerate(texts):
            path = folder / lang / f"{n:03}.wav"
            if not path.exists():
                path.write_bytes(await sarvam.speak(text, lang))
                await asyncio.sleep(0.5)  # stay under the rate limit
        (folder / lang / "sentences.txt").write_text("\n".join(f"{n:03}  {text}" for n, text in enumerate(texts)), encoding="utf-8")
        print(f"{lang}: {len(texts)} sentences in {folder / lang}")


async def main() -> int:
    ask = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ask.add_argument("--rounds", type=int, default=3)
    ask.add_argument("--voices", type=Path)
    options = ask.parse_args()
    started, sarvam = time.time(), Sarvam(load())
    if not sarvam.online:
        print("No SARVAM_API_KEY found. Copy .env.example to .env and put your key in it.")
        return 1
    table, failed = [], 0
    for lang in ("en", "hi", "te"):
        done = []
        for n in range(options.rounds):
            try:
                done.append(await one_round(sarvam, lang, n))
            except SarvamError as exc:
                failed += 1
                print(f"{lang}: FAILED, {MEANING.get(exc.code, exc.code)} ({exc})")
                if exc.code in ("key", "credits"):
                    return 1
                continue
            r = done[-1]
            print(f"{lang}: voice {r['took']['speak']:.1f} s, listening {r['took']['listen']:.1f} s ({r['got']} of {r['of']} words), "
                  f"thinking {r['took']['think']:.1f} s\n    {r['line']}" + ("" if r["kept"] else f"\n    not used ({r['why']}): the written line would be spoken instead"))
        if done:
            whole = [sum(r["took"].values()) for r in done]
            table.append({"lang": lang, "rounds": len(done), **{f"{k}_s": round(float(np.median([r["took"][k] for r in done])), 2) for k in ("listen", "think", "speak")},
                          "answer_s": round(float(np.median(whole)), 2), "slowest_answer_s": round(max(whole), 2),
                          "words_heard": f"{sum(r['got'] for r in done)}/{sum(r['of'] for r in done)}", "lines_kept": f"{sum(r['kept'] for r in done)}/{len(done)}"})
    print("\nMedian seconds: listening + thinking + voice = time to answer. Kuhu starts on this during the person's own pause.")
    for row in table:
        print(" ", row)
    if table:
        save("sarvam", "service", "Sarvam's live services listening to and answering a made-up voice.", table, started=started,
             limits=["A made-up voice is easy to understand. This says nothing about dysarthric speech.", "Measured from one place and one internet connection."])
    if options.voices:
        await save_voices(sarvam, options.voices)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
