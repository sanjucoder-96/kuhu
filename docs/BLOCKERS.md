# What only people can do

Everything else has been done or can be done without them. Sorted by what it holds up. Last updated on 26 December 2026.

## Before the hackathon closes

| | What | Who | How, and how long | What it unblocks |
|---|---|---|---|---|
| 1 | **Try Kuhu with a real Sarvam key** | Whoever has the key | Put it in `.env`, run `python scripts/check_sarvam.py`. 5 minutes | No Sarvam call has ever been made by the tests. Everything about it was checked against a stand-in |
| 2 | **Set data retention to "No retention"** | Owner of the Sarvam workspace | Sarvam's dashboard, 1 minute | By default Sarvam keeps what it is sent, and the question that people answer in Kuhu does not say so. Do this before anyone else speaks into it |
| 3 | **Try it on real phones** | Anyone, one Android and one iPhone at least | [deploy/README.md](../deploy/README.md), part A, then `/check/`, then one visit. 15 minutes for each phone | Whether phones change loudness by themselves, and how the moving photographs run. No real phone has been tested: the pages were tried in Chrome, Firefox and WebKit on a computer |
| 4 | **Ask the organisers whether the voice model may be named** | The entrant | One message | The README says "Sarvam's latest TTS model". The name is in `app/config.py` |
| 5 | **Choose a licence for Kuhu** | The owner | Add `LICENSE`. MIT or Apache 2.0 are usual | Without one, nobody may reuse the code, although it is public |
| 6 | **A public address**, if judges should open it | The owner, with a domain and a small server | [deploy/README.md](../deploy/README.md), part B. About an hour | A certificate from a public authority has not been tried |

## Before a patient uses it

| | What | Who | How, and how long |
|---|---|---|---|
| 7 | Exercises, limits, stop rules, wording about pain | A speech therapist | [review/therapist.md](review/therapist.md), 30 minutes |
| 8 | Is it right that Kuhu misses small changes so that it rarely announces false ones? | A speech therapist | The table in [VALIDATION.md](VALIDATION.md) |
| 9 | Every Hindi and Telugu sentence, and how the voices sound | A native speaker of each | [review/wording.csv](review/wording.csv), about an hour. None has been read by one yet. Start with what is new or changed in 0.4: `tagline`, `koel_line`, `ways` and `way_…`, `honest`, `honest_why`, `try_fool`, `therapist_why`, `memory_why`, `credits`, `leaf_one`, `leaf_days`, `band_now`, `mic_ask`, `say_stronger`, `talk_unmeasured`, `w_unclear_voice`, `w_too_short`, `w_other_voice`, `do_first`, `do_loudness`, `do_hidden`, `do_pacing`, `f_strong`, `f_softer`, `f_too_strong`, `f_rushed`, and the page for a wrong address (`app/static/404.html`) |
| 10 | Someone living with Parkinson's or dysarthria tries the buttons, the waiting times and the reading size | Two or three people, with a carer if they like | One visit, watched, without giving help |
| 11 | Data protection advice (India's DPDP Act and rules), an agreement with Sarvam as processor, and whether medical device rules apply | A lawyer | |
| 12 | A security test by somebody else | An independent tester | |

## Before anything can be claimed about speech

| | What | Who | Why |
|---|---|---|---|
| 13 | The **Hindi Dysarthric Speech Database** | Signed by the head of a department, sent to IIT Roorkee | The only Hindi recordings found. Academic use only ([DATA.md](DATA.md)) |
| 14 | The Tamil SSNCE set | Through LDC, under its agreement | The second Indian language |
| 15 | The **same patients on ten or more days**, same text, same phone | A clinic, with consent and ethics approval | How much patients vary from day to day decides how good the change rule is. No such set was found in any language |
| 16 | A controlled study | Speech therapists and researchers | Whether practising with Kuhu helps anyone. Nothing in this repository can answer that |
| 17 | Written permission from the University of Toronto | Only if a company wants to use TORGO | Its licence is for academic, non-profit work |
| 18 | Ask Sarvam for the licence of its Python SDK | The owner | Version 0.1.52 states none |
