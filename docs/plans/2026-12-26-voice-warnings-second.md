# Second plan: the rebuilt "another voice" check, written before its test

The first version of the check [failed its test](2026-12-26-voice-warnings.md). The voices of that test are used up: they became material for the
rebuilt check below. So this test needs other voices, and nobody has opened those. This file is committed before they are opened, and the
commit date is the proof. Nothing in `app/` may change because of what comes out.

## What was learnt from the failure

About 2,100 pairs of soft and strong speech, each pair from one person who changed their strength themselves (AVID, Emozionalmente, FLEURS as
recorded), were compared with pairs from two people. A quiet voice was then followed through the whole measuring in 3,923 development recordings.

| Sign | One person, soft against strong | Is it of use? |
|---|---|---|
| Colour of the voice, the main sign of the first version | Differs nearly as much as between two people (0.70 on a scale where 0.5 is chance and 1 is perfect) | No |
| Pitch, lower | Up to 10 semitones lower in 1 of 10 pairs with very loud speech | No |
| Pitch, **higher** | More than 2.7 semitones higher in 1 of 100 pairs | **Yes**: 4 of 10 second voices are |
| How much the room blurs the voice | Weak and breathy voices look the same as distant ones | No, and it would cost people with a voice disorder most |
| A comparison of colour learnt from recordings | With the same cost for one person, wrong pauses with a second voice would fall from 24 to 18% if it was learnt on other people of the same collections, but stay at 34% if it was learnt on other collections | No |
| A voice **before the person was asked to speak** | In fewer than 2 of 100 recordings | **Yes**: in most recordings with a television |

About sixty rules were compared. The best was also the simplest.

Two mistakes of my own came to light as well. The "quiet moment" of the test was often cut from the person's own soft sentence (see the first
plan). And the listening copy lost the lowest tone of deep voices, so that men with a low voice were heard an octave too high in 2 to 12% of
their quiet moments.

## The rule

A quiet voice is the person's own unless something speaks against it. Two things do: it is more than 2 semitones **higher** than their strong
voice, over at least 0.3 s, or it was there **before they were asked to speak**. One of them makes it unclear, and then every number is worked out for both
stories and withheld only if they differ. Both, or more than 5 semitones, make it another voice. A quiet voice that runs on from the strong one
without a jump in pitch, or stands right next to it at the person's pitch, is not questioned unless it began before they were asked.

On the development recordings (not a test):

| | v0.3 | Rebuilt |
|---|---|---|
| One person, as recorded, 1,548 recordings: a number lost to the question whose voice it was | 5.9% | 0.5% |
| The same, only soft to very loud in a row, 200 recordings | 32.0% | 0.5% |
| One person, strength changed by computer, 720 recordings | 19.2% | 1.8% |
| A second voice is there, 1,415 recordings: pauses wrong without a warning | 33.6% | 24.7% |
| the same: melody; loudness | 14.7%; 0.4% | 8.4%; 0.4% |

On the voices of the failed test, which are development voices now, people who lose a number: AVID, soft to very loud in a row, 24 of 50 with v0.3 and 0 of
50; Saarbruecken vowels, healthy 9 and 1 of 80, dysarthria 1 and 0 of 21, other disorders 9 and 0 of 59; but Emozionalmente, single sentences, 1 and
**5** of 88.

**What it will miss, known beforehand:** a second voice that is as low as the person's own or lower, and that speaks only in their pauses or after
them. v0.3 noticed some of these, at the price above.

## Voices

| Set | Has anything in Kuhu met it before? | Role |
|---|---|---|
| **Saarbruecken Voice Database, other people**: 91 with a weak voice (a paralysed vocal fold, too little tension) and up to 80 healthy; one sentence and a row of vowels each | no | held-out, one person alone |
| **Emozionalmente, other actors**: 69, seven moods, recorded at home | no | held-out, one person alone |
| **SUBESCO**: 20 actors, seven moods, Bengali | no | held-out, one person alone |
| **HESD**: 8 older speakers, Central Henan Mandarin, six conditions such as irritated or asking for help | no | held-out, one person alone |
| **TORGO**: dysarthria from cerebral palsy or ALS, and controls | measured in v0.3, never for this check | held-out, one person alone; academic use only, so its result is kept out of everything published |
| **FLEURS, second half**, without the first 20 of each language | some were in the noise benchmark of v0.3 | held-out, strength changed and second voices added by computer |
| MS-SNSD noises with the voices of the published result | yes, in v0.3 | the published noise benchmark again |
| Saarbruecken, Emozionalmente and AVID of the first test | **yes, the rule was made on them** | shown beside the others, marked as seen |
| MDVR-KCL and AphasiaBD | measured before | description only: somebody else can be heard in them at times |

