# Security, consent and retention

A review by the author's tools, not by an independent expert. Before real health data is used, get one, together with advice on
India's data protection law and on whether medical device rules apply.

## What is kept, and for how long

| Data | Where | Until |
|---|---|---|
| Recordings | Memory of the server while they are measured (a fraction of a second) | Dropped after the answer. Never written to disk or logs |
| The copy of a recording that is prepared for speech recognition, only with permission | Memory, until it has been sent | Dropped with the recording. No number is ever taken from it |
| Recordings sent to Sarvam, only with permission | Sarvam | **Sarvam's setting. The default keeps them.** Set "No retention" in the dashboard |
| What was said in a conversation | Memory, for the length of the visit | The visit ends, permission is withdrawn, or the server stops |
| Speech numbers, comfort, medicine times, notes | SQLite | The person deletes them, or a year without opening the app |
| Name, language | SQLite | As above |
| Sign-in key | Only its hash | Replaced or deleted |
| Which permission was given, in which words, when | SQLite | With the account |
| Who opened a person's records | SQLite, shown to the person | With the account |
| Memory cards | The phone's own storage | Deleted on the phone |
| Sounds sent by the public demonstration | Memory, while they are measured | Dropped after the answer |
| How a recording was judged (`KUHU_DIAGNOSTICS=1`, for developers, off as delivered) | Only in the answer to whoever sent the recording | Never written to disk or logs. Times, levels and pitch, no sound and no words |
| Backups | Wherever you put them | **You delete them.** Someone who erased their account is still in older copies |

## Consent

Two separate questions, neither ticked beforehand: keeping measurements (needed), and sending recordings to Sarvam (optional). The
exact sentence the person agreed to is stored. Permission is read again at every step: withdrawing it in the middle of a turn drops
the words already heard, cancels the answer being made, and the conversation goes on from the written scene.

Sharing with a therapist takes two steps. The person enters a code, sees *whose* it is, chooses 90, 180 or 365 days, and can stop at
any time. A person can export everything as a file and delete everything, both without asking anyone.

## Who can do what

| | Person | Therapist with a share | Therapist without | Anyone else |
|---|---|---|---|---|
| Own records | read, export, delete | | | |
| Someone's measurements | | read, logged | no (404, as if they did not exist) | no |
| Someone's limits and notes | read | write | no | no |
| Register as a therapist | | | | only with the clinic's code |

The clinic's code shows that someone was let in by whoever runs the server. It does not show that they are a speech therapist.

## Threats considered

| Threat | What stands in its way |
|---|---|
| Another website uses the signed-in browser | `SameSite=Strict` cookie limited to `/api`, a header that other sites cannot send, Origin compared with Host |
| Script injected through a name, a note or the model's words | Text is only ever inserted as text; Content-Security-Policy allows no inline script or style and no other host |
| Stealing the session from a script | `HttpOnly`; the key is never stored in the page |
| Guessing keys or codes | Long random keys, hashed; 10 tries in 10 minutes for signing in, 10 an hour for sharing codes |
| A stolen or shared phone | "Sign out everywhere", a new key that ends the old one |
| Draining the Sarvam account | Limits per person, per minute and per day; the voice reads only sentences that Kuhu wrote or the partner was allowed to say |
| Huge or malformed uploads | Size checked before and while reading; the sound parser accepts one format; fuzzed |
| Overloading the public demonstration | 24 seconds at most, 150 sounds in ten minutes per address, no Sarvam call, and `KUHU_DEMO=0` switches it off |
| Losing or damaging records | Recording and answer in one transaction; a damaged file is left exactly as it is; backup while running, and a restore that refuses a broken copy |
| Breaking out of the container | No root, read-only disk, every extra right dropped, reachable only through the proxy |
| Publishing recordings or keys by accident | `scripts/release.py` refuses sound files, records, keys, results from restricted recordings and stray files |
| A spoken instruction to the model ("ignore your rules") | The model has no tools and no data, and plain code reads every line before it is used |
| Reading someone else's records by changing a number in the address | Every query is tied to the signed-in account or to a live share; tested for every route |
| Forged client addresses behind a proxy | Only the last hop is believed, and only with `KUHU_BEHIND_PROXY=1` |
| Secrets in the repository or in logs | `.env` is ignored by git, no request logging, error messages carry no spoken words |

## Known gaps

- The database file is not encrypted, and neither are its backups. Use an encrypted disk, encrypt the copies, and delete them after a fixed time.
- Therapists' identity is not verified, and there is no second factor.
- Rate limits live in memory: they reset with the server and do not work across several servers.
- A lost key cannot be recovered. That is deliberate, and it will hurt someone some day.
- The free tunnel for trying a phone (`deploy/README.md`, A) lets the tunnel's operator see the traffic. It is for your own voice, not a patient's.
- No independent penetration test. No formal data protection impact assessment. No signed agreement with Sarvam as a processor.
- India's data protection rules (2025) ask for more than is here: a named contact, breach notices, a notice before erasing an inactive
  account, and logs kept for a year.

## How it was tested

On 25 December 2026, all by the author's own tools:

- `tests/test_security.py`: every route without a session, with the wrong role, with someone else's number, cross-site, oversized, malformed.
- `tests/test_recovery.py`: the server killed again and again in the middle of a visit, a full disk, locked records, a damaged file, the same recording
  sent many times at once, backup while writing, restore of good and broken copies.
- `tests/browser`: a stored script in names and notes, keys and sessions out of reach of scripts, deletion, sharing, lost connection, the memory page cut off
  from the network.
- `deploy/check.py` against the running containers over https: 24 checks of redirect, headers, cookies, forged addresses and private paths.
- `bandit` on the code (nothing at medium or above), `ruff` with its security rules, and `pip-audit` on the libraries (no known vulnerability that day).
