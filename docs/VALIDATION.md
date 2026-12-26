# What was validated, and what was not

**Engineering validation** asks: is the number right, and does the app say so when it is not? That is what `bench/` does.
**Clinical validation** asks: does the number mean something for this person's life, and does practising help? Nothing here
answers that. It needs patients, speech therapists, ethics approval and time.

| Kind | What it can show | State |
|---|---|---|
| Simulated people | How often the change rule and turn-taking go wrong, if people behave as assumed | Done |
| Made-up sounds | Exact errors against a known truth | Done |
| Healthy volunteers' recordings | Survival in noise, distance and browsers; agreement with Praat, pYIN and Silero; a held-out test on 50 speakers; whether a second voice is told from the person's own | Done |
| Recordings of patients | Whether measuring still works on the voices it is meant for | Done for 37 people (MDVR-KCL: 16 with Parkinson's, 21 without, English) and 40 speakers with aphasia (AphasiaBD, Bengali). The check for other voices also on 172 people with dysarthria or a disorder of the voice (Saarbruecken, German) |
| Dysarthric speech in Hindi or Telugu | The same, for the people Kuhu is written for | **No open recordings exist**, see [DATA.md](DATA.md) |
| Real phones | `/check/` on each phone | Not yet |
| Live Sarvam | `scripts/check_sarvam.py` | Not yet |
| Wording by native speakers, exercises by a speech therapist | [review sheets](review/) | Not yet |
| Repeat recordings of the same patients | How much a person varies from day to day. **The change rule needs this most** | Not yet |
| A clinical study | Whether practice with Kuhu helps | Not yet |

What only people can do is listed in [BLOCKERS.md](BLOCKERS.md).

## Rules the benchmarks follow

- Limits were tuned on one half of the recordings and reported on the other half (`volunteers("tune")` and `volunteers("test")`, and
  odd and even speaker numbers in MDVR-KCL).
- The held-out test of the change rule has a [plan](plans/2026-12-25-v0.3-held-out.md) that was committed before the sound was opened. Nothing in
  the rule was changed after its result. The check for other voices has [two](plans/2026-12-26-voice-warnings.md)
  [plans](plans/2026-12-26-voice-warnings-second.md), because its first version failed.
- The main figure is **wrong without a warning**, not average error: an average hides the cases that mislead someone.
- Refusals are always reported next to it, because refusing everything would give a perfect score.
- Reference tools are compared with each other too. Their gap is the best agreement anyone could reach.
- Two versions are compared on the same recordings, never by their published files. In v0.3 the quiet moment that a benchmark puts before each voice was
  often cut from the person's own soft speech. That was corrected, so where v0.3 stands beside this version here, it was measured again.
- Every result file says how it was made: command, date, versions, sets, licences, limits. `/evidence/` shows files, not typed numbers.
- Recordings whose licence allows academic use only are left out of everything published here ([DATA.md](DATA.md)).

## The three false changes of v0.2

v0.2 called a change of loudness in 3 of 26 recordings of Parkinson's speakers and controls in which nothing had been changed.
Each was traced.

| Recording | What had happened | Cause in the method |
|---|---|---|
| ID11, ID36 | The speaker went on to another text and became truly louder | Two texts were treated as one series. Kuhu had this flaw itself: changing the language changes the reading |
| ID22 | A jump of level and of tone inside one text, which fits a phone that was moved | Any lasting shift counted, after only three later values |
| All three | Neighbouring values resembled each other | The rule assumed that days have nothing to do with each other |

So the measuring was right each time and the conclusion was wrong. v0.3 keeps one series per device and text, learns the usual over
seven check-ins instead of five, and compares "changed" with the best "unchanged" story in which neighbouring days may resemble each
other. The new threshold was chosen on simulated people only.

## The held-out test: 50 speakers nobody had looked at

AVID, healthy volunteers who read softly, normally and loudly in two sessions, with true sound levels. Intervals are 95%
(Clopper-Pearson).

| Question | Kuhu v0.3 | Kuhu v0.2 | t-test at every visit | 3 SD off the usual | 2 dB off the usual |
|---|---|---|---|---|---|
| Nothing changed, but a change was called | **2 of 50, 4%** (0.5 to 13.7) | 20% | 36% | 30% | 84% |
| Normal to loud, found | **47 of 50, 94%** (83 to 99) | 100% | 100% | 100% | 100% |
| Soft to normal, found | **39 of 49, 80%** (66 to 90) | 96% | 98% | 94% | 100% |
| 5 dB added by computer, found | **30 of 50, 60%** (45 to 74) | 92% | 100% | 96% | 100% |
| 3 dB added by computer, found | **13 of 50, 26%** (15 to 40) | 74% | 92% | 78% | 100% |

Both goals set beforehand were met: the upper end of false changes is under 15%, and loud speech is found in at least 80%. **The price
is in the last lines.** The older rule and the common ones find small changes far more often, and call far more changes that are not
there. Mann-Whitney (30%), a trend line (46%), CUSUM (36%), the reliable change index (38%) and two standard deviations (68%) also had
more false changes than Kuhu.

The two false calls were people whose level had truly moved by 2.4 and 2.6 dB between the sessions. Nobody asked them to change; Kuhu
cannot know that. This is a test on healthy people within one or two sessions, in English. It says nothing about recovery.

**No longer a first look.** The change rule has not been touched since. But the check for other voices was rebuilt on 26 December, and the soft and
loud speech of these 50 people was among the recordings it was rebuilt on. The figures above come from the measuring as it is now. So they show that nothing
broke, and the proof on unseen voices is the first run, with v0.3.

**One correction after the first run.** Kuhu first refused 33% of the clean paragraphs of this set, because the files start without
the quiet moment that Kuhu's own recorder always leaves. The benchmark was corrected (each recording's own room sound is put in front,
for every tool alike) and run again. The app was not touched.

