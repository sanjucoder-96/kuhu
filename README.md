# Kuhu

Voice practice for people living with Parkinson's or dysarthria, in English, Hindi and Telugu.

*Kuhu* is the call of the koel, a bird that is heard long before it is seen. In the app the koel sits on a mango branch before
sunrise and your voice is its call: it has to reach the lit window across the lane, without waking the cat.

> **What this is not.** Kuhu is a practice aid and a prototype. It does not diagnose, grade severity, treat, or replace a speech
> therapist, and **nobody has shown that using it improves speech**. The exercises, the starting limits and the Hindi and Telugu
> wording have not yet been reviewed by a speech therapist or by native-speaking editors.

## What it does

| | |
|---|---|
| **Learns your usual voice** | The same short daily measure: a held vowel, pa-ta-ka and a reading. The first day is a rehearsal and the next seven make your usual |
| **Measures from the recording only** | Loudness against your own usual, melody, pauses, reading speed, pa-ta-ka speed, held sound. No language model ever produces or sees a speech number |
| **Refuses instead of guessing** | Noise, another voice, an overloaded microphone, a moved phone, or a browser that alters sound: no number, and the reason in plain words |
| **Practises five things** | Strong voice, melody, clear sounds, pacing, and conversation (family, food, shop, asking for help, clinic desk) |
| **Has a ceiling as well as a target** | Too strong is never rewarded. Rests cannot be skipped, visits get shorter when the throat is tired, and stop when it hurts |
| **Is honest about change** | "No clear change yet" until the evidence is strong, also when good and bad spells last for days. Checked against medicine times, distance and skipped days |
| **Talks with you** | A conversation partner that waits as long as *your* pauses need, can be interrupted, and works hands-free |
| **Lets a therapist guide** | Shared by a code, for a time you choose, and stopped with one tap. They see measurements and set targets, ceiling, rest and dose |
| **Memory cards, kept separate** | A photo-and-talk aid led by a caregiver, for someone living with dementia. Own page, own code, never scored, never leaves the phone |

## Run it

Needs Python 3.11 or newer.

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env             # optional: put your Sarvam key in it
python -m app
```

Open <http://localhost:8000>. Without a key everything works except live conversation, Sarvam's voice and "words caught".

With a key:

1. `python scripts/check_sarvam.py` tries every Sarvam call that Kuhu makes, in all three languages, and times them.
2. In Sarvam's dashboard, set **data retention to "No retention"**. By default the service keeps what it is sent until the workspace owner
   changes this ([Sarvam docs](https://docs.sarvam.ai/api/platform/data-retention)).

| Page | For |
|---|---|
| `/` | The person who practises, and the therapist (choose "I am a speech therapist"; the code is printed when the server first starts) |
| `/check/` | Does this phone change loudness by itself? It plays two sounds and listens to itself |
| `/demo/` | **Try to fool it.** Three small experiments, no account needed. A good place to begin: [docs/DEMO.md](docs/DEMO.md) |
| `/evidence/` | Every benchmark, sorted by the kind of proof it is, what went against Kuhu, and what has not been tested |
| `/memory/` | Memory cards |

Browsers allow the microphone only on `localhost` or over **https**. [deploy/README.md](deploy/README.md) shows how to try Kuhu on a phone in five
minutes, and how to run it on a server with a certificate, backups and a check from outside.

To see the therapist's desk with data, press "Add simulated people"; every page that shows them says so.

## Where Sarvam is used

| Product | Used for | Without it |
|---|---|---|
| Speech to text | What was said in conversation (mixed Hindi-English kept as spoken), and how many words of a reading a machine caught | Written conversations |
| Sarvam-105B | The partner's next line, which plain code may refuse | Written conversations |
| Sarvam's latest TTS model | Exercises and the partner's lines read aloud | The phone's own voice, or text |

Nothing is sent to Sarvam unless the person has ticked that box, and it is asked again at every step. See
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for how the waiting time is hidden.

## What is known about how well it works

The numbers are on `/evidence/`, written there by the scripts in `bench/`. The method and the weak points are in
[docs/VALIDATION.md](docs/VALIDATION.md). These are engineering tests on simulated people, made-up sounds, volunteers' recordings and public
recordings of people with Parkinson's and aphasia. **They are not clinical evidence.**

The held-out test, with its questions written down before the sound was opened (50 healthy speakers, 95% intervals):

| | Kuhu | A t-test at every visit | "2 dB off the usual" |
|---|---|---|---|
| Calls a change when nothing was changed | 4% (0.5 to 13.7) | 36% | 84% |
| Finds that someone now speaks loudly | 94% (83 to 99) | 100% | 100% |
| Finds a change of 5 dB | 60% (45 to 74) | 100% | 100% |
| Finds a change of 3 dB | 26% (15 to 40) | 92% | 100% |

Kuhu is slow to speak on purpose: it misses small changes so that it rarely announces one that is not there. No open recordings of Hindi or
Telugu speakers with dysarthria were found, so nothing is known about them yet ([docs/DATA.md](docs/DATA.md)).

## Layout

```
app/acoustics.py   every speech measurement (numpy)      app/change.py     has it really changed?
app/practice.py    plans, limits, cautions, progress     app/partner.py    what the conversation partner may say
app/sarvam.py      the only file that calls Sarvam       app/security.py   headers, limits, request checks
app/store.py       SQLite                                app/records.py    check, back up and restore the records
app/routes/        the web API                           deploy/           https with two containers, and a check from outside
app/content/       exercises and screen words, one file per language
app/static/        the interface: plain JavaScript modules, one stylesheet, no build step
bench/             the scripts behind every number       tests/            pytest; tests/browser drives real Chrome
docs/              architecture, security, validation, licences of the recordings, and sheets for reviewers
scripts/           try every Sarvam call; make the review sheets; pack a release
```

```bash
pip install -r requirements-dev.txt
python -m pytest --ignore tests/browser     # about 15 seconds
python -m pytest tests/browser -n 4         # about 5 minutes, needs Google Chrome
```

The accessibility test also needs `tests/browser/axe.min.js` (from `npm pack axe-core`); it is skipped without it.

To add a language, copy `app/content/en.json`, translate it, and add it to `LANGS` and `VOICES` in `app/config.py`, to `STYLE` and
the word lists in `app/partner.py`, and to the language buttons in `app/static/js/main.js`. The tests check that every language file
has the same shape.

## Looking after the records

```bash
python -m app.records backup kuhu-backup.db     # safe while Kuhu runs
python -m app.records restore kuhu-backup.db    # stop Kuhu first; the present file is kept beside it
```

A backup is health data: encrypt it, and delete it after a fixed time.

## Help wanted, from people

Everything that needs a person, a key or a signature is in [docs/BLOCKERS.md](docs/BLOCKERS.md). The quickest helps:

- **A speech therapist:** [docs/review/therapist.md](docs/review/therapist.md)
- **Native speakers of Hindi and Telugu:** [docs/review/wording.csv](docs/review/wording.csv), and the voices from
  `python scripts/check_sarvam.py --voices voices/`
- **Anyone with a phone:** open `/check/` and send the report

## Licences

Kuhu itself has **no licence yet**, so for now nobody else may reuse the code. No recording is part of this repository; where each one comes from
and what it may be used for is in [docs/DATA.md](docs/DATA.md). `python scripts/release.py kuhu.zip` packs a release and refuses recordings, records,
keys, and results that rest on recordings for academic use only. Fonts: Tiro and Anek (SIL Open Font License, in `app/static/fonts`).