Free recordings of dysarthric speech that Kuhu has not met, and that may be published, were not found.

## Questions and goals, decided now

"Recordings" are rows as the script makes them; people are counted as well, because recordings of one person resemble each other. The four published
sets are taken together (`bench/alone.py`: Saarbruecken, Emozionalmente, SUBESCO, HESD; TORGO apart), in two sorts: recordings in which one person's
voice changes on the way (a row of vowels at several pitches, five moods in a row), and single sentences.

**A. One person alone: told of another voice.** Goal: in at most 1% of the recordings of each sort, and in the first sort in fewer than with v0.3.

**B. One person alone: numbers lost** because of the question whose voice it was, claimed or unclear. Goal: in the first sort, in at most half as
many recordings as with v0.3. In single sentences v0.3 lost next to nothing, so there is nothing to halve: there, in at most 1%.

**C. Strength changed by computer** (`bench/voices.py`, 120 voices). Goal: another voice claimed in at most 2% for each kind of change, and numbers
lost to the question in at most half as many recordings as with v0.3.

**D. Somebody else is really there** (the same benchmark: television and remarks). This is the safeguard. Goal: over all cases together, no number (loudness,
pauses, melody) is wrong without a warning more often than with v0.3. Loudness was wrong in only 0.4% of the development recordings, which is
four of a thousand, so for loudness a difference of less than one percentage point counts as chance. *(This last sentence was added at 15:54 UTC, while the
first part of the test was still running and before any result had been seen or any of these voices opened.)*

**E. Noise** (`bench/noise.py`). Goal: not more often wrong without a warning than in the published result of v0.3: loudness 1.7%, pauses 9.5%,
melody 5.6%.

**F. The conversation** (`bench/talk.py`) met its goal in the first test and is run again with the final code. Its voices are no longer new.

The rebuilt check goes into Kuhu only if B and D are both met. Otherwise the check of v0.3 stays, with the milder wording, and the report says so. Every
number is reported, whatever it is.

## What came out

