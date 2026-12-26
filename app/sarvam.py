"""The only file that talks to Sarvam: words in, words out, and a voice.

Nothing here produces a number about anyone's speech.  Every caller has an offline path,
so a failure is reported and the practice carries on.
"""

from __future__ import annotations

import asyncio
import base64
import random
from collections import OrderedDict, defaultdict, deque
from time import monotonic
from typing import Any

from .config import LANGS, Settings


class SarvamError(RuntimeError):
    """``code`` is one of: key, credits, busy, limit, slow, failed."""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code


def _error(exc: Exception) -> SarvamError:
    status = getattr(exc, "status_code", None)
    code = {401: "key", 403: "key", 402: "credits", 429: "busy", 503: "busy"}.get(status, "failed")
    # The name of the error only: the message could repeat what someone said.
    return SarvamError(code, f"{type(exc).__name__} {status or ''}".strip())


class Sarvam:
    def __init__(self, settings: Settings, client: Any | None = None):
        self.settings = settings
        if client is None and settings.api_key:
            from sarvamai import AsyncSarvamAI  # not needed offline

            client = AsyncSarvamAI(api_subscription_key=settings.api_key, timeout=settings.timeout_s)
        self.client = client
        self._recent: deque[float] = deque()
        self._voices: OrderedDict[tuple[str, str], bytes] = OrderedDict()
        self._making: dict[tuple[str, str], asyncio.Task] = {}
        self._bad_voices: set[str] = set()
        #: seconds taken by the last calls of each kind, for the operator's status page
        self.times: dict[str, deque[float]] = defaultdict(lambda: deque(maxlen=200))
        self.failures: dict[str, int] = defaultdict(int)

    @property
    def online(self) -> bool:
        return self.client is not None

    def _spend(self) -> None:
        if not self.online:
            raise SarvamError("key", "no key is set")
        now = monotonic()
        while self._recent and now - self._recent[0] > 86_400:
            self._recent.popleft()
        last_minute = sum(1 for t in self._recent if now - t < 60)
        if last_minute >= self.settings.calls_per_minute or len(self._recent) >= self.settings.calls_per_day:
            raise SarvamError("limit")
        self._recent.append(now)

    async def _ask(self, kind: str, call, *, tries: int = 2):
        """One request, with a second try when the service was only busy, and a firm end."""
        deadline = monotonic() + self.settings.timeout_s
        for attempt in range(tries):
            self._spend()
            began = monotonic()
            try:
                answer = await asyncio.wait_for(call(), max(0.1, deadline - began))
                self.times[kind].append(monotonic() - began)
                return answer
            except TimeoutError as exc:
                self.failures[kind] += 1
                raise SarvamError("slow") from exc
            except Exception as exc:  # noqa: BLE001 - the SDK has many error types
                error = _error(exc)
                wait = 0.4 * 2**attempt * (1 + random.random() / 2)
                if error.code != "busy" or attempt + 1 == tries or monotonic() + wait > deadline:
                    self.failures[kind] += 1
                    raise error from exc
                await asyncio.sleep(wait)
        raise AssertionError("unreachable")

    async def transcribe(self, wav: bytes, lang: str, *, talk: bool = False) -> str:
        """What a machine listener heard.

        Reading aloud is transcribed verbatim, without a hint of the expected words.  Talk uses
        "codemix": everyday Hindi and Telugu are full of English words, and this keeps them.
        """
        reply = await self._ask("listen", lambda: self.client.speech_to_text.transcribe(
            file=("speech.wav", wav, "audio/wav"), model=self.settings.stt_model,
            mode="codemix" if talk else "verbatim", language_code=LANGS[lang]))
        return (reply.transcript or "").strip()

    async def reply(self, system: str, turns: list[dict[str, str]]) -> str:
        """The conversation partner's next line.  ``partner.allowed`` decides if it is used."""
        request: dict[str, Any] = {
            "model": self.settings.chat_model, "messages": [{"role": "system", "content": system}, *turns],
            "temperature": 0.5, "max_tokens": 160,
        }
        if not self.settings.chat_model.endswith("-conversations"):
            request["reasoning_effort"] = None  # thinking adds seconds and counts towards max_tokens
        answer = await self._ask("think", lambda: self.client.chat.completions(**request))
        return ((answer.choices[0].message.content if answer.choices else None) or "").strip()

    async def speak(self, text: str, lang: str) -> bytes:
        """WAV audio.  Two people asking for the same line at once cause one request."""
        key = (lang, text)
        if key in self._voices:
            self._voices.move_to_end(key)
            return self._voices[key]
        if key not in self._making:
            self._making[key] = asyncio.create_task(self._make_voice(text, lang))
            self._making[key].add_done_callback(lambda task: (self._making.pop(key, None), task.cancelled() or task.exception()))
        return await asyncio.shield(self._making[key])

    async def _make_voice(self, text: str, lang: str) -> bytes:
        request = {"text": text, "language_code": LANGS[lang], "model": self.settings.tts_model, "output_audio_codec": "wav",
                   "speech_sample_rate": 24000, "pace": 0.92, "enable_preprocessing": True}
        speaker = self.settings.speakers.get(lang)
        if speaker and speaker not in self._bad_voices:
            try:
                reply = await self._ask("speak", lambda: self.client.text_to_speech.convert(**request, speaker=speaker))
            except SarvamError as exc:
                if getattr(exc.__cause__, "status_code", None) not in (400, 422):
                    raise
                self._bad_voices.add(speaker)  # renamed or retired: use the model's own voice from now on
                reply = await self._ask("speak", lambda: self.client.text_to_speech.convert(**request))
        else:
            reply = await self._ask("speak", lambda: self.client.text_to_speech.convert(**request))
        audio = base64.b64decode(reply.audios[0])
        self._voices[(lang, text)] = audio
        while len(self._voices) > 300:
            self._voices.popitem(last=False)
        return audio

    def forget(self, texts: list[tuple[str, str]]) -> None:
        for key in texts:
            self._voices.pop(key, None)
