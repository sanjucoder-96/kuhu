"""The Sarvam client against a stand-in that behaves like the real SDK, including its failures."""
import asyncio
import base64
from types import SimpleNamespace as N

import pytest

from app.config import Settings
from app.sarvam import Sarvam, SarvamError


class Refused(Exception):
    def __init__(self, status):
        self.status_code = status


class Stub:
    """Each call takes its next answer from ``script``: an exception, a number of seconds, or None."""

    def __init__(self, *script):
        self.script, self.calls = list(script), []
        self.speech_to_text = N(transcribe=self._listen)
        self.chat = N(completions=self._think)
        self.text_to_speech = N(convert=self._speak)

    async def _next(self, kind, request):
        self.calls.append((kind, request))
        step = self.script.pop(0) if self.script else None
        if isinstance(step, Exception):
            raise step
        await asyncio.sleep(step or 0)

    async def _listen(self, **k):
        await self._next("listen", k)
        return N(transcript=" hello ")

    async def _think(self, **k):
        await self._next("think", k)
        return N(choices=[N(message=N(content=" Hi. "))])

    async def _speak(self, **k):
        await self._next("speak", k)
        return N(audios=[base64.b64encode(b"RIFFx").decode()])


def client(*script, **settings):
    stub = Stub(*script)
    return Sarvam(Settings(**{"timeout_s": 2, **settings}), client=stub), stub


def run(work):
    return asyncio.run(work)


def test_requests_follow_the_documented_shape():
    s, stub = client()
    async def all_three():
        return await s.transcribe(b"w", "hi"), await s.transcribe(b"w", "hi", talk=True), await s.reply("sys", []), await s.speak("नमस्ते", "hi")
    assert run(all_three()) == ("hello", "hello", "Hi.", b"RIFFx")
    listen, talk, think, speak = (c[1] for c in stub.calls)
    assert listen["mode"] == "verbatim" and talk["mode"] == "codemix" and listen["language_code"] == "hi-IN"
    assert think["model"] == "sarvam-105b-conversations" and "reasoning_effort" not in think
    assert speak["speaker"] == "roopa_hi_companion" and speak["enable_preprocessing"] is True


def test_the_real_sdk_accepts_these_parameters():
    """Guards against a renamed parameter: every keyword must exist in the installed SDK."""
    import inspect

    from sarvamai import AsyncSarvamAI
    s, stub = client()
    async def all_three():
        await s.transcribe(b"w", "te"), await s.reply("sys", []), await s.speak("x", "te")
    run(all_three())
    real = AsyncSarvamAI(api_subscription_key="x")
    for (_, request), method in zip(stub.calls, (real.speech_to_text.transcribe, real.chat.completions, real.text_to_speech.convert), strict=True):
        assert set(request) <= set(inspect.signature(method).parameters), method


def test_a_busy_service_is_tried_once_more():
    s, stub = client(Refused(429))
    assert run(s.transcribe(b"w", "en")) == "hello" and len(stub.calls) == 2
    s, stub = client(Refused(503), Refused(503))
    with pytest.raises(SarvamError) as e:
        run(s.transcribe(b"w", "en"))
    assert e.value.code == "busy" and len(stub.calls) == 2


@pytest.mark.parametrize("status,code", [(401, "key"), (403, "key"), (402, "credits"), (500, "failed")])
def test_other_failures_are_not_repeated(status, code):
    s, stub = client(Refused(status))
    with pytest.raises(SarvamError) as e:
        run(s.reply("sys", []))
    assert e.value.code == code and len(stub.calls) == 1


def test_a_slow_service_is_given_up_on():
    s, _ = client(5, timeout_s=0.2)
    with pytest.raises(SarvamError) as e:
        run(s.reply("sys", []))
    assert e.value.code == "slow"


def test_a_retired_voice_falls_back_to_the_default():
    s, stub = client(Refused(400))
    assert run(s.speak("hi", "en")) == b"RIFFx"
    assert "speaker" not in stub.calls[1][1]
    run(s.speak("another", "en"))
    assert "speaker" not in stub.calls[2][1]


def test_the_same_line_is_made_once():
    s, stub = client(0.05)
    async def twice():
        return await asyncio.gather(s.speak("hi", "en"), s.speak("hi", "en"))
    assert run(twice()) == [b"RIFFx"] * 2 and len(stub.calls) == 1


def test_spending_has_a_ceiling():
    s, stub = client(calls_per_minute=2)
    async def three():
        for _ in range(3):
            await s.transcribe(b"w", "en")
    with pytest.raises(SarvamError) as e:
        run(three())
    assert e.value.code == "limit" and len(stub.calls) == 2


def test_errors_never_carry_what_was_said():
    class Leaky(Exception):
        status_code = 400

        def __str__(self):
            return "bad request: my private words"
    s, _ = client(Leaky())
    with pytest.raises(SarvamError) as e:
        run(s.reply("sys", [{"role": "user", "content": "my private words"}]))
    assert "private" not in str(e.value)


def test_the_key_is_never_printed():
    assert "sk-secret" not in repr(Settings(api_key="sk-secret", therapist_code="sk-secret"))
