"""A person practises, and things go wrong around them."""

import json
import sqlite3

import pytest

from app import words

LANGS = ["en", "hi", "te"]


@pytest.mark.parametrize("lang", LANGS)
def test_a_whole_visit_from_the_first_page_to_the_last_leaf(phone, server, lang):
    p = phone(lang)
    tab = p.tab
    tab.locator(f".flags [lang={lang}]").click()
    p.tap("practise")
    tab.locator("input[type=text]").fill("Asha")
    p.tap("begin")  # nothing is ticked yet
    assert p.notice == p.words["must_agree"]
    tab.locator("input[type=checkbox]").first.check()
    p.tap("begin")
    key = tab.locator(".key").inner_text()
    p.tap("written")
    p.button("start_today").wait_for()
    p.person = p.api("GET", "/api/me")["body"]["id"]
    p.start()
    material = words.content(lang)
    shown = tab.locator(".say").inner_text()
    assert shown == material["hold"]
    while tab.locator(".say").count():
        p.speak()
        tab.locator(".result").wait_for()
        p.button("next").wait_for(timeout=15000)
        p.tap("next")
        tab.wait_for_timeout(100)
    tab.locator(".choice").first.click()
    for _ in range(9):
        p.button("speak").or_(p.button("finish")).first.wait_for()
        if p.button("finish").count():
            break
        p.speak(2)
    p.tap("finish")
    p.tap("fine")
    tab.locator("h1", has_text=p.words["well_done"]).wait_for()
    assert tab.locator(".leaf-count b").inner_text() == "1" and tab.locator(".leaf").count() == 1
    kinds = [r["kind"] for r in p.recordings()]
    assert kinds[:3] == ["hold", "train", "reading"] and "loudness" in kinds and "conversation" in kinds
    assert all(r["measured"].get("loudness_db") is not None for r in p.recordings() if r["kind"] == "reading")

    # the key opens the same records on another phone
    other = phone(lang)
    other.tab.locator(f".flags [lang={lang}]").click()
    other.tap("have_key")
    other.tab.locator("input").fill("wrong-key")
    other.tap("open")
    assert other.notice == other.words["bad_key"]
    other.pause()
    other.tab.locator("input").fill(key.upper())
    other.tap("open")
    other.tab.locator("h1", has_text="Asha").wait_for()


def test_strong_voice_is_judged_against_the_persons_own_usual(phone):
    p = phone()
    p.join()
    p.start()
    results = []
    for gain in (1, 1, 1, 1.7, 1.0):  # 1.7 is 4.6 dB stronger
        p.tab.evaluate("(g) => { mic.gain = g }", gain)
        p.speak(3)
        p.tab.locator(".result").wait_for()
        results.append((p.tab.locator(".say").inner_text(), p.tab.locator(".result strong").inner_text(), p.tab.locator(".scene.reached").count()))
        p.button("next").wait_for()
        p.tap("next")
    assert results[3][1:] == (p.words["f_strong"], 1), results
    judged = [r["met"] for r in p.recordings()]
    assert judged[3]


def test_a_strong_voice_that_cannot_be_measured_is_not_shown_as_a_success(phone):
    """The quick estimate opened the mist while the person spoke.  Without a measurement it has to close half-way again."""
    p = phone()
    p.join()
    p.start()
    for _ in range(3):
        p.speak(3)
        p.button("next").wait_for()
        p.tap("next")
    p.tab.evaluate("mic.gain = 1.7; mic.settings = { autoGainControl: true }")
    p.speak(3)
    p.tab.locator(".result").wait_for()
    assert p.tab.locator(".result strong").inner_text() == p.words["f_not_measured"]
    assert p.tab.locator(".scene.unsure").count() == 1 and p.tab.locator(".scene.reached, .result.good").count() == 0
    assert p.recordings()[3]["met"] is None


def test_the_daily_measure_shows_nothing_that_asks_for_a_stronger_voice(phone):
    p = phone()
    p.join()
    p.start()
    p.tap("speak")
    p.tab.locator(".capsule.live").wait_for()
    p.tab.wait_for_timeout(1800)
    assert p.tab.locator(".ring, .front").count() == 0 and p.tab.locator(".scene.listen").count() == 1
    p.finish_speaking(0.4)
    # a clean measure cannot be repeated to get a nicer number
    p.button("next").wait_for()
    assert p.button("again").count() == 0


