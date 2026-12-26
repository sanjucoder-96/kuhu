"""The conversation on a phone, with a stand-in for Sarvam that can be slow, wrong or broken."""

import pytest

from app import words
from app.sarvam import SarvamError

SCENE = words.content("en")["scenes"][0]
TALK = """async () => {
  const { show } = await import('/js/dom.js');
  const { chooseScene } = await import('/js/talk.js');
  const { call, state } = await import('/js/api.js');
  const visit = await call('POST', '/api/visits', { comfort: 'fine' });
  window.over = false;
  chooseScene({ visit, usual: {} }).then(() => { window.over = true; });
}"""


def talking(phone, script="", **more):
    """Straight to the conversation, without the exercises before it."""
    p = phone(script=script, **more)
    p.join(send_audio=True)
    p.tab.evaluate(TALK)
    p.tab.locator(".choice").first.click()
    p.tab.locator(".said p").first.wait_for()
    return p


def test_the_partner_answers_what_was_said(phone, sarvam):
    sarvam.heard, sarvam.say = "we had tea with the neighbours", "That sounds nice. What did you talk about?"
    p = talking(phone)
    p.tap("speak")
    p.tab.locator(".capsule.live").wait_for()
    p.tab.locator(".said p", has_text="What did you talk about?").wait_for(timeout=15000)  # the turn ends by itself
    heard = [a for a in sarvam.asked if a[0] == "think"]
    assert len(heard) == 1, "the answer prepared during the pause was used, not asked for again"
    assert "we had tea" in str(heard[0][2])
    assert "tea with the neighbours" not in p.tab.locator("body").inner_text()  # what a machine heard is not shown as a judgement


@pytest.mark.parametrize("code", ["key", "credits", "busy", "slow", "failed"])
def test_when_sarvam_fails_the_conversation_goes_on(phone, sarvam, code):
    sarvam.fail = SarvamError(code)
    p = talking(phone)
    p.speak(2)
    p.tab.locator(".said p", has_text=SCENE["lines"][1]).wait_for()
    assert p.words["scripted"] in p.tab.locator(".sheet").inner_text()
    assert code not in p.tab.locator("body").inner_text().lower().split()


def test_a_line_that_gives_advice_is_never_spoken(phone, sarvam):
    sarvam.say = "You should take two more tablets of your medicine."
    p = talking(phone)
    p.speak(2)
    p.tab.locator(".said p", has_text=SCENE["lines"][1]).wait_for()
    assert "tablets" not in p.tab.locator("body").inner_text()


def test_real_trouble_stops_the_practice(phone, sarvam):
    sarvam.heard = "I have chest pain and I cannot breathe"
    p = talking(phone)
    p.speak(2)
    p.tab.locator("[role=alertdialog]").wait_for()
    assert p.tab.locator("a[href='tel:112']").count() == 1
    assert p.tab.evaluate("document.activeElement.tagName") == "H1"  # a screen reader hears it at once
    p.tap("carry_on")
    p.button("speak").wait_for()


def test_speaking_over_the_partner_stops_the_voice(phone, sarvam):
    p = talking(phone, "window.sounds = 0; const old = AudioBufferSourceNode.prototype.stop; AudioBufferSourceNode.prototype.stop = function (...a) { sounds += 1; return old.apply(this, a); }; "
                       "const pause = HTMLMediaElement.prototype.pause; HTMLMediaElement.prototype.pause = function () { if (!this.paused) sounds += 1; return pause.call(this); };")
    p.tap("speak")  # the first line is still being spoken
    p.tab.locator(".capsule.live").wait_for()
    assert p.tab.evaluate("sounds") >= 1


def test_hands_free_needs_no_touch_between_turns(phone, sarvam):
    sarvam.say = "Tell me more about it?"
    p = talking(phone, "localStorage.setItem('kuhu.hands_free', '1')")
    # nothing is touched from here on
    p.tab.locator(".capsule.live").wait_for(timeout=15000)
    p.tab.locator(".said p", has_text="Tell me more").first.wait_for(timeout=15000)
    p.tab.locator(".capsule.live").wait_for(timeout=15000)
    assert p.tab.evaluate("mic.opened") >= 2


def test_permission_withdrawn_in_the_middle(phone, sarvam):
    p = talking(phone)
    p.api("PATCH", "/api/me", {"send_audio": False})
    before = sarvam.count("listen")
    p.speak(2)
    p.tab.locator(".said p", has_text=SCENE["lines"][1]).wait_for()
    assert sarvam.count("listen") == before


def test_the_phones_own_back_ends_a_conversation_and_the_visit_can_be_continued(phone, sarvam):
    p = phone()
    p.join(send_audio=True, limits={"pathways": ["conversation"]})
    p.start()
    while not p.tab.locator(".choice").count():
        p.speak()
        p.tab.locator(".result").wait_for()
        p.tap("next")
        p.tab.locator(".choice, .say").first.wait_for()
    p.tab.locator(".choice").first.click()
    p.tab.locator(".said p").first.wait_for()
    p.tap("speak")
    p.tab.locator(".capsule.live").wait_for()
    p.tab.evaluate("history.back()")
    p.button("resume").wait_for()
    assert p.tab.evaluate("mic.track.readyState") == "ended"
    p.tab.wait_for_timeout(1500)
    assert p.button("resume").count() == 1  # neither the partner nor the last question comes back by itself
    p.tap("resume")
    p.tab.locator("h1", has_text=p.words["choose_scene"]).wait_for()
    p.tab.evaluate("history.back()")
    p.button("resume").wait_for()