Run once, on 26 December 2026 from 15:50 UTC, with the code as it was committed with this plan (`583e6f6` in the working history). Nothing in `app/` was
changed because of it. Later the same evening two steps were made faster, and no number moved ([at the end](#afterwards-the-same-sums-in-less-time)).

### A and B. One person alone

A number lost to the question whose voice it was, claimed or unclear. Behind the people stands the 95% interval of their share.

| New voices | Recordings, people | v0.3 | Rebuilt |
|---|---|---|---|
| Saarbruecken, healthy, a row of vowels | 80, 80 | 7 people | 2 people |
| Saarbruecken, **weak voice**, a row of vowels | 91, 91 | **17 people** | **1 person** |
| Saarbruecken, all 171, one sentence | 171, 171 | 0 | 0 |
| Emozionalmente, five moods in a row | 82, 41 | 2 recordings, 1 person | 0 |
| Emozionalmente, one sentence | 1,202, 69 | 0 | 0 |
| SUBESCO, five moods in a row | 160, 20 | 2 recordings, 2 people | 3 recordings, 2 people |
| SUBESCO, one sentence | 1,400, 20 | 0 | 0 |
| HESD, five moods in a row | 64, 8 | 0 | 0 |
| HESD, one sentence | 960, 8 | 1 recording, 1 person | 0 |
| **Together, the voice changes on the way** | 477, 240 | **28 (5.9%)**, 27 people (7.6 to 15.9%) | **6 (1.3%)**, 5 people (0.7 to 4.8%) |
| **Together, single sentences** | 3,733, 268 | 1 (0.03%), 1 person (0 to 2.1%) | 0, no one (0 to 1.4%) |

Told outright of another voice: in the first sort 28 recordings with v0.3 and 3 now (0.6%), in single sentences 1 and 0.

**Goal A is met** (at most 1% in each sort, and fewer than v0.3 in the first). **Goal B is met** (at most half as many as v0.3: 6 against 28; single
sentences at most 1%: none).

Dysarthric speech from TORGO was measured too. Its licence allows academic use only, so the result is kept apart, with the others of that kind.

### C and D. Voices changed by computer, and a real second voice

This part was started twice. The first time it stopped with an error in the lines that sum up, after everything had been measured and before a number had been
printed or saved (a loudness that nobody can know was divided by nothing). That line was corrected, nothing else, and the part was run again.

120 volunteers, in percent of the recordings for which the true value is known:

| | v0.3 | Rebuilt |
|---|---|---|
| One person, strength changed by computer (600): a number lost to the question whose voice it was | 16.8 | **1.3** |
| Another voice claimed, the worst of the five kinds of change | 29.2 | **0.8** |
| Pauses wrong without a warning (refused) | 40.6 (22.2) | 27.2 (2.9) |
| Melody wrong without a warning (refused) | 6.3 (13.0) | **7.6** (0.2) |
| **A second voice is there** (960): pauses wrong without a warning (refused) | 30.9 (34.4) | **19.5** (51.6) |
| the same: melody | 11.8 (28.5) | **7.0** (22.9) |
| the same: loudness | 0.2 (12.6) | **0.1** (19.3) |
| The app's own voice still dying away (240): pauses wrong without a warning (refused) | 24.6 (3.1) | **0** (0.9) |

**Goal C is met** (another voice claimed in at most 0.8% for each kind of change, 2% were allowed; numbers lost in 1.3%, 8.4% were allowed). **Goal D, the
safeguard, is met**: with a second voice all three numbers are wrong without a warning less often than with v0.3.

Where a second voice still does harm, pauses wrong without a warning: a remark in a pause, 12 dB below the person, 39% (v0.3: 65%), 20 dB below 33% (44%); a remark
after the end 30 and 24% (54 and 36%); a television 10 to 30 dB below 4 to 14% (7 to 25%).

### E. Noise

**Goal E is not met.** It asked for no more numbers wrong without a warning than in the published result of v0.3. That holds for pauses, and not for loudness and melody:

| 1,440 noisy recordings | Wrong without a warning, v0.3 | Rebuilt | Refused, v0.3 | Rebuilt |
|---|---|---|---|---|
| Loudness | 1.7% (25) | **1.9% (27)** | 38.2% | 33.3% |
| Pauses | 9.4% (136) | 8.9% (128) | 46.5% | 47.6% |
| Melody | 5.6% (80) | **6.0% (86)** | 25.7% | 11.0% |

What v0.3 withheld because it took noise for another voice is measured now, and a few of those numbers are wrong. Of the numbers that are shown, 2.8%
are wrong for loudness, as before, and 6.7% instead of 7.5% for melody. The goal was about all recordings, so it stays missed.

### F. The conversation

The partner would ask to hear something again in 10 of 142 turns of the 18 people whose voices were never used for a choice, with v0.3 in 76. (The first version stood at 5 against 74, with
the quiet moment that was cut wrongly.) The goal, at most half as often, is met.

### What follows

B and D are met, so by the rule set beforehand the rebuilt check goes into Kuhu. E is missed by 2 and 6 recordings of 1,440 and is reported as missed. No rule and no
limit was adjusted after it.

### Afterwards: the same sums in less time

The rebuilt check listens to every recording a second time, and that had made the measuring two to three and a half times slower than in v0.3. Part of it was
only slow code. The way through the pitch candidates now does the same sums without making copies, and the Fourier transforms of a whole recording use a length that is
quick to work out. 9,354 measurements were then made with both versions: the 1,920 with a voice changed or a second one added, 6,579 of recordings as they are, 588 turns of a
conversation and the 267 of the comparison with other tools (some recordings belong to more than one of these). Not one number, warning or reason differed. Measuring now takes about twice as long as in v0.3.
