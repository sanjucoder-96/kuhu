"""The people around the person who practises, and the pages around the practice."""

import json
import re
from dataclasses import replace
from pathlib import Path

import numpy as np

import app

from ..conftest import quiet, room, tone

PICTURE = Path(app.__file__).parent / "static" / "img" / "mango-820.webp"
RESULTS = Path(app.__file__).parent / "static" / "evidence" / "results"


def test_a_therapist_looks_around_sets_limits_writes_and_prints(phone, server):
    _, key = server.store.create_account("therapist", "Dr Sen", "en", enrolled=True)
    p = phone(touch=False, width=1280, height=900)
    p.api("POST", "/api/session", {"key": key})
    p.tab.reload()
    p.tab.locator("h1", has_text="People who share with you").wait_for()
    assert p.tab.locator("body").inner_text().count("Nobody shares with you yet.") == 1
    p.tap("Add simulated people to try this")
    people = p.tab.locator(".person")
    people.first.wait_for()
    assert all("Simulated person." in people.nth(i).inner_text() for i in range(people.count()))  # nobody takes them for real
    people.first.click()
    p.tab.locator(".warn.simulated", has_text="They describe nobody.").wait_for()
    p.tab.locator("svg.chart circle").first.wait_for()
    drawn = p.tab.evaluate("[...document.querySelectorAll('svg.chart')].map((s) => s.querySelectorAll('circle').length > 3)")
    assert len(drawn) >= 4 and all(drawn)

    target = p.tab.get_by_label("Practice target above usual (dB)")
    before = target.input_value()
    target.fill("40")
    p.tap("Save limits")
    assert "Allowed" in p.notice or "must be" in p.notice
    target.fill("5" if before != "5" else "4")
    p.tap("Save limits")
    p.tab.locator("#notice.on", has_text="Saved. It applies from the next visit.").wait_for()
    assert p.tab.get_by_label("Practice target above usual (dB)").input_value() != before

    p.tab.get_by_label("Note", exact=True).fill("Two short visits a day are enough.")
    p.tap("Send note")
    p.tab.locator("aside p", has_text="Two short visits a day are enough.").wait_for()

    p.tab.evaluate("history.back()")
    p.tab.locator("h1", has_text="People who share with you").wait_for()
    people.first.click()
    p.tab.locator("aside p", has_text="Two short visits a day are enough.").wait_for()

    allowed = "Array.from(document.querySelectorAll('.checks input'), (n) => n.checked)"
    assert p.tab.evaluate(allowed) == [True] * 5
    p.tab.emulate_media(media="print")
    paper = p.tab.evaluate("""() => ({
      ticks: Array.from(document.querySelectorAll('.checks input'), (n) => getComputedStyle(n, '::after').borderRightColor),
      touch: [...document.querySelectorAll('.skip, .pill, textarea, .desk-top > img')].filter((n) => n.checkVisibility()).length })""")
    assert paper == {"ticks": ["rgb(34, 36, 31)"] * 5, "touch": 0}  # white ticks would say that nothing is allowed
    assert p.tab.pdf(format="A4").count(b"/Type /Page\n") <= 4


def test_a_family_makes_a_card_looks_at_it_and_takes_it_away(phone):
    p = phone(path="/memory/")
    p.button("Add a card").click()
    p.button("Save card").click()
    p.tab.locator("[role=alert]").wait_for()  # says what is missing, and loses nothing
    p.tab.locator("input[type=file]").set_input_files(PICTURE)
    p.tab.locator("input[type=text]").nth(0).fill("Meera, my sister")
    p.tab.locator("input[type=text]").nth(1).fill("She made the best tamarind rice")
    p.button("Save card").click()
    p.tab.locator(".print", has_text="Meera, my sister").wait_for()
    p.tab.reload()  # the cards live in this browser
    p.tab.locator(".print").first.click()
    assert p.tab.locator("h1").inner_text() == "Meera, my sister"
    assert p.tab.locator(".paper img").evaluate("(i) => i.decode().then(() => i.naturalWidth)") == 820
    first = p.tab.locator(".say").inner_text()
    p.tab.locator(".say-this button").click()
    assert p.tab.locator(".say").inner_text() != first
    p.tab.evaluate("history.back()")  # the phone's own "Back" leads to the album, not out of it
    p.tab.locator(".print").first.click()
    p.tab.locator(".pill.danger").click()
    assert p.tab.locator(".pill.sure").count() == 1  # one tap takes nothing away
    p.tab.locator(".pill.sure").click()
    p.tab.locator(".empty").wait_for()


