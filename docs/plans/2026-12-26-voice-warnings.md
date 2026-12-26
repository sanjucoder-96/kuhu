# Plan written before the test of the new "another voice" check

Committed before Kuhu opened any of the held-out sound below with the new rule. The commit date is the proof. Nothing in `app/` may
change because of what these tests show; if something must change, the result here stays in the report and a new test needs new voices.

## Why the check is being changed

Up to v0.3 every quiet sound with a moving pitch counted as somebody else's voice. A weak syllable, a vowel that dies away and a hesitant
"mm" are exactly that. So a person whose strength comes and goes was told that another voice had been heard, and lost numbers for it.

The new check (`app/voices.py`) compares every quiet stretch with the strong speech of the same recording: does it run on from it, does it have
the person's pitch, or the lower pitch that goes with a softer voice, and the same colour of voice? Only another pitch or another colour that is
kept up counts as somebody else. In between it says "unclear", and then every number is worked out for both stories and withheld only
if they differ.

## What the rule was made on

Only the first half of FLEURS, the speakers with odd numbers in MDVR-KCL, the noises of MS-SNSD, and voices made by computer. On those
(180 volunteers, another voice claimed although there is none, v0.3 and now): strength as recorded 0 and 0%; weak syllables 19 and
1%; some phrases softer 34 and 1%; softer and lower 39 and 6%. With a real second voice added, pauses that were wrong without a warning
became fewer in every one of the eight cases. Two other ways of comparing the colour of two voices were tried and were no better.

## Voices

| Set | Has anything in Kuhu met it before? | Role |
|---|---|---|
| **Saarbruecken Voice Database**: 21 people with dysarthria, 1 with Parkinson's, 59 with another disorder of the voice, 80 healthy; one sentence and a row of vowels each | no | held-out, one person alone |
| **Emozionalmente**: 88 amateur actors, seven moods, recorded at home | no | held-out, one person alone, naturally changing strength |
| **AVID**: 50 volunteers reading softly, normally, loudly and very loudly | for loudness in v0.3, never for this check | held-out, one person alone, strength changed on purpose |
| **FLEURS, second half**, without the first 20 of each language | some were in the noise benchmark of v0.3; the first 20 served as a television when limits were chosen, so they are left out | held-out, strength changed and second voices added by computer |
| **MDVR-KCL, speakers with even numbers** | measured in v0.3, never used for a choice | held-out for the conversation; described here, because the examiner can be heard at times |
| AphasiaBD, Bengali | measured in v0.3 | description only: a relative or the examiner speaks in many of them |
| TORGO, dysarthria | measured in v0.3, never for this check | held-out, one person alone; academic use only, so its result is kept out of everything published |

## Questions and goals, decided now

**A. One person alone, exactly as recorded** (`bench/alone.py`: Saarbruecken, Emozionalmente, AVID; TORGO apart). Every claim is false. People
are counted, not recordings, because recordings of one person resemble each other. Goal: in each set the upper end of the 95% interval for people who
are ever told of another voice is under 15%, and there are not more of them than with v0.3.

**B. False rejections in the same recordings.** People who lose at least one number because of the question whose voice it was, claimed or
unclear, before and after. Goal: at most half as many as with v0.3 in the AVID rows, where the strength really changes. The Saarbruecken groups are
reported one by one. With 21 people the interval for dysarthria will be wide: no claim about a rate below 16% is possible.

**C. Strength changed by computer** (`bench/voices.py`, 120 voices). Goal: another voice is claimed in at most 5% for each kind of
change, and pauses are wrong without a warning at most half as often as with v0.3 where syllables are weak.

**D. Somebody else is really there** (the same benchmark: television, remarks, and the app's own voice). This is the safeguard. Goal: over all
cases with a second voice together, no number (loudness, pauses, melody) is wrong without a warning more often than with v0.3.

**E. Noise** (`bench/noise.py`, the voices of the published result). Goal: not more often wrong without a warning than in the published
result of v0.3: loudness 1.7%, pauses 9.5%, melody 5.6%.

**F. The conversation** (`bench/talk.py`, even numbers). How often would the partner say "Sorry, I couldn't hear you" to somebody who could be heard?
Goal: at most half as often as with v0.3.

Also reported, without a goal: the numbers that moved between the two versions for one and the same recording, MDVR-KCL and AphasiaBD in
`bench/alone.py`, and all older benchmarks, which are run again with the final code.

Every number is reported, whatever it is.

## What came out: the first version failed

Run once on 26 December 2026, 14:42 to 14:47 UTC, with the rule of the commit that holds this plan. **Goals A and B were not met.** The new check
was worse than the one it was to replace wherever one person really changed strength:

| One person alone | People | Told of another voice, v0.3 and first version | Lost a number to that question |
|---|---|---|---|
| Saarbruecken, one sentence, all groups | 161 | 0 and 0 | 0 and 0 |
| Saarbruecken, a row of vowels at several pitches: healthy | 80 | 8 and **20** | 8 and **38** |
| the same: dysarthria | 21 | 1 and **4** | 1 and **5** |
| the same: other disorders of the voice | 59 | 9 and **12** | 9 and **27** |
| Emozionalmente, one sentence | 88 | 3 and **14** | 3 and **26** |
| Emozionalmente, five moods in a row | 47 | 1 and 0 | 1 and **17** |
| AVID, one soft sentence among normal ones | 50 | 4 and 3 | 4 and **9** |
| AVID, soft, normal, loud and very loud in a row | 50 | 25 and **28** | 25 and **44** |

Why it was not seen before: the tuning voices had been made softer by computer. That keeps the pitch and the colour of a voice. Real people who
change their strength change both, by far more than the rule allowed for, and the check asked about many quiet stretches that v0.3 had simply counted
as the person's own.

**Goal F was met.** On 18 people whose voices were never used for a choice, the partner would ask to hear something again in 5 of 142 turns instead of 74.

C, D, E and TORGO were not opened with this version. It was clear that it had to change, and voices can be new only once. What follows is in
[the second plan](2026-12-26-voice-warnings-second.md).

**A mistake in the test, found afterwards.** Every row begins with a "quiet moment" that the script cuts from the recording itself. It took any half
second that was 20 dB below the voice, and in a row with a soft and a very loud sentence that can be the soft sentence. So the quiet moment
held the person's own voice in 72% of the AVID rows with four strengths and in 80 to 90% of the Saarbruecken vowel rows. The older benchmarks of v0.3 had
the same mistake. It is corrected in `bench/recordings.py` (now 0%, and 7 to 19%). With the corrected script the first version still fails, by less:

| People who lost a number, corrected test | People | v0.3 | First version |
|---|---|---|---|
| Saarbruecken, vowels: healthy, dysarthria, other disorders | 80, 21, 59 | 9, 1, 9 | **41, 5, 23** |
| Emozionalmente, one sentence; five moods in a row | 88; 47 | 1; 1 | **19; 13** |
| AVID, one soft sentence; four strengths in a row | 50; 50 | 3; 24 | **6; 35** |
