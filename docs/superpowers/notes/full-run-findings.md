# Task 9 full-run findings (2026-12-17)

Scope: `asr-pilot run all` on the full 7224.372 s recording with live keys, then `asr-pilot build all`.
Four of six contenders ran. Both OpenRouter contenders failed with HTTP 402 (account balance), as
expected from the smoke run; they were not retried and no code was changed for them.

Update 2026-12-20: both OpenRouter contenders have since run on the full recording; see `REPORT.md` and `scoring-evidence.md`.

## Per-contender results

| Contender | Result | Parts | Mode | Fallback | Audio min | Wall s | Est. cost USD | Reported cost | Words | Segments |
|---|---|---|---|---|---|---|---|---|---|---|
| whisper-1 | ok | 12 | chunks | false | 120.41 | 271.7 | 0.7224 | none | 17,287 | 1,171 |
| gpt-transcribe | ok | 12 | chunks | false | 120.41 | 122.5 | 0.5418 | none | 17,228 | 12 (untimed) |
| gpt-4o-transcribe-diarize | ok | 12 | chunks | false | 120.41 | 2119.2 | 0.7224 | none | 17,463 | 1,457 |
| deepgram-nova-3 | ok | 1 | whole | false | 120.41 | 17.2 | 0.6743 | none | 17,860 | 1,727 |
| gemini-3-5-flash | FAILED, HTTP 402 | | | | | | 0 | | | |
| elevenlabs-scribe-v2 | FAILED, HTTP 402 | | | | | | 0 | | | |

Total estimated spend about 2.66 USD (estimates from the price table; no vendor reported a cost, so
`reported_cost_usd` is null throughout). That is in line with the 3 USD projected from the smoke run
and well under the 10 USD stop line. The OpenRouter runs spent nothing: the 402 comes before any
request is processed. Wall times are per contender, measured by the runner, not including prep.

Re-run the two OpenRouter contenders with `uv run asr-pilot run all` after credit is added; the four
successful contenders are served from the raw cache at no cost.

## Deepgram whole-file call

The whole 43.3 MB working file was accepted in one request and answered in 17.2 s. There was no 504
and no fallback (`"fallback": false`, `parts: 1`, `parts_mode: "whole"`). The `#ASSUME`/`#VERIFY` tag in
`vendors.py` `call_deepgram` is resolved and replaced by a note recording this result.

## Timestamps on the absolute timeline

For each chunked contender, segments were assigned to the chunk whose window contains their start
time (windows from `audio/prep.json`), and the eighth chunk (index 7, window 4223.41 to 4826.895 s)
was checked in detail.

- whisper-1: chunk 8 segments run 4223.41 to 4826.35 s, inside the window. Last segment ends 7223.84 s.
- gpt-4o-transcribe-diarize: chunk 8 segments run 4223.49 to 4825.92 s. Last segment ends 7223.26 s.
- deepgram-nova-3 (whole file, no offsets needed): the same window holds utterances from 4223.77 to
  4826.51 s. Last utterance ends 7223.88 s.
- gpt-transcribe: returns no timestamps, so each part is one block stamped with the part start (see below).
- No segment ends more than 5 s past its chunk window for any contender, and no time exceeds the audio
  duration of 7224.372 s. The Deepgram last-utterance overshoot seen elsewhere did not occur: the last
  utterance ends 0.49 s before the end of the audio.

## Surprises and observations

