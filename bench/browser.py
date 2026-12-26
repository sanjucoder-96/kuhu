"""Does loudness survive the whole path, from a real browser's microphone to the server's number?

    python -m bench.browser

Part 1, "path": volunteers' speech at three known levels goes into Chrome's test microphone, is
recorded by the app's own recorder and measured by the app's own code.
Part 2, "self check": the page /check/ plays its own two sounds through a virtual loudspeaker
into a virtual microphone (PulseAudio), once as the app does it and once on a "phone" that
processes the voice while its browser claims that it does not.

Needs Google Chrome, ``pip install playwright``, and PulseAudio for part 2.  About two minutes.
"""

from __future__ import annotations

import base64
import contextlib
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import wave
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from app.acoustics import measure, read_wav

from .common import RATE, ROOT, chrome, load, save, volunteers, with_room

LEVELS = (-40, -31, -22)  # dB, the loudest quarter of the speech
OFF = {"echoCancellation": False, "autoGainControl": False, "noiseSuppression": False}
WAYS = {
    "Kuhu (all processing off)": OFF,
    "Kuhu, older sound path": OFF,
    "Gain control on": OFF | {"autoGainControl": True},
    "Browser defaults (all on)": {k: True for k in OFF},
}
FORCE = """((want, lie) => {
  const real = navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);
  navigator.mediaDevices.getUserMedia = async () => {
    const stream = await real({ audio: { channelCount: 1, ...want } });
    if (lie) {
      const track = stream.getAudioTracks()[0];
      const told = track.getSettings.bind(track);
      track.getSettings = () => ({ ...told(), echoCancellation: false, autoGainControl: false, noiseSuppression: false });
    }
    return stream;
  };
})"""
RECORD = """async () => {
  const { record } = await import('/js/mic.js');
  const take = await record({ maxSeconds: 20, quietSeconds: 1.6 });
  const bytes = new Uint8Array(await take.wav.arrayBuffer());
  let text = ''; for (let i = 0; i < bytes.length; i += 30000) text += String.fromCharCode(...bytes.subarray(i, i + 30000));
  return { wav: btoa(text), processing: take.processing, worklet: take.details.worklet, rate: take.details.rate };
}"""


@contextlib.contextmanager
def server():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    with tempfile.TemporaryDirectory() as folder:
        env = os.environ | {"PORT": str(port), "KUHU_DATABASE": f"{folder}/bench.db", "SARVAM_API_KEY": ""}
        process = subprocess.Popen([sys.executable, "-m", "app"], cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(100):
            with contextlib.suppress(OSError), socket.create_connection(("127.0.0.1", port), 0.2):
                break
            time.sleep(0.1)
        try:
            yield f"http://localhost:{port}"
        finally:
            process.terminate()
            process.wait()


@contextlib.contextmanager
def page(*args: str, env: dict[str, str] | None = None, script: str = "", mute: bool = True):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=chrome(), env={**os.environ, **(env or {})}, ignore_default_args=None if mute else ["--mute-audio"],
                                    args=["--use-fake-ui-for-media-stream", "--autoplay-policy=no-user-gesture-required", *args])
        context = browser.new_context(permissions=["microphone"])
        if script:
            context.add_init_script(script)
        yield context.new_page()
        browser.close()


def one_path(job):
    import json

    import librosa
    import soundfile

    site, way, level, lang, path = job
    x = load(path)[: 7 * RATE]
    x = x * 10 ** ((level - measure(with_room(x, 1), task="speech", processing="off").values["loudness_db"]) / 20)
    x = with_room(x, 1, before=1.6, after=6)
    truth = measure(x, task="speech", processing="off")
    with tempfile.TemporaryDirectory() as folder:
        wav = f"{folder}/speech.wav"
        soundfile.write(wav, np.clip(librosa.resample(x, orig_sr=RATE, target_sr=48000), -1, 1), 48000, subtype="PCM_16")
        script = f"{FORCE}({json.dumps(WAYS[way])}, false);" if WAYS[way] is not OFF else ""
        if "older" in way:
            script += "Object.defineProperty(BaseAudioContext.prototype, 'audioWorklet', { get: () => undefined });"
        with page("--use-fake-device-for-media-stream", f"--use-file-for-fake-audio-capture={wav}", script=script) as tab:
            tab.goto(f"{site}/evidence/")
            got = tab.evaluate(RECORD)
    # what the server would do with it if nothing had been said about processing
    heard = read_wav(base64.b64decode(got["wav"]), max_seconds=60)
    result = measure(heard, task="speech", processing="off")
    refused = measure(heard, task="speech", processing=got["processing"]).values.get("loudness_db") is None

    def gap(name):
        a, b = result.values.get(name), truth.values.get(name)
        return None if a is None or b is None else round(a - b, 4)

    return {"way": way, "lang": lang, "level_db": level, "browser_says": got["processing"], "older_path": not got["worklet"], "loudness_error_db": gap("loudness_db"),
            "pitch_spread_error_st": gap("pitch_sd_st"), "pause_share_error": gap("pause_share"), "loudness_refused": refused}