### Is the loudness itself right?

Change of loudness between a person's paragraphs, against the calibrated level that comes with the set:

| | Kuhu | Plain RMS | Praat, mean intensity |
|---|---|---|---|
| Clean: middle error, and 95% of errors below | 0.28 and 1.02 dB | **0.02 and 0.07 dB** | **0.02 and 0.07 dB** |
| In added noise: wrong by more than 2 dB | **0.3%**, but 24.1% refused | 3.3% | 3.2% |
| In added noise, only where Kuhu answers: middle error | 0.29 dB | **0.12 dB** | **0.12 dB** |

In a quiet studio plain RMS is the better measure, and where Kuhu does answer it still is. What Kuhu adds is knowing when not to answer,
and not being moved by pauses. Against the A-weighted level all three are about 1.8 dB off, because A-weighting rewards a brighter voice.

## Whose voice was it?

A second voice in a recording can make pauses, melody and loudness wrong, so Kuhu looks for one. Up to v0.3 it took every quiet sound with
a moving pitch for somebody else. A weak syllable, a vowel that dies away and a hesitant "mm" are exactly that. One simulated speaker with
some syllables 20 dB weaker, about 50 dB above the noise of the room, was told that another voice had been heard. In a conversation something else came on top: the
partner said "Sorry, I couldn't hear you" whenever a turn was less than 1 dB above the person's usual strength.

**The first replacement failed its test.** It compared the pitch and the colour of the quiet voice with those of the strong one. It had been made on voices that
a computer had made softer, and those keep their pitch and colour. People who really change their strength change both. Of 50 people reading softly, normally, loudly
and very loudly in a row 35 lost a number, against 24 with v0.3. The [first plan](plans/2026-12-26-voice-warnings.md) holds the whole result, and a
mistake in the test that came to light with it.

**The second** asks only two things: is the quiet voice higher than the strong one, and was it there before the person was asked to speak? Its
[plan](plans/2026-12-26-voice-warnings-second.md), with the goals and the rule that decided whether it goes into Kuhu, was committed before any of the voices below was opened.
After the result only the speed of `app/` was changed: 9,354 measurements were repeated with the quicker code, and not one number, warning or reason differed.

One person speaks alone, exactly as recorded, so every warning about another voice is false. How many lost a number to it?

| New voices | Recordings, people | v0.3 | Now |
|---|---|---|---|
| Weak voice (a paralysed vocal fold, too little tension), a row of vowels | 91, 91 | **17 people** | **1 person** |
| Healthy, the same row of vowels | 80, 80 | 7 people | 2 people |
| Actors and older speakers, five moods in a row, in Italian, Bengali and Mandarin | 306, 69 | 4 recordings, 3 people | 3 recordings, 2 people |
| **Together, the voice changes on the way** | 477, 240 | **5.9%** of recordings, 27 people (7.6 to 15.9%) | **1.3%**, 5 people (0.7 to 4.8%) |
| **Single sentences** of the same 268 people | 3,733, 268 | 0.03%, 1 person | 0, no one (0 to 1.4%) |