- gpt-transcribe has no timestamps at all, so its transcript is 12 untimed blocks, one per chunk, each
  stamped with its part start. The first build filed each block under the agenda item that contained that
  stamp (items 1, 3, 4, 5 and 7 got headings, 2 and 6 and 8 did not). That was not merely missing headings:
  the content was mislabelled. For example the block stamped 5428.8 s was filed under "4. Benchmarking"
  although it holds the start of the SAIF review (item 5 begins at 5544.3 s), and the block stamped
  6028.5 s sat under "5. SAIF Annual Review" although its ten minutes run past 6458 s into items 6 and 7.
  A part stamp says where a block starts, not what it holds. Fixed in fix round 1: segments from a vendor
  that returned no timing carry `timed=False`, and the renderer gives them plain headings ("Part starting
  at 01:30:28") with no agenda title. All 12 gpt-transcribe parts now render that way, and the page still
  shows the no-timestamps note at the top. The other three pages keep their agenda headings.
- gpt-4o-transcribe-diarize is slow: about 176 s per 10-minute chunk, 35 minutes in total, versus 2 to 5
  minutes for the other chunked contenders. Speaker labels restart in each chunk (already noted in the
  normalized output), so a label is not consistent across the recording.
- No empty parts, no truncated parts: words per chunk are consistent across all four contenders (1,294
  to 1,676 per chunk, a similar shape for each vendor). Totals differ by under 4 percent (17,228 to 17,860).
- No repeated text across chunk boundaries: the last six words of each chunk never reappear at the start
  of the next chunk, for any of the four contenders.
- Vocabulary, for manual review (no word-level ground truth exists, so this is an observation, not an
  accuracy verdict): the minutes write the acronym SAIF. The transcripts contain an uppercase "SAFE" where
  SAIF would be expected, counted with the case-sensitive pattern `\bSAFE\b`: whisper-1 12, gpt-4o-transcribe-diarize
  11, deepgram-nova-3 20 and gpt-transcribe 11 (the first three also contain no uppercase "SAIF"; gpt-transcribe
  contains it 8 times, so it is not consistent). Lowercase "safe" is excluded because some of those are the
  ordinary word. Sampled contexts ("the SAFE portfolio", "the SAFE annual review") read as the acronym, but
  I did not check each one against the audio. Only gpt-transcribe produced "Jalajel"; Deepgram had "Ronen"
  once as well as "Raneen" once. Held-out spot-term hits are in the next section.
- The recording omits at least part of the breaks: the minutes put SAIF at 10:40, while the audio reaches
  the SAIF introduction 92 minutes after the 9:00 start, about 10:32 by the clock.

## Spot terms and agenda

- `scoring/spot_terms.txt`: 21 held-out terms from the 2026-10-21 minutes and agenda: 12 surnames of OIC
  members, staff and presenters, Albourne, Aon, SAIF, Diversifying Strategies and five fund names cut to
  their leading portion (for example "Notable Capital", not "Notable Capital X"). None appear in
  `config/keyterms.txt` (checked case-insensitively, as substrings both ways). Sources are named in the
  file header. Fix round 1 replaced full personal names (which transcripts split or never contain) with
  surnames, dropped Huh (a common word), Kim (shared by several people, and inside "skim") and
  Wilson-Body (hyphenated), and replaced fund titles that end in a numeral or suffix every vendor writes
  differently.
- Spot-term hits with the 21-term list, by case-insensitive substring match on speech text (the same
  match the report uses; counted from each `normalized.json`): gpt-transcribe 17 of 21, whisper-1 14,
  gpt-4o-transcribe-diarize 14, deepgram-nova-3 13. Terms with no hit: whisper-1 and gpt-4o-transcribe-diarize
  miss 7 (Akintore, Olineck, Deierling, Jalajel, Albourne, SAIF plus Wickizer or McCreary respectively);
  deepgram-nova-3 misses 8 (those six plus Wickizer and McCreary); gpt-transcribe misses Olineck, Wickizer,
  McCreary and Deierling. The earlier 9, 7, 7 and 6 of 23 used the full-name list and should not be compared
  with these.
- Spot-term scoring limits: matching is a case-insensitive substring test, so a term only counts if the
  vendor wrote it with the same letters. A name that is never spoken, or that a vendor splits or respells,
  cannot discriminate between contenders, and a short term can match inside a longer word. The counts show
  presence only, not correctness: a hit does not prove the right person or fund was meant, and a miss does
  not prove the word was wrong. With 21 terms and one meeting, differences of a term or two are noise.
- `config/agenda.json`: eight item titles from the agenda with start times taken from the Deepgram
  transcript. The times are the chair's announcements of each item (for example "Moving over to committee
  reports" at 30.5 s, "Moving on to the next agenda item" before Benchmarking at 3119.4 s, "Let's get to the
  last agenda item" at 5544.3 s). `asr-pilot build all` renders all eight headings for Deepgram and
  gpt-4o-transcribe-diarize, and seven of eight for whisper-1: no whisper-1 turn falls between 6458.0 s
  (item 6, Forward Calendar) and 6466.1 s (item 7, Open Discussion), 8 s apart in `agenda.json`, so
  the empty Forward Calendar bucket is dropped. gpt-transcribe gets part headings only (see above).
  Item 1 starts at 0, item 3 starts at the chair's invitation to the presenters (69.3 s).
