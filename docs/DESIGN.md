# How Kuhu looks, and why

**A garden in the morning mist.** The ivory page is the mist. Photographs melt into it instead of sitting in boxes, and nearly everywhere there is a koel. It
listens during the daily measure, sits in the grove, over the pond and among the leaves, flies over the valley and waits while you rest. In a
conversation you talk with its spotted mate.

The people who use this are mostly older. Many have hands that shake and eyes that tire. So the page is calm, the words are large, there is one thing to do
at a time, and nothing hurries or congratulates. The only countdown is a rest.

## What moves, and what it means

Movement answers to the voice only where that is true and helps. Everything that moves while a person speaks comes from the phone's quick estimate and is
never shown as a number. Numbers come after the recording, from the server.

| Practice | What you see | What drives it | What it never says |
|---|---|---|---|
| Daily measure | The koel turns its head from time to time | Only that a voice is there | How strong it was. A target would change the very voice that is being measured |
| Strong voice | Morning mist opens over the grove; above the ceiling a haze comes back | Loudness against the person's own usual | "Louder is better": too strong gives a worse view, not a better one |
| Strong voice, judged by ear first | The mist stays closed until the person has judged | Nothing until the answer | The answer, before the question |
| Lively voice | The koel flies up and down and leaves a fine line | Pitch, with gaps where the voice paused | Which melody is right |
| Clear sounds | Each new sound makes a ring on the pond | That a sound began | That the sound was right |
| Pacing | Every phrase has a line of its own with a leaf at its end. The leaf turns green and a breeze moves the garden when the pause is heard | That there was a pause | That the pause was long enough |
| Conversation | The partner is lit while she speaks | Whose turn it is | Anything about how the person speaks |

When a measurement cannot be trusted there is no number and no picture of one. The mist settles half-way, or the line in the sky fades: neither good nor bad.
The try still counts as practice, and one calm line gives the reason.

**Less movement** in the settings, or the same wish in the phone's own settings, stops all of it: the photographs stand still and change by crossing over.
Phones without WebGL get the same still version, and so does a phone that cannot draw eight pictures a second: buttons must never answer late for the
sake of a view.

## The parts

| | |
|---|---|
| **Colour** | Ivory `#f7f2e7`, charcoal `#22241f`, leaf green `#2c4632`, amber `#85500f`. Crimson `#9c2430` means that the microphone is on, or a warning, and nothing else. The pages stay light in browsers that darken every site: the live voice could not be seen there |
| **Letters** | Words to read or speak: Literata, Tiro Devanagari, Tiro Telugu. Controls: Atkinson Hyperlegible Next, made for low vision, and Anek. All are in the app; nothing is loaded from elsewhere |
| **Size** | Text is 20 px, or 25 px with "Larger letters". The smallest words are 17.6 px, and 15.6 px under the three icons in Telugu on a phone 320 px wide |
| **Touch** | The main button is about 100 px high and always in the same place. Everything else in the practice is at least 64 px, and nothing anywhere is under 48 |
| **Icons** | Phosphor, always with a word beside them |
| **Charts** | One colour for one thing on every page: green is Kuhu, amber a simple app or the t-test, plum the older version, blue the fourth. A sentence says the result first, and the numbers can be opened as a table |

**The phone's own "Back"** goes one screen back, where it used to lead out of Kuhu: a trembling hand swipes from the edge without meaning to. A visit left that
way turns the microphone off and waits on the first page to be continued. The key that is shown only once stays where it is.

**On a bad line** a control that was touched turns light green after half a second and breathes until the answer is here, so that nobody has to wonder whether
the tap was heard. When the connection drops, the page says so, keeps what was answered and tries again with one button.

**On paper**, a therapist's record takes three or four pages and a memory card one. What can only be touched is left out, what was opened stays, and nothing is
told by a colour that printers drop.

Contrast on the page: words 14 to 1, quieter words 7.2 to 1, borders of controls 3.7 to 1. "Stronger contrast" goes further. With the
contrast themes of Windows, words and controls take the person's own colours. Photographs stay as they are, and charts keep their colours on a light ground.

## The photographs

Real birds and real places, taken by naturalists and given to iNaturalist under CC BY 4.0 or CC0. Most koels here were photographed in Kerala and
Hyderabad, one pair in Thailand. They were graded towards one morning light, a few were extended or cut out, and `/credits/` says so for each. None is generated.

The mist, the water and the breeze need to know what is near and what is far. A depth model estimated that once, on a workstation. The pictures ending in `-far`
hold its answer, and no model runs in the app.

The first page loads about 0.8 MB on a phone with a sharp screen, and every other page less. The words never wait for a picture. With a line of 1.6 Mbit/s,
imitated by Chrome on a computer, they stand after two seconds and the koel follows half a second later. A picture that has just been fetched comes out of
the mist, and one that was here before is there at once. The scenes of a visit are fetched while the first questions are answered.

To add one: take only CC BY 4.0 or CC0, keep it under 260 kB as WebP at 1300 px (and 820 px for phones), and add it to `/credits/`. `tests/test_pages.py`
fails if a photograph is not credited, is too heavy, or is loaded from another site.

## Before you add a screen

1. One question, or one thing to do. The main button is in the dock at the bottom.
2. A photograph that melts into the page, not a card, a badge or a coloured box.
3. If something moves, say in one sentence what it means. If you cannot, leave it out.
4. Words in all three languages, in `app/content`. Look at Telugu on a phone 320 px wide: it is the longest. Look at 390 × 664 too, which is
   what an iPhone shows between the browser's bars: nothing may lie over the koel's head, and all answers to a question are in view at once.
   And look at 275 px, a common phone on which somebody has enlarged all pages by half: nothing may run out of the screen.
5. Say in `js/way.js`'s words where the phone's own "Back" leads from it: `step(1, home)`.
6. If it cannot go on without the server, ask through `reach()` in `js/message.js`. When the connection drops at that moment, a page says so
   and its button tries the same again. No screen may be left on which nothing works any more.
7. Try it with a keyboard, with "Larger letters" and with "Less movement".

## What has been checked, and what has not

`tests/browser` drives a real Chrome: axe-core finds no known faults on the main screens in the three languages, nothing is cut off from 320 px up and with
large letters, the words to say stay in view while the person speaks (also on a phone on its side and at 400% zoom), everything can be done from a keyboard,
targets are large, contrast themes (as Chrome imitates them) still show what is chosen and when the microphone is on, and movement stops when asked. Every page has also been looked at in the engines of Firefox and Safari,
on a computer, and read in the order a screen reader takes. With a processor slowed six times, imitated by Chrome, each touch
from "Start" to the first result was answered within 0.1 s. Touches that scatter by 2.5 mm, which would explain how often people with Parkinson's hit
targets of 7 and 14 mm in a published test, were imitated on a phone 360 px wide: at least 93 in 100 land on the control they aim at, at most 2 on another.

**Nobody with Parkinson's or dysarthria has used this design yet.** Automatic checks find only some of what gets in a person's
way. The Hindi and Telugu wording has not been read by a native-speaking editor, and no real phone has been tried. The next step is to watch five people
use it.
