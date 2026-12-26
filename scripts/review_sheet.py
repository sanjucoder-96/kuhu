"""Write every sentence of the app side by side for native speakers to check.

    python scripts/review_sheet.py        writes docs/review/wording.csv (opens in Excel or Sheets)
"""
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def flat(value, name=""):
    if isinstance(value, dict):
        for key, inner in value.items():
            yield from flat(inner, f"{name}.{key}".strip("."))
    elif isinstance(value, list):
        for n, inner in enumerate(value):
            yield from flat(inner, f"{name}.{n + 1}")
    elif isinstance(value, str) and value.strip():
        yield name, value


def main() -> None:
    words = {lang: dict(flat(json.loads((ROOT / f"app/content/{lang}.json").read_text(encoding="utf-8")))) for lang in ("en", "hi", "te")}
    path = ROOT / "docs/review/wording.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as file:  # the signature makes Excel read Hindi and Telugu correctly
        sheet = csv.writer(file)
        sheet.writerow(["Where", "English", "Hindi", "Better Hindi", "Telugu", "Better Telugu"])
        rows = 0
        for name, english in words["en"].items():
            hindi, telugu = words["hi"].get(name, ""), words["te"].get(name, "")
            if hindi != english or telugu != english:
                sheet.writerow([name, english, hindi, "", telugu, ""])
                rows += 1
    print(f"{rows} sentences in {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
