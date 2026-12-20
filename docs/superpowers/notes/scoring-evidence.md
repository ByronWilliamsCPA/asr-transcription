# Task 10 scoring evidence (2026-12-19)

Evidence behind the reviewer scores in `REPORT.md` (six of six contenders; the Gemini and ElevenLabs sections
were added on 2026-12-20, after those two ran). Quotes are short and
copied from each `results/full/<id>/normalized.json`. Times are hours:minutes:seconds from the start of the
recording; for gpt-transcribe, which has no timestamps, the time given is where the same words occur in
the other three transcripts. Nothing here was checked against the audio, and there is no reference
transcript. "Right" and "wrong" for names means matching or differing from `scoring/spot_terms.txt` (taken
from the published minutes and agenda) and `config/keyterms.txt`; for ordinary words it means agreeing or
differing from the other transcripts. Terms such as diarize, chunk, sound cue and G158 are defined in
`REPORT.md`.

Scores were re-read against the anchors in `scoring/rubric.md` after a review; see "Score changes after
review" at the end.

## Method

- Read aligned windows across the three timed contenders and located the same words in the gpt-transcribe
  blocks: opening (0 to 180 s), 00:06:20 to 00:06:40, 00:09:49 to 00:10:10 (part boundary), 00:19:58,
  00:23:20 to 00:23:35, 00:29:56 to 00:31:10 (part boundary), 00:40:00 to 00:42:00, 00:48:55 to 00:49:20,
  00:51:57 to 00:52:30, 01:16:00 to 01:16:30, 01:20:20 to 01:21:40 (part boundary), 01:32:10 to 01:34:00
  (start of the SAIF review), 01:37:54 to 01:38:30, 01:43:40 to 01:44:00, and the close (01:57:20 to end).
- Whole-text checks, by script over `normalized.json` (the scripts were throwaway and are not committed):
  repeated sentences of seven or more words; the longest gaps between timed segments; phrases typical of
  invented text over silence ("thank you for watching", "subscribe", "subtitles"); brackets or sound words
  (laughter, applause, gavel, inaudible, crosstalk, music); runs of 30 or more words with no punctuation;
  counts of name spellings; and a word-level alignment (Python `difflib`) of each transcript against
  Deepgram, and of Deepgram against gpt-4o-transcribe-diarize, listing stretches of 10 or more words (8 for
  the Deepgram check) present in one and absent from the other.
- Per-part word counts are within a few percent across all four for every one of the 12 parts, so no
  contender lost a whole part.

## Findings common to the first four

- Sound cues: none. No brackets, no "[inaudible]", and no words such as laughter, applause or gavel in any
  transcript. The meeting does have audible events: the chair announces a five-minute break (about 01:32:16) and
  a two-minute break (about 01:47:23), which are spoken and so appear as words, and says "you'll hear the
  alarm" (about 01:55:14), which implies an audible non-speech event inferred from speech. None of the four
  marked any sound cue, so probably all four fall short of the G158 "describe meaningful sounds" element
  equally; not confirmed against the audio.
- SAIF (State Accident Insurance Fund) is mostly written "SAFE": whisper-1 "safe" 12 and "SAFE" 12;
  gpt-transcribe "SAFE" 11 and "SAIF" 8; diarize "SAFE" 11, "safe" 9, "SAF" 1; Deepgram "SAFE" 20. These
  counts include the ordinary word "safe" ("promoting safe workplaces"), so a blind find-and-replace is unsafe.
- Olineck was not recognised by any contender; the minutes' spelling of Deierling ("Deerling" everywhere)
  and Wickizer (right only in diarize among the four; ElevenLabs also has it once) were also mostly missed.
- No invented closing lines: all four end with the chair's "that concludes our October 21st meeting" at
  about 02:00:14, and the last timed segment ends within about one second of the end of the audio (7,224 s).
- The longest gaps between timed segments are 8 s or less in all three timed transcripts and fall at
  natural pauses (for example 01:38:06, before Louise Howard begins), with no text over them.

## OpenAI whisper-1 (Completeness 3, Speakers 1, Names 2, Sound cues 1, Readability 3; total 10)

Completeness

