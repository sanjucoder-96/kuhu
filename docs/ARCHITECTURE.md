# How Kuhu is built

One Python process, one SQLite file, and a web page without a build step. There is nothing else to run.

```mermaid
flowchart LR
  subgraph Phone
    mic[Microphone<br/>processing asked off] --> rec[Recorder<br/>16 kHz, room sound before and after]
    rec --> live[Live lane<br/>approximate, never stored]
  end
  subgraph Server
    api[Web API<br/>routes/] --> dsp[acoustics.py<br/>every speech number]
    dsp --> rules[practice.py, change.py<br/>fixed rules]
    rules --> db[(SQLite<br/>numbers only)]
    demo[/demo/<br/>no account, nothing kept/] --> dsp
    api --> guard[partner.py<br/>what may be said]
  end
  subgraph Sarvam
    stt[Speech to text] --> chat[Sarvam-105B] --> tts[Text to speech]
  end
  rec -- one recording --> api
  api -- only with permission --> stt
  chat -- a proposal --> guard
  guard -- an allowed line --> tts
  memory[Memory cards<br/>own page, own storage] -. shares only the stylesheet .- Phone
```

## The line that is never crossed

Speech numbers come from `app/acoustics.py`, which is numpy and nothing else. The language model never sees one and never makes
one. In the other direction, nothing the model writes reaches the person until `partner.allowed` has read it: right script, short
enough, stays in the scene, no remark about how the person speaks, no medical or money advice. A refused line is replaced by the
written scene, so the worst case is a slightly less personal conversation.

## One recording, step by step

1. The page asks the browser for the microphone with echo cancellation, gain control and noise suppression **off**, then reads back
   what it got. The answer is `off`, `unverified` (Safari reports only echo cancellation), `unknown` or `on`.
2. An AudioWorklet (or ScriptProcessor on old browsers) collects sound. The first 0.7 s and the last moments are the room itself.
3. The page notices what only it can know: a microphone at full scale, a phone call in the middle, a track that ended, silence made of zeros.
4. The recording is sent once with a number of its own. If the answer is lost the same number is sent again and is not counted twice.
5. The server finds speech by level *and* periodicity, estimates the room from the quiet parts, and measures. Each measure has its
   own conditions; one that is not met gives `None` and a reason.
6. The recording is dropped. Numbers, reasons and the answer that was given are stored in one step, all or nothing. A retry after a crash or a
   lost connection gets the same answer.

| Measure | How | Withheld when |
|---|---|---|
| Loudness | Energy of the voiced parts less the room, dB below full scale, shown only against the person's own usual | Browser processing on or unknown, room below 15 dB, more than 0.3% of the sound at full scale, moved room, another voice close by |
| Balance | Energy above against below 1 kHz | As loudness, but already from 0.05% at full scale. Used to tell a stronger voice from a nearer phone |
| Melody | Middle 80% of pitch in semitones (normalised autocorrelation with a path search) | Another voice, less than 1 s of voice |
| Pauses | Gaps of 0.25 s or more between speech | Room below 25 dB, sudden noises, another voice |
| Reading speed | Syllables of the known text over speaking time | As pauses |
| Pa-ta-ka | Onsets of the envelope between 200 and 1500 Hz | Another voice, fewer than 6 syllables |
| Held sound | Longest stretch of mostly periodic sound | Cut off |

## Has it changed?

`app/change.py` keeps one value per day, in a separate series for each device and each reading text. Day 1 is a rehearsal and days 2 to 8 are
the usual. After every later day it weighs two stories:

- *Something changed after some day.* Averaged over all such days.
- *Nothing changed, but good and bad spells last.* Four strengths of day-to-day resemblance are tried, and the one that explains the numbers best is
  the one that has to be beaten.

Neither story needs to know how variable the person is. By Ville's inequality the chance of ever passing 5 when nothing changed is at most 1
in 5, for bell-shaped days and any of the four strengths, however often it is looked at. In simulation it is between 1 and 8% in a month. The six
measures beside loudness need 10. Nothing under 1.5 dB is called a change of loudness.