PHONES = (("As Kuhu records", None), ("Gain control on, browser says off", OFF | {"autoGainControl": True}), ("All on, browser says off", {k: True for k in OFF}))


def self_check(site: str) -> list[dict]:
    if not shutil.which("pulseaudio"):
        return []
    if subprocess.run(["pulseaudio", "--check"], stderr=subprocess.DEVNULL, check=False).returncode:
        subprocess.run(["pulseaudio", "-D", "--exit-idle-time=-1"], stderr=subprocess.DEVNULL, check=False)
    time.sleep(1)

    def pactl(*args):
        return subprocess.run(["pactl", *args], capture_output=True, text=True, check=True).stdout.strip()

    speaker = pactl("load-module", "module-null-sink", "sink_name=kuhu_speaker", "rate=48000")
    # browsers hide "monitor" sources, so give it another name
    microphone = pactl("load-module", "module-remap-source", "master=kuhu_speaker.monitor", "source_name=kuhu_mic", "source_properties=device.description=VirtualPhone")
    pactl("set-default-sink", "kuhu_speaker")
    pactl("set-default-source", "kuhu_mic")
    where = next(line.split(": ", 1)[1] for line in pactl("info").splitlines() if line.startswith("Server String"))
    import json

    # a real microphone always hears a little of the room
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as file, wave.open(file, "wb") as out:
        out.setparams((1, 2, 48000, 0, "NONE", ""))
        out.writeframes((np.random.default_rng(0).normal(0, 0.0004, 48000 * 100) * 32767).astype("<i2").tobytes())
    room = subprocess.Popen(["paplay", "--device=kuhu_speaker", file.name], stderr=subprocess.DEVNULL)
    rows = []
    try:
        for name, want in PHONES:
            with page("--no-sandbox", env={"PULSE_SERVER": where}, script=f"{FORCE}({json.dumps(want)}, true);" if want else "", mute=False) as tab:
                tab.goto(f"{site}/check/")
                tab.get_by_role("button", name="Start the check").click()
                again = tab.get_by_role("button", name="Run it again")
                again.or_(tab.locator("#notice.on")).first.wait_for(timeout=30000)
                heard, verdict = (tab.locator("td").first.inner_text(), tab.locator(".result strong").inner_text()) if again.count() else (None, tab.locator("#notice").inner_text())
            rows.append({"phone": name, "played_db": 12, "heard": heard, "verdict": verdict})
            print(rows[-1])
    finally:
        room.terminate()
        os.unlink(file.name)
        for module in (microphone, speaker):
            pactl("unload-module", module)
    return rows


def main() -> None:
    started = time.time()
    people = volunteers("test", 2)
    with server() as site:
        jobs = [(site, way, level, lang, path) for way in WAYS for level in LEVELS for lang, path in people]
        with ThreadPoolExecutor(6) as pool:
            rows = list(pool.map(one_path, jobs))
        checks = self_check(site)
    table = []
    for way in WAYS:
        mine = [r for r in rows if r["way"] == way]
        errors = {level: [r["loudness_error_db"] for r in mine if r["level_db"] == level and r["loudness_error_db"] is not None] for level in LEVELS}
        # 18 dB went in between the softest and the strongest; how much of it came out?
        kept = None
        if errors[LEVELS[0]] and errors[LEVELS[-1]]:
            kept = round(LEVELS[-1] - LEVELS[0] + float(np.mean(errors[LEVELS[-1]]) - np.mean(errors[LEVELS[0]])), 2)
        gaps = [abs(e) for level in LEVELS for e in errors[level]]
        table.append({"way": way, "n": len(mine), "played_step_db": LEVELS[-1] - LEVELS[0], "measured_step_db": kept, "worst_loudness_error_db": round(max(gaps), 2) if gaps else None,
                      "loudness_refused": sum(r["loudness_refused"] for r in mine), "browser_says": sorted({r["browser_says"] for r in mine})})
        print(table[-1])
    for row in checks:
        print(row)
    save("browser", "volunteers", "Volunteers' speech through real Chrome, the app's recorder and the app's measurement.", rows, started=started, table=table, self_check=checks,
         sets=("fleurs",), limits=["Chrome on Linux with a virtual microphone, not a phone. Safari and Android phones must be tried with /check/ on the device."])


if __name__ == "__main__":
    main()