- Loop: "The fund was formed under 656. It's operationally controlled by the safe corporation with
  additional oversight..." at 01:33:22, 01:33:38 and 01:33:48. The other five have it once, followed by
  "Additional governance and objectives... the Oregon Investment Council formulates policy... INB 1001...
  1002, the investment guidelines". whisper-1 has no "1001" anywhere: that passage (about 20 s) was dropped
  and the earlier sentence repeated in its place.
- Phrase at 00:48:58: "to make sure that we're not, you know, we're not, you know," present only in
  whisper-1 and absent from the other five (nothing was checked against the audio). The other five go
  straight from "So it's our job to" to "kind of figure out what the inefficiencies are".
- Dropped microphone check at 00:01:20: the others have "is mic on? Can you hear me okay?"; whisper-1 goes
  from "Good morning, Chair Akinfore and council members." to "For the record, Tim Cain".
- Dropped words at 00:40:55: "for instance, a lot of time right now" where the others have "for instance,
  that take up a lot of time right now".

Speakers

- No labels at all. Example: 00:41:05 "Thank you for the questions." (Tim Kane) then 00:41:10 "Tim, Scott,
  Ryan, thank you for the presentation" (a council member), with nothing to mark the change.

Names and jargon

- Wrong: "Team Cain" (00:01:05) and "Tim Cain" (00:01:20) for Kane; "Chair Akinfore" (00:01:14) and
  "Chair Aikentor" (01:57:49) for Akintore; "Allborn" (4) and "Al Born" (1) for Albourne; "Wickiser"
  (00:01:46); "Deerling" (2); "Raneen Jalajul" (00:52:14); "Diverse Bank Strategies" (00:06:32);
  "OPRF" 4 times beside "OPERF" 19.
- Ordinary words that change meaning: "capital marketing efficiencies" (00:02:39; others "capital market
  inefficiencies"); "CPI plus agreement" (01:20:26; others "CPI plus a premium"); "So safe is organs not
  for profit" (01:33:07; others "Oregon's"); "SCIU Local 503" (01:57:49; others "SEIU"); "back at 1040"
  (01:32:13).
- Right: Lobdell, Kennedy, Steiner, McCreary (01:32:35; the only one of the four earlier contenders with this
  spelling, and Gemini and ElevenLabs also have it), Patterson, Howard.

Readability

- Punctuated and smoothed (false starts removed), but segments break mid-sentence: 00:00:00 "did you all
  review" / 00:00:10 "the minutes from the last meeting?". 1,171 lines, median 16 words, no turn grouping.
  Six runs of 30 or more words without punctuation (for example 00:36:39).

## OpenAI gpt-transcribe (Completeness 5, Speakers 1, Names 3, Sound cues 1, Readability 3; total 13)

Completeness

- Word alignment against Deepgram: no stretch of 10 or more words missing or added. Keeps the microphone
  check ("is Mike on? Can you hear me?") and the SAIF governance passage ("INB 1001, the IPS, and 1002").
- Marks cut-off speech with a long dash, 28 times, for example "we are going to take a-- Five minute
  break" (about 01:32:13) and "can we go back to--" (about 01:20:20). (The dash is written "--" here.)
- Part joins split sentences: "And this helps to show that." / "The differentiated returns..." (00:30:24
  join); "You know, we talk a lot about how." / "How we deal with OPERF..." (01:40:28 join). Cosmetic.

Speakers

- None. Turns run on in one paragraph: about 00:41:05 "Thank you for the questions. Tim, Scott, Ryan,
  thank you for the presentation"; about 00:01:05 "Thanks, Rex. Okay. I'd like to invite Tim Kane".

Names and jargon

- Right: "Tim Kane" (both; Gemini and ElevenLabs also have it both times), "Ryan Lobdell, Investment Officer with
  Diversifying Strategies" (00:06:32; whisper-1, diarize and Deepgram wrote "Diverse Bank Strategies", Gemini has
  "Diversifying Strategies" and ElevenLabs "Diversified Strategies"), "Rini Jalajel, partner at Aon" (about 00:52:14), "Chair
  Akintore" (about 01:57:49), "Albourne consulting team" (about 00:02:02), "SAIF" 8 times, "ORS 656",
  "SEIU", "capital market inefficiencies", "OPERF" 32 times with no variants.
