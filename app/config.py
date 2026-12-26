"""Settings from the environment or a local .env file.  The Sarvam key never leaves the server."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VERSION = "0.4.0"
LANGS = {"en": "en-IN", "hi": "hi-IN", "te": "te-IN"}
#: the service's own default is an advertising voice; these are made for conversation
VOICES = {"en": "aparna_en_companion", "hi": "roopa_hi_companion", "te": "kavitha_te_conversation"}


def _read_env_file(path: Path) -> None:
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return
    for line in lines:
        key, found, value = line.strip().partition("=")
        if found and not key.startswith("#"):
            os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


@dataclass(frozen=True)
class Settings:
    api_key: str | None = field(default=None, repr=False)
    database: str = str(ROOT / "data" / "kuhu.db")
    stt_model: str = "saaras:v4"
    chat_model: str = "sarvam-105b-conversations"
    tts_model: str = "bulbul:v4-flash"
    #: voice name per language; empty means the model's own default
    speakers: dict[str, str] = field(default_factory=lambda: dict(VOICES))
    timeout_s: float = 12.0
    max_seconds: float = 60.0
    #: start thinking of the answer while the person may still be pausing
    ahead: bool = True
    #: limits on paid calls, so that a public demo cannot drain the account
    calls_per_minute: int = 40
    calls_per_day: int = 1500
    #: code that lets a therapist account receive real people; made on first run when empty
    therapist_code: str | None = field(default=None, repr=False)
    #: records of someone who has not opened the app for this long are erased
    keep_days: int = 365
    #: the app is behind a proxy that sets X-Forwarded-For and X-Forwarded-Proto
    behind_proxy: bool = False
    #: the public page /demo/ may have sounds measured without an account; nothing is kept
    demo: bool = True
    #: answers also say what the measuring heard and why a number is missing (app/diagnostics.py); for developers
    diagnostics: bool = False


def load() -> Settings:
    _read_env_file(ROOT / ".env")
    env = os.environ.get
    yes = lambda name, usual: (env(name) or ("1" if usual else "0")).lower() in ("1", "true", "yes", "on")  # noqa: E731
    return Settings(
        api_key=env("SARVAM_API_KEY") or None,
        database=env("KUHU_DATABASE") or Settings.database,
        stt_model=env("SARVAM_STT_MODEL") or Settings.stt_model,
        chat_model=env("SARVAM_CHAT_MODEL") or Settings.chat_model,
        tts_model=env("SARVAM_TTS_MODEL") or Settings.tts_model,
        speakers={lang: env(f"SARVAM_VOICE_{lang.upper()}", VOICES[lang]) for lang in LANGS},
        ahead=yes("KUHU_THINK_AHEAD", True),
        calls_per_minute=int(env("KUHU_CALLS_PER_MINUTE") or Settings.calls_per_minute),
        calls_per_day=int(env("KUHU_CALLS_PER_DAY") or Settings.calls_per_day),
        therapist_code=env("KUHU_THERAPIST_CODE") or None,
        keep_days=int(env("KUHU_KEEP_DAYS") or Settings.keep_days),
        behind_proxy=yes("KUHU_BEHIND_PROXY", False),
        demo=yes("KUHU_DEMO", True),
        diagnostics=yes("KUHU_DIAGNOSTICS", False),
    )