The voices that the rule was made on, no test: people with dysarthria, a row of vowels, 1 of 21 people with v0.3 and 0 now; with another disorder of the voice 9 and
0 of 59; softly to very loudly in a row 24 and 0 of 50; but in single sentences of 88 actors 1 and **5**.

What happens when somebody else really is there, or the app's own voice still is? 120 new volunteers, percent of recordings, changed and mixed by computer:

| | Wrong without a warning: v0.3 | Now | Refused: v0.3 | Now |
|---|---|---|---|---|
| A second voice, 960 recordings: pauses | 30.9 | **19.5** | 34.4 | 51.6 |
| the same: melody | 11.8 | **7.0** | 28.5 | 22.9 |
| the same: loudness | 0.2 | **0.1** | 12.6 | 19.3 |
| The app's own voice dying away, 240 recordings: pauses | 24.6 | **0** | 3.1 | 0.9 |
| One person with changing strength, 342 recordings: pauses | 40.6 | 27.2 | 22.2 | 2.9 |
| the same, 476 recordings: melody | 6.3 | **7.6** | 13.0 | 0.2 |

| Goal set beforehand | Result | Met |
|---|---|---|
| One person alone is told of another voice in at most 1% of recordings, and less often than before | 0.6% (v0.3: 5.9%); single sentences 0 | Yes |
| At most half as many lose a number; single sentences at most 1% | 6 recordings against 28; 0 | Yes |
| Strength changed by computer: another voice claimed in at most 2%, half as many numbers lost | at most 0.8%; 1.3% against 16.8% | Yes |
| **Safeguard:** with a second voice no number is wrong without a warning more often than before | all three less often | Yes |
| In noise no number is wrong without a warning more often than before | pauses 8.9% (9.4%), but loudness **1.9%** (1.7%) and melody **6.0%** (5.6%) | **No** |
| The partner asks to hear something again at most half as often | 10 of 142 turns against 76 | Yes |

The missed goal is a matter of 2 and 6 recordings among 1,440. Kuhu now measures in noise what it used to refuse as another voice (loudness is refused in
33% instead of 38%, melody in 11% instead of 26%), and some of it is wrong.

**What it still gets wrong.** Kuhu knows nobody's voice. A second voice that is as low as the person's own or lower, and speaks only in their pauses, counts as
theirs: a short remark in a pause, 12 dB below the person, left the pauses wrong without a warning in 39% of recordings (v0.3: 65%). Syllables that are 12 to 30 dB weaker
are sometimes still counted as pauses. So the share of pauses is the least certain number that Kuhu gives, and practising in a quiet room helps it most.

## Kuhu against conventional measuring

Written after the held-out test, so it is a description and not a test. 171 recordings of volunteers and of the Parkinson's set; the
voice stays the same and something else changes. How far off is the loudness in 95% of the cases, in dB?

| What changes | Kuhu | Plain RMS | Praat, mean | Praat, 90th percentile |
|---|---|---|---|---|
| Pauses twice as long | **0.13** | 1.45 | 1.46 | 2.78 |
| Three more seconds of silence | **0.06** | 1.32 | 1.33 | 1.70 |
| A door in a pause | **0.09** (41% refused) | 1.28 | 1.21 | 1.64 |
| A fan, 20 dB below the voice | 0.44 | **0.17** | **0.17** | 0.18 |
| A fan, 12 dB below the voice | 1.04 (11% refused) | **0.96** | **0.96** | 1.15 |
| Neighbours, 20 dB below the voice | 0.47 (18% refused) | **0.16** | **0.16** | 0.22 |

Kuhu is better where the *pauses* change, which is what happens with Parkinson's. It is worse with a steady fan or with neighbours at a
distance, because it cuts speech from silence and the cut moves a little.

## The change rule on simulated people

6,000 people for each line, 31 days. Share of people for whom a change of loudness is called although nothing changed:

| Days | Kuhu v0.3 | Kuhu v0.2 | t-test at every visit |
|---|---|---|---|
| unrelated | 0.8% | 3.4% | 15.8% |
| resemble the day before (0.3) | 2.2% | 15.1% | 32.3% |
| resemble the day before (0.6) | 5.3% | 48.3% | 56.7% |
| resemble the day before (0.7, more than the rule was made for) | 7.7% | 63.0% | 65.3% |
| now and then very odd | 6.2% | 6.6% | 15.3% |