- Wrong or inconsistent: "Chair Akimpari" (about 00:01:17); "Allborn Partners" (about 00:23:29, 3 times);
  "SAFE" 11 times beside "SAIF" 8; "Scott Wickeiser"; "Justin Deerling"; "Jamie McCrary"; "Renine" (twice, in
  the part starting at 01:00:18) for the Aon partner's first name. Olineck is missing (as in all four).
- Why 3 and not 4: the rubric anchors are 3 "common terms right, names often wrong" and 5 "names and terms
  right". Of the 15 person and organisation terms in the spot-check table, this transcript gets 11 at least
  once and never gets 4 (Olineck, Wickizer, McCreary, Deierling); 3 of the 11 are inconsistent (Akintore
  once beside "Akimpari", Albourne 4 against "Allborn" 3, SAIF 8 against "SAFE" 11). That is "names often
  wrong", so 3. It is still the closest of the four earlier contenders to the minutes (17 of 21 spot terms appear, against
  14, 14 and 13; Gemini and ElevenLabs also have 17), which the 1 to 5 scale cannot show as a whole point.

Readability

- 12 paragraphs, one per 10-minute part, of 1,294 to 1,619 words (median about 1,450), each under a plain
  heading such as "Part starting at 01:30:28" and a single timestamp. Well punctuated and capitalised.
  The audit passes this page with Lighthouse 100 and no axe violations; it cannot judge paragraph length.
- Why 3 and not 2: the 3 anchor is "punctuated but poorly broken up", which describes this page (well
  punctuated, one 1,300 to 1,600 word paragraph per part). The 5 anchor asks for clean turns and timestamps,
  which this page lacks, so it is not a 4 or 5. The anchors give no reason for 2, and the missing speaker
  turns are already counted under Speakers (1). It was first scored 2 for having no turn or timestamp inside
  a part; that was a judgment beyond the anchors, so it was moved to 3. whisper-1 and diarize are also 3,
  with a timestamp every few seconds or on every turn, so the three are level on this criterion.

## OpenAI gpt-4o-transcribe-diarize (Completeness 5, Speakers 3, Names 2, Sound cues 1, Readability 3; total 14)

Completeness

- No missing or added stretch of 10 or more words against Deepgram. The repeated sentence "Hence that
  liquidity premium of 50 basis points" (01:16:05) is also repeated in Deepgram, so it is probably in the
  audio (not checked).
- Garbled phrases: "September 2nd. of being approved" (00:00:26; others "have been approved"); "is my
  account?" (00:01:22; others "is mic on?"); "The next topic for discussion is the OPRF. ESP annual review"
  (00:01:36); stray one-word turn "Speaker A: corporate" (01:43:44); "five-member board. Board of
  Directors." (01:33:07).
- Why 5 and not 4: the same alignment that gives gpt-transcribe 5 found no stretch of 10 or more words
  missing or added here, and no looped lines. The garbled phrases above are wrong words, not dropped or
  added passages, and the rubric has no criterion for ordinary-word errors (Names covers names and finance
  terms). Deepgram's slips ("Rex?", "More conservative. Is more conservative") are similar in size and it
  scores 5, so a one-point gap for diarize could not be justified from the anchors.

Speakers

- The 3 anchor is "labels exist but swap or restart", which is what happens here; the 1 anchor is "no
  labels" and the 5 anchor is "consistent labels, real names or roles where spoken". No anchor fits 2.
- Labels restart in each of the 12 parts (6 letters, A to F, reused). The chair is Speaker A (00:00:00),
  Speaker E (00:51:57), Speaker C (01:32:13 and 02:00:14).
- Mid-sentence change at part joins: Ryan Lobdell D to A at 00:09:59 ("...for the portfolio to match." /
  "New allocations were then made..."); Justin Deierling C to A at 00:30:24 ("this helps to show that" /
  "the differentiated returns").
- Swaps inside a part: Speaker D is Tim Kane (00:01:17) and Ryan Lobdell (00:06:30, "Ryan. Thanks, Tim.
  For the record, Brian Lobdell"); Speaker B is Tim Kane (00:40:05) and the council member who asks a
  question (00:41:10); Speaker B is the chair ("That's going to be a good one", 01:32:11) and Jamie McCreary
  ("good morning, council members", 01:32:33); Jamie is then Speaker D from 01:33:07.
- Does split short replies correctly at the start: "Speaker B: Yes." / "Second." / "Aye." (00:00:12 to
  00:00:23).

Names and jargon

- Wrong: "Chair Acklin-Ferry" (00:01:17); "Tim King" (00:01:27); "Brian Lobdell" (00:06:30); "Renee
  Gelagio, partner at Aon" (00:52:14) and "Renina" (00:52:05); "Thanks, Justin. Thanks, Sue." (00:30:38;
  others "Steve"); "OIT to reserve benchmarks" (01:57:29; others "OIC to preserve"); "OPRF" 18, "OPERS" 2,
  "OPEF" 2, "Operf" 1, against "OPERF" 2; Albourne as "Allborn", "all-born", "Alborn", "all born".