def test_a_lost_connection_does_not_lose_the_recording(phone):
    p = phone()
    p.join()
    p.start()
    p.tab.route("**/recordings?*", lambda route: route.abort())
    p.speak()
    p.button("send_again").wait_for(timeout=15000)
    assert p.notice == p.words["not_sent"] and not p.recordings()
    p.tab.unroute("**/recordings?*")
    p.tap("send_again")
    p.tab.locator(".result").wait_for()
    assert len(p.recordings()) == 1


def test_an_answer_lost_on_the_way_back_is_not_counted_twice(phone):
    p = phone()
    p.join()
    p.start()
    lost = []

    def lose(route):
        if not lost:  # the server gets it, the phone never hears back
            lost.append(route.fetch().status)
            route.abort()
        else:
            route.continue_()

    p.tab.route("**/recordings?*", lose)
    p.speak()
    p.tab.locator(".result").wait_for(timeout=15000)
    assert lost == [201] and len(p.recordings()) == 1


def test_records_that_cannot_be_written_do_not_lose_the_recording(phone, server):
    p = phone()
    p.join()
    p.start()
    server.store._db.execute("PRAGMA busy_timeout = 50")
    other = sqlite3.connect(server.app.state.context.settings.database, isolation_level=None)
    other.execute("BEGIN IMMEDIATE")  # as a full disk would, this makes every save fail
    try:
        p.speak()
        p.button("send_again").wait_for(timeout=15000)
        assert p.notice == p.words["not_sent"]
    finally:
        other.execute("ROLLBACK")
        other.close()
        server.store._db.execute("PRAGMA busy_timeout = 5000")
    p.tap("send_again")
    p.tab.locator(".result").wait_for()
    assert len(p.recordings()) == 1


def test_the_whole_visit_survives_losing_the_network_between_steps(phone):
    p = phone()
    p.join()
    p.start()
    p.speak()
    p.button("next").wait_for()
    p.tab.context.set_offline(True)
    p.tap("next")  # the plan is already on the phone
    p.speak()
    p.button("send_again").wait_for(timeout=15000)
    p.tab.context.set_offline(False)
    p.tap("send_again")
    p.tab.locator(".result").wait_for()
    assert len(p.recordings()) == 2


def test_no_screen_is_left_dead_when_the_connection_drops(phone):
    """The answer that was given is kept, and one button sends it again."""
    p = phone()
    line = p.tab.context.set_offline
    dropped = p.tab.get_by_role("heading", name=p.words["offline"], exact=True)
    p.join(limits={"pathways": ["loudness"]})
    p.tap("start_today")
    p.tap("fine")
    line(True)
    p.tap("skip")  # the last question before the visit begins
    dropped.wait_for(timeout=15000)
    p.tap("again")
    p.tab.wait_for_timeout(1500)
    dropped.wait_for(timeout=15000)  # still nothing
    line(False)
    p.tap("again")
    p.button("speak").wait_for()
    assert len(p.server.store.visits(p.person)) == 1
    p.speak()

    line(True)
    p.pause()
    p.tab.go_back()  # out of an exercise
    dropped.wait_for(timeout=15000)
    line(False)
    p.tap("again")
    p.tap("resume")
    p.tap("end_visit")
    p.button("tired").wait_for()
    line(True)
    p.tap("tired")  # the last question of all
    dropped.wait_for(timeout=15000)
    line(False)
    p.tap("again")
    p.button("home").wait_for()
    [visit] = p.server.store.visits(p.person)
    assert visit["finished"] and visit["after"] == "tired"
    assert not p.problems


def test_a_slow_answer_shows_that_the_tap_was_heard(phone):
    p = phone()
    p.join()
    p.tab.evaluate("(() => { const real = window.fetch; window.fetch = (...a) => new Promise((go) => setTimeout(go, window.late)).then(() => real(...a)); window.late = 1800; })()")
    waiting = p.tab.locator("[aria-busy=true]")
    p.tap("progress")
    assert waiting.count() == 0  # most answers come sooner than a sign could be read
    waiting.wait_for(timeout=1500)
    assert waiting.inner_text() == p.words["progress"]
    p.tab.get_by_role("heading", name=p.words["progress"], exact=True).wait_for()
    assert waiting.count() == 0
    p.tap("home")  # two answers are needed here
    waiting.wait_for(timeout=1500)
    p.button("start_today").wait_for()
    assert waiting.count() == 0


@pytest.mark.parametrize("lang", ["en", "hi", "te"])
def test_opening_kuhu_without_a_line_says_so_in_the_right_language(phone, lang):
    """Not even the words can be fetched then."""
    p = phone(lang)
    p.tab.context.route("**/api/**", lambda route: route.abort())
    p.tab.reload()
    p.tab.get_by_role("heading", name=p.words["offline"], exact=True).wait_for()
    assert p.tab.evaluate("document.documentElement.lang") == lang
    p.tab.context.unroute("**/api/**")
    p.tap("again")
    p.button("practise").wait_for()