And what is found, when people vary by 2 dB from day to day:

| True change | Kuhu v0.3 after 10 and 21 check-ins | Kuhu v0.2 |
|---|---|---|
| 5 dB | 32% and 84% | 81% and 99% |
| 3 dB | 11% and 39% | 32% and 61% |

Any rule can be made safer by a stricter threshold, so the t-test was also given one that makes its worst case about as safe as Kuhu's. It then
misses 27% of the 5 dB changes after 21 check-ins, and Kuhu misses 14%.

**How much do people really vary?** In 100 healthy speakers on three days (UCLA) loudness moved by 2.1 dB (women) and 2.3 dB (men) from day
to day, so the assumed 2 dB is about right for healthy people. For patients nobody has published it.

## Refusals: necessary, or too careful?

Up to v0.2 Kuhu refused loudness as soon as 0.05% of the samples stood at full scale. On 104 voices not used to choose the limit, cut by
computer so that the truth is known:

- At the old limit 64.2% of 969 cut recordings were refused although their loudness was right to within 1 dB. At the new limit, 0.3%, it is 39.5%.
- The worst error among the recordings that are now kept is 0.57 dB. A limit of 0.5% would let one through at 1.12 dB, so it stays at 0.3%, and
  the remaining 39.5% are the price of never showing a number that is off by more than 1 dB.
- The balance of the voice keeps the old limit, because it is off by up to 1.25 dB between the two.
- **Not solved:** a microphone that rounds off its peaks instead of cutting them is never noticed. With 6 dB of that, loudness reads up to
  1.8 dB too low.

Refusals in noise (33% of all noisy recordings for loudness, 48% for pauses) are the price of being wrong without a warning in 1.9% instead
of 7.8%, and 8.9% instead of 32%.

## Other results in short

See `/evidence/` for all of them, with charts.

- **Browser.** Through real Chrome an 18 dB range arrives as 18.0 dB with Kuhu's settings and as 7.1 dB with a web page's usual ones.
- **Parkinson's voices on a phone** (10 people not used for any choice). Loudness was measured in all 109 pieces, melody in 95%, pauses in 94%.
  In added noise a known 6 dB change was wrong without a warning in 2.4% and refused in 56%, both as with v0.3 on the same recordings. Among people without a
  diagnosis it was wrong in 3.7% (v0.3: 3.4%) and refused in 51% (56%). Pitch was 0.2% from Praat in the middle case.
- **Bengali speakers with aphasia, on phones** (40 speakers, 202 pieces). Loudness was measured in 97%, melody in 98%, pauses in 67%. The
  same 6 dB change was wrong without a warning in 1.0% and refused in 49% (v0.3 on the same recordings: 0.8% and 58%). Aphasia is not dysarthria: this
  shows that Kuhu copes with an Indian language on ordinary phones, and no more.
- **Pauses.** Kuhu is closer to Praat and to Silero than those two are to each other. In single pieces the tools can disagree widely. In the phone
  recordings of people with Parkinson's Kuhu is 3.7 points from Praat in the middle case (v0.3 on the same recordings: 3.4) and 5.4 from Silero (5.3), and 95% of its
  differences from Silero are below 17 points (26).
- **Change rule on pieces of real recordings.** Only 7 recordings of the Parkinson's set stay long enough on one text to be judged by the new
  rule: no false change, 5 dB found in 6, 3 dB in 2. This set had been seen before, so it proves little.
- **Taking turns.** With pauses of 1.8 s, 7% of turns are cut off, against 65% with a fixed wait of 1.5 s (simulated).

## Where it is weak

- **Small changes take weeks, or are missed.** 3 dB is found in 39% of simulated people after three weeks. That was chosen: telling
  someone about progress that is not there was judged worse. A speech therapist should confirm or correct that choice.
- **A phone that is moved for good.** Going from 30 to 20 cm raises the level by about 3 dB in simulated rooms, and then the rule calls a change in 50% of simulated people. The balance check
  explains only part of them.
- **Medicine.** If the usual was learned without medicine and later check-ins are made with it, a change is called in 50%. Kuhu asks for the
  time of the medicine and says so beside the result.
