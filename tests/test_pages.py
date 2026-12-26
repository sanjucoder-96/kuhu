"""The pages as files: whose photographs they show, and what they may load."""

import csv
import re
from pathlib import Path

import app
from app import words
from app.security import POLICY
from scripts.review_sheet import SHEET, rows

STATIC = Path(app.__file__).parent / "static"
PAGES = sorted(STATIC.rglob("*.html"))


def test_every_photograph_is_credited_and_every_credit_has_its_photograph():
    page = (STATIC / "credits" / "index.html").read_text(encoding="utf-8")
    credited = {name for names in re.findall(r'data-files="([^"]+)"', page) for name in names.split()}
    files = {f.stem for f in (STATIC / "img").iterdir() if f.suffix != ".svg"}
    assert not [f for f in files if not any(f == name or f.startswith(f"{name}-") for name in credited)]
    assert not [name for name in credited if not any(f == name or f.startswith(f"{name}-") for f in files)]


def test_every_credit_names_a_person_a_licence_and_the_original():
    page = (STATIC / "credits" / "index.html").read_text(encoding="utf-8")
    figures = re.findall(r"<figure.*?</figure>", page, re.S)
    assert len(figures) > 15
    for figure in figures:
        assert re.search(r"https://creativecommons\.org/(licenses/by/4\.0|publicdomain/zero/1\.0)", figure), figure[:200]
        assert "https://www.inaturalist.org/" in figure, figure[:200]


def test_pages_load_nothing_from_anywhere_else():
    """Links may lead out.  Pictures, letters, styles and programs all come from this server."""
    for page in PAGES:
        text = page.read_text(encoding="utf-8")
        loaded = re.findall(r"<(?:script|img|link|source|iframe)\b[^>]*?(?:src|href|srcset)=\"([^\"]+)\"", text)
        assert loaded and all(not re.match(r"(?:https?:)?//", address) for address in loaded), page
        assert " style=" not in text and "<style" not in text, page  # the policy forbids both
    for sheet in STATIC.rglob("*.css"):
        assert not re.search(r"@import|url\(\s*['\"]?(?:https?:)?//", sheet.read_text(encoding="utf-8")), sheet


def test_every_page_names_all_the_programs_it_needs():
    """A phone that learns of the next file only from the one before asks four times over, and a slow line makes each of them long."""
    for page in PAGES:
        text = page.read_text(encoding="utf-8")
        start = re.search(r'<script type="module" src="([^"]+)"', text)
        if not start:
            continue
        first = (STATIC / start[1].lstrip("/") if start[1].startswith("/") else page.parent / start[1]).resolve()
        needed, todo = set(), [first]
        while todo:
            program = todo.pop()
            if program not in needed:
                needed.add(program)
                todo += [(program.parent / name).resolve() for name in re.findall(r'^import\b[^;]*?from "([^"]+)";', program.read_text(encoding="utf-8"), re.M)]
        named = re.findall(r'<link rel="modulepreload" href="/([^"]+)">', text)
        assert sorted(named) == sorted(f.relative_to(STATIC.resolve()).as_posix() for f in needed - {first}), page


def test_the_words_for_a_dropped_line_are_the_same_as_everywhere():
    """They travel with the program, because without a line the others cannot be fetched."""
    program = (STATIC / "js" / "api.js").read_text(encoding="utf-8")
    for lang in ("en", "hi", "te"):
        brought = dict(re.findall(r'(\w+): "([^"]+)"', re.search(rf"^  {lang}: {{(.+)}},$", program, re.M)[1]))
        assert {"offline", "again"} <= set(brought)
        assert brought == {name: words.content(lang)["ui"][name] for name in brought}


def test_photographs_are_light_enough_for_a_phone():
    heavy = [(f.name, f.stat().st_size // 1024) for f in (STATIC / "img").iterdir() if f.stat().st_size > 260 * 1024]
    assert not heavy


KINDS = {".css": "text/css", ".html": "text/html", ".js": "text/javascript", ".json": "application/json", ".png": "image/png", ".svg": "image/svg+xml", ".txt": "text/plain",
         ".webmanifest": "application/manifest+json", ".webp": "image/webp", ".woff2": "font/woff2"}


def test_every_kind_of_file_is_sent_under_its_right_name(site):
    """A browser that was told not to guess refuses a picture or a program under a wrong name."""
    one_of_each = {f.suffix: f.relative_to(STATIC).as_posix() for f in STATIC.rglob("*") if f.is_file()}
    assert set(one_of_each) <= set(KINDS)
    for kind, name in one_of_each.items():
        answer = site.http.get("/" + name)
        assert answer.status_code == 200 and answer.headers["content-type"].split(";")[0] == KINDS[kind], name


def test_a_wrong_address_leads_back_and_programs_still_get_their_kind_of_answer(site):
    wrong = site.http.get("/no/such/page")
    assert wrong.status_code == 404 and wrong.headers["content-type"].startswith("text/html")
    assert 'class="capsule" href="/"' in wrong.text and wrong.headers["content-security-policy"] == POLICY
    assert site.http.get("/api/nothing").json() == {"detail": "not_found"}


def test_native_readers_get_every_sentence_as_it_is_now():
    """Run ``python scripts/review_sheet.py`` after a change of words."""
    with SHEET.open(encoding="utf-8-sig", newline="") as file:
        written = list(csv.reader(file))[1:]
    assert written == list(rows())
    elsewhere = [f for kind in ("*.html", "*.js", "*.py") for f in STATIC.parent.rglob(kind) if re.search("[\u0900-\u097f\u0c00-\u0c7f]{2,}", f.read_text(encoding="utf-8"))]
    known = {"404.html", "words.js", "partner.py", "api.js"}  # all on the sheet, but for the languages' own names
    assert {f.name for f in elsewhere} - known <= {"landing.js", "memory.js"}