A clear change is then checked for ordinary explanations (medicine times, distance to the phone, skipped days) and is shown as "there may be
an ordinary reason" if one fits. Why the rule of v0.2 was replaced, and what the new one misses, is in [VALIDATION.md](VALIDATION.md).

## Taking turns

The largest part of the wait in a voice conversation is deciding that the person has finished. For someone who pauses for two
seconds in mid-sentence a short fixed wait means being cut off all the time.

- **Patience is personal.** The wait comes from the longest pauses in this person's own readings (1.8 to 4 s; 2.5 s before that is known).
- **The wait is used.** At 40% of it the page already sends what it has. The server listens, thinks and makes the voice. If only silence
  followed, that answer is used; if the person went on, it is thrown away. At most two early starts per turn.
- **The person may interrupt.** Pressing "Speak" stops the voice at once.
- **Not heard is a fact.** The partner asks to repeat only when the *measured* sound was soft or silent, once a turn and twice a conversation.
- **Emergencies.** "Chest pain" or "I want to die" stops the practice and offers 112 or Tele-MANAS 14416. This is plain text matching:
  a safety net with holes, not a monitor.

Turns go through the direct speech-to-text and text-to-speech calls. Sarvam's streaming interfaces would save roughly the time of
uploading and the first part of the voice; they are the next step once real timings show where the time goes.

## When something breaks

| What | What happens |
|---|---|
| The connection is lost while a recording is sent | The page keeps it and sends it again under the same number. It counts once |
| The server is killed at any moment | Whatever was answered is on disk. The person is still signed in and the visit goes on |
| The disk is full, or the records are locked | A plain sentence and a "try again", and nothing is half stored |
| The record file is damaged | Kuhu refuses to start, leaves the file as it is and says how to put a backup back |
| Sarvam is slow or down | The conversation goes on from the written scene, and measuring is not affected |

`python -m app.records check | backup | restore` looks after the file, and can copy it while Kuhu runs. `/api/health` tells a watchdog whether records can
be written. `deploy/` puts it all on https with two containers and holds a check of the running site from outside.

## The demonstration

`/demo/` sends made-up sounds to the same measuring code as everyone else's, without an account and without keeping anything. The change rule runs there
as a small JavaScript copy, and a browser test compares it with the Python rule.

## Choices and what they cost

| Choice | Why | Cost |
|---|---|---|
| Sound is measured on the server, not in the page | One tested engine for all phones; the page stays small on old phones | Needs a connection; the live lane is only approximate |
| numpy instead of Praat or a neural model | Every step can be read and explained; 5 ms per second of speech | Pitch tracking had to be checked against Praat and pYIN |
| Refuse rather than estimate | A wrong number shown to a patient is worse than none | In noisy homes many numbers will be missing |
| Never compare microphones, or texts | Two phones differ by several dB for the same voice, and so do two readings | A new phone or a new language starts a new usual |
| A change needs strong evidence | False hope is worse than late news | A true 5 dB change takes two to three weeks to show, a smaller one longer |
| No passwords, one random key | Nothing to remember or reuse; works with a carer or a printed card | Whoever has the key has the account; a lost key means a lost history |
| SQLite and one process | A clinic or a student can run it | One machine; not for thousands of people at once |
| No framework, no build step | Loads fast, nothing to update, can be read | More code of our own for the interface |
| Memory cards share no code | Dementia care has other needs and other risks than speech exercise | A little repetition |

## Browsers

| | Processing can be switched off | Kuhu |
|---|---|---|
| Chrome, Edge, Samsung Internet | Yes, and it says so | Scores |
| Firefox | Yes, and it says so | Scores |
| Safari, all browsers on iPhone | Only echo cancellation is reported | Scores with stricter room checks (`unverified`); the user's own "Voice Isolation" cannot be seen, so run `/check/` |
| Pages inside other apps (Instagram, WhatsApp) | Microphone often missing | Explains, and asks to open Chrome or Safari |

Handled on the way: phone calls and app switches (the take is void, nothing counted), microphones that deliver only zeros, audio
contexts that stop, headsets plugged in between tries, screens that would go dark, and double taps from tremor.
