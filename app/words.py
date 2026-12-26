"""Practice content per language, and counting words and syllables in text."""

from __future__ import annotations

import json
import re
import unicodedata
from functools import cache
from pathlib import Path
from typing import Any

FOLDER = Path(__file__).parent / "content"


@cache
def content(lang: str) -> dict[str, Any]:
    return json.loads((FOLDER / f"{lang}.json").read_text(encoding="utf-8"))


def words(text: str) -> list[str]:
    """Lower-case words with punctuation removed; marks that belong to Indic letters stay."""
    text = unicodedata.normalize("NFC", text).lower().replace("\u200c", "").replace("\u200d", "").replace("'", "").replace("’", "")
    return "".join(c if unicodedata.category(c)[0] in "LMN" else " " for c in text).split()


def caught(target: str, heard: str) -> tuple[int, int]:
    """How many words of ``target`` appear in order in ``heard``, and how many there were."""
    want, got = words(target), words(heard)
    row = [0] * (len(got) + 1)
    for w in want:
        previous = row[:]
        for j, g in enumerate(got):
            row[j + 1] = previous[j] + 1 if w == g else max(row[j], previous[j + 1])
    return row[-1], len(want)


def syllables(text: str, lang: str) -> int:
    """Syllables in a text.  Approximate, but the same text always gives the same count."""
    total = 0
    for word in words(text):
        if lang == "en":
            groups = len(re.findall(r"[aeiouy]+", word))
            if word.endswith("e") and not word.endswith("le") and groups > 1:
                groups -= 1
            total += max(1, groups)
            continue
        letters = [c for c in word if unicodedata.category(c) == "Lo"]
        silent = sum(1 for c in word if unicodedata.combining(c) == 9)  # virama joins two consonants
        count = max(1, len(letters) - silent)
        if lang == "hi" and count > 1 and unicodedata.category(word[-1]) == "Lo" and not "\u0904" <= word[-1] <= "\u0914":
            count -= 1  # Hindi drops the vowel of a final bare consonant
        total += count
    return total


@cache
def written(lang: str) -> frozenset[str]:
    """Every line the app itself may ask the voice to read."""
    found: set[str] = set()

    def walk(value: Any) -> None:
        if isinstance(value, str):
            found.update((value, value.replace(" / ", ", ")))
        elif isinstance(value, dict | list):
            for v in value.values() if isinstance(value, dict) else value:
                walk(v)

    walk(content(lang))
    return frozenset(found)