def test_the_tab_reloads_in_the_middle_and_the_visit_goes_on(phone):
    p = phone()
    p.join()
    p.start()
    p.speak()
    p.button("next").wait_for()
    p.tab.reload()
    p.button("resume").wait_for()
    p.tap("resume")
    p.button("speak").wait_for()
    assert p.tab.locator(".say").inner_text() == words.content("en")["train"]


ERRORS = [("NotAllowedError", "mic_denied"), ("NotFoundError", "mic_missing"), ("NotReadableError", "mic_failed"), ("AbortError", "mic_failed")]


@pytest.mark.parametrize("error,message", ERRORS)
def test_no_microphone_is_explained_and_can_be_tried_again(phone, error, message):
    p = phone()
    p.join()
    p.start()
    p.tab.evaluate("(e) => { mic.error = e }", error)
    p.tap("speak")
    p.tab.locator("#notice.on").wait_for()
    assert p.notice == p.words[message]
    p.tab.evaluate("mic.error = null")
    p.speak()
    p.tab.locator(".result").wait_for()


def test_while_the_browser_asks_the_person_is_told_what_to_choose(phone):
    p = phone()
    p.join()
    p.start()
    p.tab.evaluate("""() => {
      const open = navigator.mediaDevices.getUserMedia;
      navigator.permissions.query = async () => ({ state: "prompt" });
      navigator.mediaDevices.getUserMedia = async (want) => { await new Promise((answer) => { window.choose = answer; }); return open(want); };
    }""")
    p.tap("speak")
    line = p.tab.locator(".live-line")
    line.filter(has_text=p.words["mic_ask"]).wait_for()
    assert "on" not in line.get_attribute("class").split()  # nothing listens yet
    p.tab.evaluate("choose()")
    line.filter(has_text=p.words["listening"]).wait_for()
    assert "ask" not in line.get_attribute("class").split()
    p.tab.locator(".result").wait_for()

    p.tap("next")  # "Done" while the browser asks: whatever is chosen then, nothing is recorded
    p.tap("speak")
    line.filter(has_text=p.words["mic_ask"]).wait_for()
    p.tap("stop")
    p.tab.evaluate("choose()")
    p.button("speak").wait_for()
    assert p.tab.locator(".result").count() == 0


def test_a_page_inside_another_app_says_where_to_go(phone):
    p = phone(user_agent="Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 Instagram 350.0")
    p.join()
    p.start()
    p.tab.evaluate("mic.error = 'NotAllowedError'")
    p.tap("speak")
    p.tab.locator("#notice.on").wait_for()
    assert p.notice == p.words["mic_in_app"]


CUTS = {
    "the phone rings": "mic.track.dispatchEvent(new Event('ended'))",
    "another app opens": "Object.defineProperty(document, 'hidden', { value: true, configurable: true }); document.dispatchEvent(new Event('visibilitychange')); delete document.hidden",
}


@pytest.mark.parametrize("what", CUTS)
def test_a_recording_that_is_cut_short_counts_for_nothing(phone, what):
    p = phone()
    p.join()
    p.start()
    p.tap("speak")
    p.tab.locator(".capsule.live").wait_for()
    p.tab.wait_for_timeout(1500)
    p.tab.evaluate(CUTS[what])
    p.tab.locator("#notice.on").wait_for()
    assert p.notice == p.words["cut_off"] and not p.recordings()
    p.speak()
    p.tab.locator(".result").wait_for()
    assert len(p.recordings()) == 1


def test_a_microphone_that_sends_nothing_is_noticed(phone):
    p = phone()
    p.join()
    p.start()
    p.tab.evaluate("mic.gain = 0")
    p.tap("speak")
    p.tab.locator("#notice.on").wait_for(timeout=8000)
    assert p.notice == p.words["mic_silent"] and not p.recordings()


SAFARI = "mic.settings = { echoCancellation: false }"
PROCESSING = [("{ echoCancellation: false, autoGainControl: false, noiseSuppression: false }", "off", True), ("{ echoCancellation: false }", "unverified", True),
              ("{ echoCancellation: true }", "on", False), ("{}", "unknown", False)]


