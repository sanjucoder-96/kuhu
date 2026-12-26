"""The benchmarks are only as good as their labels and their unpacking."""
import json
import os
import re
import subprocess

import numpy as np
import pytest

from app.config import ROOT
from bench import voices as second_voice
from bench.common import RATE, RESTRICTED, RESULTS
from bench.fetch import of_avid, safe
from bench.recordings import SETS, _room_sound, chosen, held_out, recordings
from scripts.release import problems

from .test_voices import STEADY, says

AWAY = {".git", ".venv", "venv", "data", "node_modules", "__pycache__", ".pytest_cache", ".ruff_cache"}


def in_the_project():
    """Every file that could be published: what git knows, or all of them in a copy without git."""
    if (ROOT / ".git").exists():
        return subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, check=True, capture_output=True, text=True).stdout.strip("\0").split("\0")
    kept = []
    for folder, inside, files in os.walk(ROOT):
        inside[:] = [d for d in inside if d not in AWAY]
        kept += [os.path.relpath(os.path.join(folder, f), ROOT) for f in files if f != ".env"]
    return kept


def place(root, *names):
    for name in names:
        file = root / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.touch()


def found(name, root):
    return {(r.speaker, r.group, r.task) for r in recordings(name, root)}


def test_people_with_and_without_a_diagnosis_are_not_mixed_up(tmp_path):
    place(tmp_path / "mdvr" / "KCL", "ReadText/PD/ID02_pd_2_0_0.wav", "ReadText/HC/ID00_hc_0_0_0.wav", "SpontaneousDialogue/HC/ID22hc_0_0_0.wav", "ReadText/HC/._ID00_hc_0_0_0.wav")
    assert found("mdvr", tmp_path) == {("ID02", "parkinson", "reading"), ("ID00", "control", "reading"), ("ID22", "control", "talk")}
    # the folder around everything has the illness in its name
    place(tmp_path / "italian" / "italian_parkinson", "15 Young Healthy Control/A/B1x.wav", "28 People with Parkinson's disease/1-5/B/B2x.wav", "22 Elderly Healthy Control/C/VA1x.wav")
    assert found("italian", tmp_path) == {("A", "control", "reading"), ("B", "parkinson", "reading")}
    place(tmp_path / "torgo", "F01/Session1/wav_headMic/0001.wav", "MC02/Session2/wav_headMic/0001.wav", "F01/Session1/wav_arrayMic/0001.wav")
    assert found("torgo", tmp_path) == {("F01", "dysarthria", "reading"), ("MC02", "control", "reading")}


def test_actors_and_strengths_are_read_from_the_names(tmp_path):
    place(tmp_path / "svd2", "weak voice/S0123_phrase.wav", "control/S0007_vowels.wav")
    assert found("svd2", tmp_path) == {("S0123", "weak voice", "phrase"), ("S0007", "control", "vowels")}
    place(tmp_path / "hesd", "S001/anx_001.wav", "S002/calm_014.wav")
    assert found("hesd", tmp_path) == {("S001", "volunteer", "reading"), ("S002", "volunteer", "reading")}


def test_the_quiet_moment_of_a_benchmark_holds_nobodys_voice():
    """Up to v0.3 it could be cut from the person's own soft sentence, when a very loud one stood beside it."""
    noise = np.random.default_rng(1).normal(0, 0.0005, 9 * RATE)
    soft, loud = (np.r_[np.zeros(12000), says(STEADY, level=level), np.zeros(12000)] for level in (0.002, 0.2))
    soft, loud = soft + noise[: len(soft)], loud + noise[: len(loud)]
    assert np.sqrt((_room_sound([soft, loud]) ** 2).mean()) < 0.0008
    # and where nobody paused there is only noise
    assert np.sqrt((_room_sound([soft[RATE : 2 * RATE], loud[RATE : 2 * RATE]]) ** 2).mean()) < 0.004


