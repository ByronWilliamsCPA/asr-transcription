# Task 9 full-run findings (2026-12-17)

Scope: `asr-pilot run all` on the full 7224.372 s recording with live keys, then `asr-pilot build all`.
Four of six contenders ran. Both OpenRouter contenders failed with HTTP 402 (account balance), as
expected from the smoke run; they were not retried and no code was changed for them.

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

- gpt-transcribe has no timestamps at all, so its transcript is 12 untimed blocks, one per chunk. With
  `config/agenda.json` in place, only the agenda items that contain a chunk start get a heading in its
  page (items 1, 3, 4, 5 and 7); the others have no block to attach to. This is a property of the vendor
  output, not a bug in the renderer.
- gpt-4o-transcribe-diarize is slow: about 176 s per 10-minute chunk, 35 minutes in total, versus 2 to 5
  minutes for the other chunked contenders. Speaker labels restart in each chunk (already noted in the
  normalized output), so a label is not consistent across the recording.
- No empty parts, no truncated parts: words per chunk are consistent across all four contenders (1,294
  to 1,676 per chunk, a similar shape for each vendor). Totals differ by under 4 percent (17,228 to 17,860).
- No repeated text across chunk boundaries: the last six words of each chunk never reappear at the start
  of the next chunk, for any of the four contenders.
- Vocabulary: the acronym SAIF comes out as "SAFE" in whisper-1 (12 times), gpt-4o-transcribe-diarize (11)
  and deepgram-nova-3 (20); gpt-transcribe writes "SAIF" 8 times (plus "SAFE" 12 times, so not consistent).
  Only gpt-transcribe produced "Jalajel"; Deepgram had "Ronen" once as well as "Raneen" once. Held-out spot terms
  found by plain case-insensitive substring match:
  gpt-transcribe 9 of 23, whisper-1 7, gpt-4o-transcribe-diarize 7, deepgram-nova-3 6. This is a crude
  check; the report's term table is the scored version.
- The recording omits at least part of the breaks: the minutes put SAIF at 10:40, while the audio reaches
  the SAIF introduction 92 minutes after the 9:00 start, about 10:32 by the clock.

## Spot terms and agenda

- `scoring/spot_terms.txt`: 23 held-out terms from the 2026-10-21 minutes and agenda (OIC member and
  staff names, presenters, Albourne, Aon, SAIF, the Diversifying Strategies Portfolio and five fund names).
  None appear in `config/keyterms.txt` (checked case-insensitively). Sources are named in the file header.
- `config/agenda.json`: eight item titles from the agenda with start times taken from the Deepgram
  transcript. The times are the chair's announcements of each item (for example "Moving over to committee
  reports" at 30.5 s, "Moving on to the next agenda item" before Benchmarking at 3119.4 s, "Let's get to the
  last agenda item" at 5544.3 s). `asr-pilot build all` renders all eight headings for Deepgram.
  Item 1 starts at 0, item 3 starts at the chair's invitation to the presenters (69.3 s).