@pytest.mark.parametrize("settings,said,scored", PROCESSING)
def test_what_the_browser_says_about_processing_decides_what_is_scored(phone, settings, said, scored):
    p = phone()
    p.join()
    p.start()
    p.tab.evaluate(f"mic.settings = {settings}")
    with p.tab.expect_request("**/recordings?*") as sent:
        p.speak(3)
    assert f"processing={said}" in sent.value.url
    p.tab.locator(".result").wait_for()
    assert (p.recordings()[0]["measured"].get("loudness_db") is not None) is scored
    want = p.tab.evaluate("mic.want.audio")
    assert [want[k] for k in ("echoCancellation", "autoGainControl", "noiseSuppression")] == [False] * 3


def test_a_browser_without_audio_worklets_gives_the_same_loudness(phone):
    loud = []
    for script in ("", "Object.defineProperty(BaseAudioContext.prototype, 'audioWorklet', { get: () => undefined })"):
        p = phone(script=script)
        p.join()
        p.start()
        p.speak(3)
        p.tab.locator(".result").wait_for()
        loud.append(p.recordings()[0]["measured"]["loudness_db"])
    assert abs(loud[0] - loud[1]) < 0.5, loud


def test_names_and_notes_are_never_run_as_code(phone, server):
    p = phone()
    nasty = '<img src=x onerror="document.title=1">'
    p.join(name=nasty)
    server.store.add_note(p.person, nasty, nasty)
    p.tab.reload()
    p.tab.locator("h1").wait_for()
    assert nasty in p.tab.locator("h1").inner_text() and p.tab.locator("img[src=x], [onerror]").count() == 0
    assert nasty in p.tab.locator(".result").inner_text() and p.tab.title() != "1"


def test_scripts_cannot_read_the_session(phone):
    p = phone()
    me = p.join()
    kept = p.tab.evaluate("JSON.stringify([document.cookie, { ...localStorage }, { ...sessionStorage }])")
    assert me["key"] not in kept and "kuhu_session" not in kept


def test_signed_out_on_every_other_phone(phone):
    p = phone()
    me = p.join()
    other = phone()
    other.api("POST", "/api/session", {"key": me["key"]})
    other.tab.reload()
    other.button("start_today").wait_for()
    p.tap("settings")
    p.tap("my_data")
    p.tap("new_key")
    new = p.tab.locator(".key").inner_text()
    assert new != me["key"]
    other.tap("progress")  # the old session is dead: back to the front page, not a broken one
    other.button("practise").wait_for()
    assert other.api("POST", "/api/session", {"key": me["key"]})["status"] == 401


def test_deleting_everything_needs_two_taps_and_leaves_nothing(phone, server):
    p = phone()
    p.join()
    p.tap("settings")
    p.tap("my_data")
    p.tap("delete_all")
    assert server.store.account(p.person)
    p.tap("delete_sure")
    p.button("practise").wait_for()
    assert server.store.account(p.person) is None


def test_sharing_shows_who_it_is_before_anything_is_shared(phone, server):
    p = phone()
    p.join()
    helper, _ = server.store.create_account("therapist", "Dr Sen", "en", enrolled=True)
    code = server.store.account(helper["id"])["invite"]
    p.tap("settings")
    p.tap("share_title")
    p.tab.locator("input").fill(code.lower())
    p.tap("check_code")
    p.tab.locator("h1", has_text="Dr Sen").wait_for()
    assert not server.store.can_see(helper["id"], p.person)
    p.pause()
    p.tab.get_by_role("button", name=p.words["d90"]).click()
    p.tap("share")
    p.tab.locator("h1", has_text=p.words["settings"]).wait_for()
    assert server.store.can_see(helper["id"], p.person)
    p.tap("share_title")
    p.tap("stop_sharing", name="Dr Sen")
    p.tab.locator("h1", has_text=p.words["settings"]).wait_for()
    assert not server.store.can_see(helper["id"], p.person)


def test_memory_cards_reach_no_server_and_load_nothing_from_the_practice(phone):
    p = phone(path="/memory/")
    asked = []
    p.tab.on("request", lambda r: asked.append(r.url))
    p.tab.reload()
    p.tab.locator("h1").wait_for()
    loaded = json.loads(p.tab.evaluate("JSON.stringify(performance.getEntriesByType('resource').map((r) => new URL(r.name).pathname))"))
    assert not [path for path in loaded if path.startswith(("/js/", "/api/"))], loaded
    refused = p.tab.evaluate("fetch('/api/status').then(() => 'reached', () => 'refused')")
    assert refused == "refused"
    p.problems.clear()  # Chrome reports the refusal, which is the point
    assert p.tab.evaluate("document.featurePolicy ? document.featurePolicy.allowsFeature('microphone') : false") is False
