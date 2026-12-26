# Recordings: licences, and what is missing for India

Checked on 25 and 26 December 2026 at each publisher's own page. This is an engineer's reading of the licences, not legal advice.

## What Kuhu was tested on

| Set | Licence, as published | Commercial use | How Kuhu treats it |
|---|---|---|---|
| [FLEURS](https://huggingface.co/datasets/google/fleurs) (Hindi, Telugu, English volunteers) | CC BY 4.0 | Yes, with credit | Open: results are published |
| [MDVR-KCL](https://zenodo.org/records/2867216) (Parkinson's, phone, English) | CC BY 4.0 | Yes, with credit | Open |
| [AVID](https://zenodo.org/records/10524873) (volunteers at four strengths, true levels, English) | CC BY 4.0 | Yes, with credit | Open |
| [UCLA measurements](https://zenodo.org/records/3308312) (100 volunteers, three days, no sound) | CC BY 4.0 | Yes, with credit | Open |
| [AphasiaBD](https://zenodo.org/records/21863777) (after a stroke, Bengali, phones) | CC BY 4.0 | Yes, with credit | Open |
| [Saarbruecken Voice Database](https://zenodo.org/records/16874898) (dysarthria and other disorders of the voice, healthy speakers, German; only a part is used) | CC BY 4.0 | Yes, with credit | Open |
| [Emozionalmente](https://zenodo.org/records/12616095) (157 of its amateur actors, seven moods, at home, Italian) | CC BY 4.0 | Yes, with credit | Open |
| [SUBESCO](https://zenodo.org/records/4526477) (20 actors, seven moods, Bengali) | CC BY 4.0 | Yes, with credit | Open |
| [HESD](https://zenodo.org/records/22674064) (eight older speakers, Central Henan Mandarin) | CC BY 4.0 | Yes, with credit | Open |
| [MS-SNSD noises](https://github.com/microsoft/MS-SNSD) | Code MIT. The noises come from Freesound (CC0) and DEMAND (CC BY-SA 3.0), says its README | Yes; a mix that is passed on must keep CC BY-SA | Used to test, never passed on |
| [TORGO](https://www.cs.toronto.edu/~complingweb/data/TORGO/torgo.html) (dysarthria, English) | "Free for academic (non-profit) purposes" | **No** | **Restricted**, see below |
| DisVoice sample files | The toolkit is MIT, but the file names show that the sound comes from PC-GITA, which needs a signed agreement | Unclear | **Removed in v0.3** |

**No recording is part of Kuhu.** `python -m bench.fetch` downloads each set from its publisher.

### How restricted sets are kept out

- They are only downloaded or used when `--academic` is typed.
- Nothing in `app/` may be chosen with them. The one limit that had been checked on TORGO as well (overloaded sound, v0.3) was
  worked out again without it: `bench/overload.py`.
- Their results go to `bench/restricted/`, which git ignores and `scripts/release.py` refuses to pack.
- `tests/test_bench.py` fails if a published result rests on a restricted set, or if sound files are in the repository.

A company that wants to use TORGO has to ask the University of Toronto first.

### Programs

At run time Kuhu needs FastAPI (MIT), uvicorn and numpy (BSD) and Sarvam's SDK. **The SDK (0.1.52) states no licence on PyPI or in its
package**: ask Sarvam before selling anything that contains it. Praat-parselmouth is GPL 3: it is only used by the benchmarks, is
not needed to run Kuhu, and must stay out of the product. Silero VAD (MIT), librosa (ISC) and pyroomacoustics (MIT) are also only for the
benchmarks. The photographs in the interface come from iNaturalist's open data and are under CC BY 4.0 or CC0; `/credits/` names the photographer, the
licence, the original and the changes for each, and a test fails if one is missing there. Two programs prepared them and are not part of Kuhu: Depth
Anything V2 small (Apache 2.0) for what is near and what is far, and BiRefNet (MIT) for cutting out the bird. Icons are Phosphor (MIT). Fonts are under
the SIL Open Font License, with their licences beside them. **Kuhu has no licence of its own yet**: until its owner
adds one, nobody else may reuse it.

## The gap: dysarthric speech in Indian languages

Searched on 25 December 2026: Zenodo, Hugging Face, PubMed, LDC, Indian institutes' pages and papers on arXiv and at Interspeech and APSIPA.

**No openly licensed recordings of Hindi or Telugu speakers with dysarthria or Parkinson's were found.** What there is:

| Language | What | Who | How to get it |
|---|---|---|---|
| Bengali | [AphasiaBD](https://zenodo.org/records/21863777), 335 phone clips | 38 people after a stroke by its description, 40 different patient numbers in its files. Broca's or global **aphasia**, which is a language disorder and not dysarthria | Open, CC BY 4.0. Used here |
| Hindi | [Hindi Dysarthric Speech Database](https://www.iitr.ac.in/manojtripathy/Advertisement/database_info-MT.pdf), IIT Roorkee and AIIMS Rishikesh | 60 speakers with Parkinson's, PSP or MSA: held "a" and 30 sentences | Request signed by the head of a department. Academic research only, no passing on |
| Tamil | [SSNCE Tamil Dysarthric Speech](https://catalog.ldc.upenn.edu/LDC2021S04) | 20 speakers with cerebral palsy, and controls | From LDC, under its agreement. Terms not confirmed: the catalogue was down |
| Hindi, Marathi, Gujarati, Indian English | DAU-KDAH (APSIPA 2025) | 25 speakers with dysarthria, 129 controls | Neither availability nor licence is stated in the paper |
| Telugu | A 2026 study, [doi 10.1109/EMBC60369.2026.11837391](https://doi.org/10.1109/EMBC60369.2026.11837391) | Ten people after a stroke, 38 words | No download found |

Hospitals in Kerala ([doi](https://doi.org/10.4103/aian.AIAN_130_17)), Delhi ([doi](https://doi.org/10.1016/j.parkreldis.2014.04.024)) and Kolkata
([doi](https://doi.org/10.4103/0022-3859.43510)) have recorded and measured such speech, but published numbers, not sound. A
[review of 2026](https://arxiv.org/abs/2611.28930) found 31 collections of dysarthric speech; 9 are openly licensed, and Tamil is the only
Indian language among them.

**What this means for Kuhu.** That it measures Hindi and Telugu speakers with dysarthria correctly is not shown. Loudness, pitch and pauses do
not depend on words, and healthy Hindi and Telugu speakers were measured well, so there is reason to expect it. That is a reason, not a result.

**What would close the gap.** Request the Hindi set (a student needs their department's signature). Or record: the smallest useful set would
be the same 15 to 20 people with Parkinson's, each on ten or more days with the same text on the same phone, with consent for open
release. No set in any language that was found has repeated days, and the change rule needs exactly that.