def test_what_was_chosen_in_the_settings_holds_on_every_page(phone):
    """Large letters, strong contrast and the language belong to the person, not to one page."""
    p = phone("hi", width=360, height=640, script="for (const name of ['big_text', 'contrast', 'calm']) localStorage.setItem('kuhu.' + name, '1'); if (!localStorage.getItem('kuhu.lang')) localStorage.setItem('kuhu.lang', 'hi')")
    for path in ("/", "/memory/", "/check/", "/evidence/", "/demo/", "/credits/", "/no/such/page"):
        p.tab.goto(p.server.url + path)
        p.tab.locator("h1").first.wait_for()
        p.tab.wait_for_function("document.documentElement.classList.contains('big_text') && document.documentElement.classList.contains('contrast') && document.documentElement.classList.contains('calm')")
        assert p.tab.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), path
        assert p.tab.evaluate("localStorage.getItem('kuhu.lang')") == "hi", path


def test_a_phone_set_to_more_contrast_gets_it_until_somebody_chooses(phone):
    p = phone(contrast="more")
    strong = "document.documentElement.classList.contains('contrast')"
    p.join()
    assert p.tab.evaluate(strong)
    p.tap("settings")
    p.tap("easier")
    box = p.tab.get_by_role("checkbox", name=p.words["contrast"], exact=True)
    assert box.is_checked()
    p.pause()
    box.click()
    assert not p.tab.evaluate(strong)
    for path in ("/", "/memory/"):
        p.tab.goto(p.server.url + path)
        p.tab.locator("h1").first.wait_for()
        assert not p.tab.evaluate(strong), "what was chosen here counts for more"
    p = phone(contrast="more", path="/memory/")
    assert p.tab.evaluate(strong)


def test_developers_see_why_a_number_was_held_back_and_nobody_else_does(phone, server, monkeypatch):
    television = room(np.r_[quiet(1.0), tone(1.2, 0.06), quiet(0.4), tone(1.1, 0.006, 235), quiet(0.4), tone(1.0, 0.06), quiet(6)])
    context = server.app.state.context
    for asked in (False, True):
        monkeypatch.setattr(context, "settings", replace(context.settings, diagnostics=asked))
        p = phone(speech=television, width=1280, height=900, touch=False)
        p.join()
        p.start()
        p.tab.evaluate("mic.settings.autoGainControl = true")  # and the browser changes the loudness
        with p.tab.expect_response("**/recordings?*") as sent:
            p.speak(6)
        p.tab.locator(".result").wait_for()
        answer = sent.value.json()
        assert ("diagnostics" in answer) is asked and p.tab.locator(".lab").count() == asked
    told = answer["diagnostics"]
    assert told["intervals"] and told["withheld"]
    p.tab.locator(".lab svg.lab-line .part").first.wait_for()
    assert p.tab.locator(".lab svg.lab-line .part").count() == len(told["intervals"]) == p.tab.locator(".lab table:not(.short) tbody tr").count()
    assert p.tab.locator(".lab table.short code").all_inner_texts() == [why["code"] for why in told["withheld"].values()]
    assert "undefined" not in p.tab.locator(".lab").inner_text() and "NaN" not in p.tab.locator(".lab").inner_html()


def test_nobody_takes_a_part_of_the_results_for_all_of_them(phone):
    """The line drops while the evidence is being fetched."""
    p = phone(path="/evidence/")
    tests = p.tab.locator(".near b")
    all_of_them = tests.inner_text()
    p.tab.context.route("**/results/heldout.json", lambda route: route.abort())
    p.tab.reload()
    p.button("Try again").wait_for()
    assert tests.count() == 0 and p.tab.locator(".chapter").count() == 0
    p.tab.context.unroute("**/results/heldout.json")
    p.tap("Try again")
    tests.wait_for()
    assert tests.inner_text() == all_of_them


def test_every_result_file_has_its_finding_and_no_number_in_it_is_missing(phone):
    """A new kind of recording in a result file would otherwise appear on the page as "undefined"."""
    names = set(json.loads((RESULTS / "index.json").read_text(encoding="utf8")))
    assert names == {f.stem for f in RESULTS.glob("*.json")} - {"index"}
    tab = phone(path="/evidence/").tab
    tab.locator(".finding").first.wait_for()
    tab.evaluate("() => document.querySelectorAll('details').forEach((d) => { d.open = true; })")
    tab.wait_for_timeout(500)  # charts are drawn when they come into being
    assert {f.get_attribute("id") for f in tab.locator(".finding").all()} == names
    broken = re.findall(r".{0,60}(?:undefined|NaN|Infinity|\[object).{0,40}", tab.locator("#app").inner_html())
    assert not broken, broken[:3]