- **Seven measures at once.** With no change at all 2.1% of people see at least one false change in a month across all measures, 6.7% if days
  resemble each other a little (0.3) and 17.9% if they do so strongly (0.6).
- **Neighbours and television.** Another voice close to the person's own is the hardest noise, and one that is as low as theirs and speaks only while they
  pause is often taken for them ([figures](#whose-voice-was-it)). Pauses suffer most.
- **Voices with little periodicity.** Very breathy or rough voices give fewer pitch and loudness numbers.
- **Hindi and Telugu speakers with dysarthria** have not been tested at all.

## Do it again

```bash
pip install -r requirements-bench.txt
python -m bench.fetch            # lists the sets, with licences and sizes
python -m bench.fetch fleurs noise mdvr avid ucla bengali svd svd2 emozionalmente emozionalmente2 subesco hesd
python -m bench.run_all          # about an hour on four cores, rewrites every result that /evidence/ shows
```

`--academic` adds the set that is free for academic, non-profit work only. Its results stay in `bench/restricted/`, outside git and outside every
release. The held-out test gave the same numbers when it was run again from scratch on 25 December 2026, and
the change rule gave the same answer to all five questions when the test was repeated with the measuring of v0.4 a day later.

## The recordings

Licences and sources are in [DATA.md](DATA.md). Papers to cite:

- MDVR-KCL: Jaeger, Trivedi and Stadtschnitzer 2019, [doi 10.5281/zenodo.2867216](https://doi.org/10.5281/zenodo.2867216)
- AVID, UCLA speaker variability and AphasiaBD: the Zenodo pages linked in [DATA.md](DATA.md)
- Saarbruecken Voice Database: Pützer and Barry, [doi 10.5281/zenodo.16874898](https://doi.org/10.5281/zenodo.16874898)
- Emozionalmente: Catania, Wilke and Garzotto 2025, [doi 10.1109/TASLPRO.2025.3540662](https://doi.org/10.1109/TASLPRO.2025.3540662)
- SUBESCO: Sultana and others 2021, [doi 10.1371/journal.pone.0250173](https://doi.org/10.1371/journal.pone.0250173)
- HESD: Wang, [doi 10.5281/zenodo.22674064](https://doi.org/10.5281/zenodo.22674064)
- FLEURS: Conneau and others 2022, [arXiv 2205.12446](https://arxiv.org/abs/2205.12446)

## Research behind the design

| Point | Source |
|---|---|
| Four weeks of intensive loudness therapy (LSVT LOUD) lowered the self-reported impact of voice problems against no therapy, and 93 adverse events, mostly vocal strain, were reported in that group: hence the ceiling, rests and comfort checks | PD COMM trial 2024, [doi 10.1136/bmj-2023-078341](https://doi.org/10.1136/bmj-2023-078341) |
| A stronger voice has a brighter balance: over about 28 dB of loudness, the balance above and below 1 kHz moved by 19.0 dB in women and 11.7 dB in men, so roughly 0.4 to 0.7 dB per dB | Sundberg and Nordenberg 2006, [doi 10.1121/1.2208451](https://doi.org/10.1121/1.2208451) |
| People who speak softly speak lower, not higher: hence a quiet voice that is *higher* than the person's strong one speaks for somebody else, and one that is lower does not | Gramming and others 1988, [doi 10.1016/s0892-1997(88)80067-5](https://doi.org/10.1016/s0892-1997(88)80067-5) |
| Common speech features repeat poorly within the same person (median ICC 0.02 to 0.55): hence own baselines, few measures and one value per day | Stegmann and others 2020, [doi 10.1159/000511671](https://doi.org/10.1159/000511671) |
| Evidence that stays valid when it is looked at again and again | Grünwald, de Heide and Koolen 2024, "Safe testing" |
| Targets of 14 mm are hit in 97.8% of taps by people with Parkinson's, 7 mm in 79.8%; avoid dragging and time limits | Nunes and others 2015, [doi 10.1007/s10209-015-0440-1](https://doi.org/10.1007/s10209-015-0440-1) |
| When people with Parkinson's judge how loud they are, they seem to rely less on hearing themselves: hence "how strong did that feel?" before the result is shown | Senthinathan and others 2025, [doi 10.3389/fnhum.2025.1521748](https://doi.org/10.3389/fnhum.2025.1521748) |

None of these studies tested Kuhu. The medical and voice studies were checked against their abstracts on PubMed on 25 December 2026.