- Right: "Scott Wickizer" (00:01:48; the only one of the four earlier contenders with this spelling, and ElevenLabs
  also has it at 00:01:17), "Chair Akintor" (01:57:49,
  close), Steiner, Patterson, Kennedy, Howard.
- This contender was sent no key terms: `openai_form` in `src/asr_pilot/vendors.py` adds a `prompt` for
  whisper-1 and `keywords[]` for gpt-transcribe and nothing for the diarize model. The documentation we read
  (see `smoke-findings.md`) lists the `keywords` field for gpt-transcribe only. Whether a `prompt` field would
  be accepted for diarize was not tested. That may explain part of the OPERF variants and name differences,
  so its Names score may be understated relative to the five that were given terms.

Readability

- Turns with letters and timestamps (235 paragraphs, median 26 words). 61 runs of 30 or more words with no
  punctuation, about 2,840 words in all, for example "best for example cta in in 2024 and 2025 were
  towards" (00:29:56), "all right moving on to the next agenda item" (00:51:57), "real assets um it seems
  like i guess i'd like" (01:20:27). Sentence breaks in wrong places: "So it's our job to kind of. figure
  out" (00:49:00).

## Deepgram Nova-3 (Completeness 5, Speakers 4, Names 3, Sound cues 1, Readability 4; total 17)

Completeness

- Most words (17,860), keeping false starts: "For the rec is mic on? Can you hear me okay? Okay. Great.
  Alright. For for the record" (00:01:17).
- Alignment against diarize: no stretch of 8 or more words that diarize has and Deepgram lacks.
  Alignment of the other three against Deepgram: the only stretches they have and Deepgram lacks are
  whisper-1's loop and its extra phrase.
- One slip: "Rex?" at the end of Rex's turn (00:01:05), where the others have the chair's "Thank you, Rex"
  or "Thanks, Rex".

Speakers

- 17 numbered speakers, stable over the whole file. Speaker 1 is the chair from 00:00:00 to 02:00:14
  ("Let's get to the last agenda item", 01:32:11; "that concludes our October 21 meeting", 02:00:14).
  Speaker 3 is Tim Kane, 00:01:17 to 00:50:41. Speaker 5 is Ryan Lobdell (00:06:31). Speaker 8 is Steve
  Kennedy (00:23:27). Speaker 14 is Jamie McCreary (01:32:36 to 01:43:52) and Speaker 15 is Louise Howard
  (01:38:21, "for the record, Louise Howard"). Council members keep their numbers across the meeting:
  Speaker 6 at 00:14:49, 01:20:20 and 01:53:16; Speaker 4 from 00:11:39 to 01:50:16.
- Faults: the members' "Yes", "Second" and "Aye" (00:00:12 to 00:00:23) are inside the chair's Speaker 1
  turn; the chair's "Alright. Good morning," just before 01:32:36 actually begins Jamie McCreary's turn;
  "Thank you. Yeah. Yeah." at 01:43:48 merges the chair's thanks into Speaker 14.

Names and jargon