def test_a_number_that_nobody_knows_is_left_out_of_a_summary():
    """The loudness of a voice whose strength was changed by computer has no true value."""
    def row(kind, below, known):
        looked = {"claimed": False, "doubted": kind == "television", "error": {m: 0.0 if m in known else None for m in second_voice.WRONG}, "missing": dict.fromkeys(second_voice.WRONG, False)}
        return {"kind": kind, "below": below, "before": looked, "after": looked}
    found = second_voice.together([row("weak syllables", None, ("pause_share",)), row("television", 20, second_voice.WRONG), row("the app's own voice", 12, second_voice.WRONG)])
    alone, two = found["one person, strength changed"]["after"], found["a second person"]["after"]
    assert "loudness_db" not in alone and alone["lost_a_number"] == 0 and alone["pause_share"] == {"n": 1, "refused": 0, "wrong_unwarned": 0}
    assert two["lost_a_number"] == 1 and set(second_voice.WRONG) < set(two)


def test_voices_used_for_a_choice_are_kept_out_of_the_results():
    assert held_out("mdvr", "ID02") and not held_out("mdvr", "ID13")


@pytest.mark.parametrize("name", ["../x.wav", "a/../../x.wav", "/etc/x.wav", "a/run.py", "a/._x.wav"])
def test_an_archive_cannot_write_elsewhere(name):
    assert safe(name) is None


def test_the_true_levels_come_out_of_the_archive_with_the_voices():
    names = ("SENT/a_s1_x.wav", "Metadata_with_labels_SENT_fullband.csv", "Metadata_with_labels_PARA_fullband.csv", "other.csv")
    assert [str(of_avid(safe(f"Repositoty 2,full band/{name}", (".wav", ".csv")))) for name in names] == ["SENT/a_s1_x.wav", "SENT.csv", "PARA.csv", "None"]
    assert safe("Repositoty 2,full band/other.csv") is None, "every other archive gives sound files only"


def test_nothing_closed_or_private_is_published():
    names = in_the_project()
    assert len(names) > 80 and problems([n for n in names if (ROOT / n).exists()]) == []


def test_the_check_before_publishing_finds_what_it_should(tmp_path):
    for name, content in {
        "voice.wav": "", ".env": "A=1", "data/kuhu.db": "", "bench/restricted/a.json": "{}", "notes.md": "SARVAM_API_KEY=" + "abcd1234" * 3,
        "results/a.json": json.dumps({"sets": [{"name": SETS["torgo"].title}]}), "results/b.json": "{}",
        ".env.example": "SARVAM_API_KEY=\n", "results/c.json": json.dumps({"sets": [{"name": SETS["mdvr"].title}]}), "app/x.py": "x = 1", "left-behind.json": "{}", "raw/voice.f32": "",
    }.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(content)
    names = [str(f.relative_to(tmp_path)) for f in tmp_path.rglob("*") if f.is_file()]
    refused = {line.split(":")[0] for line in problems(names, tmp_path)}
    assert refused == set(names) - {".env.example", "results/c.json", "app/x.py"}


def test_closed_recordings_need_the_word_academic(tmp_path, monkeypatch):
    place(tmp_path / "torgo", "F01/Session1/wav_headMic/0001.wav")
    monkeypatch.setattr("bench.recordings.DATA", tmp_path)
    assert SETS["torgo"].restricted and "torgo" not in chosen([], ("torgo",))
    with pytest.raises(SystemExit):
        chosen(["torgo"], ("torgo",))
    assert chosen(["torgo", "--academic"], ()) == ["torgo"]


def test_public_pages_give_no_numbers_from_closed_recordings():
    """The name may be there, to say what it is and why it is left out.  A result may not."""
    for name in ("README.md", "docs/VALIDATION.md", "docs/DEMO.md", "app/static/evidence/evidence.js"):
        if (ROOT / name).exists():
            for line in (ROOT / name).read_text(encoding="utf-8").splitlines():
                assert not (re.search("torgo", line, re.I) and re.search(r"\d+(\.\d+)?\s?(%|dB)|\d+ of \d+", line)), f"{name}: {line}"
    assert RESTRICTED not in RESULTS.parents and "bench/restricted/" in (ROOT / ".gitignore").read_text()
