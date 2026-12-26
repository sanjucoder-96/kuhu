"""Write every sentence of the app side by side for native speakers to check.

    python scripts/review_sheet.py        writes docs/review/wording.csv (opens in Excel or Sheets)
"""
import csv
import json
import re
import sys
from collections.abc import Iterator
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHEET = ROOT / "docs/review/wording.csv"
LANGS = ("en", "hi", "te")
sys.path.insert(0, str(ROOT))


def flat(value, name=""):
    if isinstance(value, dict):
        for key, inner in value.items():
            yield from flat(inner, f"{name}.{key}".strip("."))
    elif isinstance(value, list):
        for n, inner in enumerate(value):
            yield from flat(inner, f"{name}.{n + 1}")
    elif isinstance(value, str) and value.strip():
        yield name, value


def rows() -> Iterator[list[str]]:
    from app import partner

    static = ROOT / "app/static"
    practice = {lang: json.loads((ROOT / f"app/content/{lang}.json").read_text(encoding="utf-8")) for lang in LANGS}
    memory = json.loads(re.search(r"WORDS = (\{.*\});", (static / "memory/words.js").read_text(encoding="utf-8"), re.S)[1])
    for where, part in (("", practice), ("memory cards", memory)):
        words = {lang: dict(flat(part[lang], where)) for lang in LANGS}
        for name, english in words["en"].items():
            hindi, telugu = words["hi"].get(name, ""), words["te"].get(name, "")
            if hindi != english or telugu != english:
                yield [name, english, hindi, "", telugu, ""]
    lost = (static / "404.html").read_text(encoding="utf-8")
    english, hindi, telugu = (re.search(f"<p{attributes}>(.+?)</p>", lost)[1] for attributes in ("", ' class="soft" lang="hi"', ' class="soft" lang="te"'))
    yield ["page for wrong addresses", english, hindi, "", telugu, ""]
    # lists, not sentences: what is missing here matters more than how it is written
    for name, listed in (("the practice stops when somebody says (which other ways are there to say it?)", partner.URGENT),
                         ("a helpline is shown when somebody says (which other ways are there to say it?)", partner.DISTRESS),
                         ("the partner never says", partner.FORBIDDEN)):
        yield [name, *(cell for lang in LANGS for cell in (["; ".join(listed[lang])] + ([""] if lang != "en" else [])))]


def main() -> None:
    SHEET.parent.mkdir(parents=True, exist_ok=True)
    written = list(rows())
    with SHEET.open("w", encoding="utf-8-sig", newline="") as file:  # the signature makes Excel read Hindi and Telugu correctly
        csv.writer(file).writerows([["Where", "English", "Hindi", "Better Hindi", "Telugu", "Better Telugu"], *written])
    print(f"{len(written)} rows in {SHEET.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