- Right: "OPERF" 32 times with no variants, "ORS", "SEIU", "capital market inefficiencies", Lobdell,
  Kennedy, Steiner, Patterson, Howard, "Chair Akintor" (01:57:49, close), "Kane" once (00:01:08, "team
  Kane").
- Wrong: "chair Akankari" (00:01:17); "Tim Kain" (near 00:01:27); "Scott Wickeiser" and "Wickeser";
  "Jamie McCreery" (01:32:36); "Deerling", "Dearling"; "Alborn", "Allborn", "Alborne"; "Ronen" (00:51:57),
  "Renee Jalejel" (00:52:19), "Raneen" (01:08:17); "SAFE" 20 times; "Diverse Bank Strategies" (00:06:32);
  "OAC" once (01:58:03).
- Numbers written as words or in full: "ORS six fifty six" and "INB one zero zero one" (01:33);
  "SEIU Local five zero three" (01:57:49) and "$7,300,000,000,000" (01:58:31); "$50,000,000 ... 200,000,000 ...
  Notable Capital Ten ... Fund six" (00:00:34).

Readability

- 136 paragraphs, median 110 words, each with a speaker number and timestamp. Four runs of 30 or more
  words without punctuation. Kept disfluencies need a tidy-up: "I I think", "that that", "to to where the
  the greatest inefficiencies are" (00:48:56).

## Google Gemini 3.5 Flash (Completeness 5, Speakers 3, Names 3, Sound cues 3, Readability 3; total 17)

Added 2026-12-20. Same rubric and same kind of evidence as the sections above. The data are in
`results/full/gemini-3-5-flash/normalized.json` (233 segments: 221 speech, 12 cue). Its prompt asked for real
speaker names and roles and for sound cues (silence, gavel, applause, laughter, inaudible), which the other
contenders were not asked for; the seven-term key list went in the prompt.

Completeness

- Alignment against Deepgram (lowercase words): no stretch of 10 or more words missing or added. Setting
  fillers aside, one missing block of 4 words and three added blocks of 4 or more (15 words); matching
  ratio 0.963. No repeated sentence of 7 or more words. "liquidity premium of 50 basis points" occurs twice,
  as in Deepgram. The SAIF governance passage at about 01:33:37 is present ("INV 1001" where the others have "INB").
- Coverage: the last segment ends at 7224.372 s; 227 of 232 segment ends equal the next start; largest gap 2.0 s.
  Two zero-length segments are short replies ("Oh, sorry?" 2562.7 s, "Right." 4467.4 s).

Speakers

- Named or role labels in 11 of the 12 chunks; only chunk 8 is all "Speaker N". Some chunks carry only a first name
  or a role: "Tim" (chunks 4 and 9), "Chair" (10 and 11), "Reneen" and "Brandon" (7), "Ryan Kane" (2 and 5). 31 distinct
  speech labels (32 if the null speaker of the cue segments is counted). The prompt gave "Chair Smith" as an example
  label, which may have encouraged the invented "Chair Accuardi", "Chair Tokunaga" and "Treasurer Read".
- Wrong or mixed names: "Chair Accuardi" (8, e.g. 00:00:00 "Welcome to the October 21st OIC meeting"), "Chair
  Tokunaga" (2), "Treasurer Read" (1, at 01:50:26; the minutes name is Steiner), "Ryan Kane" (13), which is a
  mix of Ryan Lobdell (00:09:59, 00:10:00) and Tim Kane (still speaking at 00:40:26). Tim Kane is also
  "Tim" (27 turns; 26 of them fall in Deepgram's Tim Kane speaker, 3) and "Tim Kane" (17, all in Deepgram's speaker 3).
  Five more "Tim" turns in chunk 9 (01:20:27, 01:20:42, 01:22:15, 01:22:57, 01:24:05) are a council member asking about
  the CPI premium: Deepgram speaker 6, ElevenLabs "Speaker 1" (the 01:22:15 turn also runs into a second speaker). So
  "Tim" covers two people. "Council Member Miller" (2), "Mr. Kim" (1) and "Steve Demarest" (1, at 01:55:25) were not
  checked.
- Right: Jamie McCreary, Louise Howard, Mike Powers, Steve Kennedy, Raneen Jalajel, Brandon Patterson,
  Treasurer Steiner, Rex. Short replies are separated: "Speaker 2: Yes." (00:00:12), "Speaker 3: Second."
  (00:00:19), "Speaker 2: Aye." (00:00:23).

Names and jargon

- 17 of 21 spot terms. Missing: Akintore, Olineck, Wickizer, Deierling. Right: Steiner (2), Lobdell (3), Kane
  (4), McCreary, Jalajel, Aon (6), SAIF (21, never "SAFE"), Albourne 4 times and "Alborn" 3 times.
- Year errors: "joined us in 2022" (00:01:52), "2023 Private Equity Climate Risk Scorecard" (01:58:24); the others
  have 2026. "is a tribute" for "is attributed" near 01:50.
- "Wickeiser" (00:01:46), "Dearling".

Sound cues

- 12 cues: 7 silence (00:34:16, 00:37:51, 00:52:13, 01:05:17, 01:22:59, 01:26:45, 01:32:21; 1 to 4 s), 4 laughter
  (01:20:40, 01:27:50, 01:42:11, 01:45:43), 1 cough (00:55:19). No gavel, applause or alarm. Each laugh falls within
  1.4 s of an ElevenLabs laugh; ElevenLabs has six laughs Gemini does not mark. Cross-vendor agreement only; no audio check.

Readability

- 165 paragraphs on the page (163 timestamps; the other 2 are draft-notice paragraphs, and the median and longest are the same without them), median 53 words, longest 596. Start times are per speaker turn only: each
  segment ends where the next begins (227 of 232 ends equal the next start). 221 speech turns, median 17 s, mean 32.6 s.
  11 turns are longer than 120 s (longest 237 s; 1,972 s together, about 27 percent of the recording) with no stamp
  inside, and 37 are longer than 60 s (4,150 s). The third review window is one segment from 01:50:26, 169 s (about 2 min 49 s); the 237 s turn is a different one, at 00:55:20.
- Same measurement on the rendered pages (gaps between consecutive `<time>` stamps): Gemini median 19 s, 51 gaps over
  60 s, 11 over 120 s, max 237 s; Deepgram 136 stamps, median 41 s, 55 over 60 s, 4 over 120 s, max 121 s, median
  paragraph 110 words, longest 383; ElevenLabs 263 stamps, median 8 s, 53 over 60 s, none over 120 s, max 120 s.
  Gemini does separate short replies ("Yes", "Second", "Aye", 00:00:12 to 00:00:23), which Deepgram and ElevenLabs fold
  into the chair's turn. About 489 uh/um fillers (Deepgram 0, ElevenLabs 523). 6 runs of 30 or more words without
  punctuation (Deepgram 4, ElevenLabs 8).
- Why 3: the defect is the 11 long blocks (over two minutes, 4 of them over three) without a stamp and the turn-level-only timing, not coarse stamps
  everywhere. The rubric has no anchor that settles 3 against 4: the cell is borderline. An independent reviewer scored
  it 4 (total 18) on the same evidence, with low confidence. Totals: Gemini 17 at 3, 18 at 4; Deepgram 17; ElevenLabs 19.
  Second place between Deepgram (17) and Gemini (17, or 18 at Readability 4) is a toss-up either way, and ElevenLabs stays first at 19.
  Kept at 3 here; the owner decides. If it were 4 and ElevenLabs's Sound cues were 3, ElevenLabs and Gemini would tie at 18.

## ElevenLabs Scribe v2 (Completeness 5, Speakers 3, Names 3, Sound cues 4, Readability 4; total 19)

Added 2026-12-20. Data in `results/full/elevenlabs-scribe-v2/normalized.json` (345 segments: 329 speech, 16 cue),
word-level timing, `keyterms` set to the seven-term list.

Completeness

- Alignment against Deepgram: no stretch of 10 or more words missing or added; no missing block of 4 or more
  words after fillers, four added blocks (20 words); matching ratio 0.968. No repeated sentence of 7 or more words.
  "liquidity premium of 50 basis points" twice, as Deepgram. SAIF governance passage present ("INB one zero zero
  one", "ORS six fifty-six", 01:33).
- Coverage: last end 7223.48 s; 22 of 344 segment ends equal the next start, largest gap 4.3 s. Four zero-length
  segments are single-word replies ("Yeah" 4936.0 s, "Mm-hmm." 5294.4 s, "Right" 5403.7 s, "Oh." 6126.7 s).

Speakers

- 6 labels, numbers only, restarting in every chunk; the first speaker of each chunk is "Speaker 1" (chair at
  00:00:00, a council member at 01:00:18; Ryan Lobdell Speaker 4 then Speaker 1 at 00:09:59).
- Within a chunk the sampled passages are right: 00:01:17 Tim Kane (Speaker 3) and Rex (Speaker 2) kept apart;
  00:41:05 "Thank you for the questions." (Speaker 1) then a council member (Speaker 2) at 00:41:10; 01:32:13 chair
  (Speaker 3) then Jamie McCreary (Speaker 4), where diarize swapped them.
- 00:00:00: "Yes ... Second ... Aye" sits inside Speaker 1's turn, as in Deepgram.

Names and jargon

- 17 of 21 spot terms. Missing: Akintore, Olineck, Deierling, Jalajel. Right: Steiner (3), Lobdell, Kane, Wickizer
  (1), McCreary, Aon, SAIF (17) and the five control names.
- "OPERS" 6 times against OPERF 26 (00:00:56 "That's all for OPERS", 00:01:04 "OPERS review"), though OPERF was a
  key term. "Albourne" once; "Alboran" 3, "Alborn" 2, "Allborn" 1. "Chair Akhimiri" (00:01:17), "Chair Acunto"
  (01:57:49), "Renice Jelajel", "Deerling", "Diversified Strategies" (00:06:31), "NAREIT Fund Index" for NCREIF,
  "SAFE" 3 times.
- Numbers often as words ("fifty million dollar", "twenty twenty-six", "Russell three thousand"): about 109
  number words against about 18 in Gemini; some digits too ("2 to 3%", "2.7%").

Sound cues

- 16 cues: laughter-type 10 (laughs 00:41:49, 00:51:40, 00:52:18, 01:20:41, 01:38:06; chuckles 01:27:52, 01:30:03,
  01:53:56; laughing 01:42:11, 01:45:43), clears throat 5 (00:00:32, 00:00:34, 01:23:02, 01:24:07, 01:51:19), inaudible 1
  (00:14:28). No gavel, applause or alarm (the chair says "you'll hear the alarm" near 01:55:14). Not checked
  against the audio. No rubric anchor for 4: above partial (3), below the 5 anchor.

Readability

- 265 paragraphs (263 turns and cues plus 2 draft-notice paragraphs; the median and longest are the same without them), median 25 words, longest 400. Longest segment 60 s, word-level times. About 523 uh/um fillers;
  stutters ("t- tend", "re-real"); 8 runs of 30 or more words without punctuation. No rubric anchor for 4;
  placed with Deepgram (kept false starts, spelled-out numbers), above "poorly broken up".

## Score changes after review

Totals out of 25: ElevenLabs 19, Deepgram 17, Gemini 17, gpt-4o-transcribe-diarize 14, gpt-transcribe 13,
whisper-1 10. The first table below covers the four earlier contenders only. The Gemini and ElevenLabs scores were set once and
then compared with an independent reviewer's scores, made from the rubric before seeing these: 9 of 10 cells agree, and
Gemini Readability differs (4 there, 3 here). The four earlier scores are unchanged.

| Cell | Was | Now | Why |
|---|---|---|---|
| gpt-transcribe Names | 4 | 3 | Names often wrong (see its section): the 3 anchor |
| diarize Speakers | 2 | 3 | Labels exist but swap and restart: the 3 anchor word for word |
| diarize Completeness | 4 | 5 | No difference from gpt-transcribe under the same alignment; garbles are not gaps |
| gpt-transcribe Readability | 2 | 3 | The 3 anchor, "punctuated but poorly broken up"; the anchors give no reason for 2 (see its section) |

Before the review the totals were Deepgram 17, gpt-transcribe 13, diarize 12, whisper-1 10. After it, diarize
is one point ahead of gpt-transcribe (14 against 13). That gap is within the margin of scorer judgment (the
diarize Names score may be understated because it was sent no key terms, and two of gpt-transcribe's cells
moved on re-reading), so these two are reported as tied (places 4 and 5 of six; places 2 and 3 of the four-contender ranking): gpt-transcribe leads on names, diarize on
Speakers, and they are level on Completeness, Sound cues and Readability. whisper-1 is three points behind
gpt-transcribe. It stays last not because of its points, which alone would put it close to gpt-transcribe,
but because of a qualitative defect: only it repeats a sentence three times in place of a passage the
other five have (all six contenders are now in), which the total does not show.

## Not scored here

- Delivery (page structure, contrast, reflow and so on) comes from the automated audit
  (`audit-findings.md`): all six pages Lighthouse 100, 0 axe violations. Not re-scored.
- deepgram-nova-3-book: a key-term variant of Deepgram, not a contender; not scored. See
  `bookterms-comparison.md` and `noise-rerun-findings.md`.
- gemini-3-5-flash and elevenlabs-scribe-v2 were not run when the first four sections were written (OpenRouter HTTP 402,
  negative balance); they are scored above.
