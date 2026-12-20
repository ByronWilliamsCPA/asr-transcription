# Task 8 smoke findings (2026-12-17)

Scope: prep of the real recording, then `asr-pilot run all --smoke` (5-minute clip) with live keys.
Four of six contenders ran. Both OpenRouter contenders are blocked by account balance, not by code.

Update 2026-12-20: both OpenRouter contenders have since run on the full recording; see `REPORT.md` and `scoring-evidence.md`.

## Prep

- Source: `10.21.26-OIC-Audio.mp3`, 46,637,028 bytes, sha256 `97a72fe1b701e5f02ef97fdcbb792e479bd2ed3556456e58213835bdf0da9242`.
- `audio/original.mp3` is a fresh copy (it did not exist before): same size and sha256, mode 0444.
- `prep.json` now records `source_size` and `source_sha256`, and `prepare` raises if an existing
  `original.mp3` has a different hash than the source (it used to reuse it silently).
- Duration 7224.372 s, 817 silences, 12 chunks. Planned chunk lengths 591.7 to 619.6 s.
  Measured with ffprobe (the cuts use `-c copy`): min 591.732 s, max 619.596 s, total 7224.732 s.
  Per-chunk drift from the plan is -0.06 to +0.07 s; the total is 0.36 s longer than the source.
  Largest chunk is 3.72 MB, far under the 25 MB upload cap. The whole working copy is 42 MB.

## Smoke results

| Contender | Result | Wall s | Est. cost USD |
|---|---|---|---|
| whisper-1 | ok, 45 segments | 11.3 | 0.030 |
| gpt-transcribe | ok, 1 untimed segment (json only, no timestamps) | 8.8 | 0.0225 |
| gpt-4o-transcribe-diarize | ok, 71 segments, speakers A to D | 92.7 | 0.030 |
| deepgram-nova-3 | ok, 93 utterances, speakers 0 to 2 | 1.1 | 0.028 |
| gemini-3-5-flash | FAILED, HTTP 402 | | 0 |
| elevenlabs-scribe-v2 | FAILED, HTTP 402 | | 0 |

Total estimated spend about $0.11. OpenRouter body (redacted, no key in it):
`This request requires at least $0.50 in balance for audio ... code 402, limit_source openrouter_credits`.
The key endpoint reports `total_credits` 490 and `total_usage` 490.17, so the balance is slightly negative.
The same 402 came back for a 3-second clip and on both endpoints, so it is a flat balance gate that runs
before any request validation. Owner action: add OpenRouter credit, then run
`asr-pilot run gemini-3-5-flash --smoke --force` and `asr-pilot run elevenlabs-scribe-v2 --smoke --force`.
No doc-guided retry was possible, so this is not counted as two failed attempts.

## Tag resolution

| Tag | Outcome | Evidence |
|---|---|---|
| `_check` error-shaped 200 bodies (vendors.py) | held for OpenAI and Deepgram; open for OpenRouter | no top-level `error` or `status` key in four real bodies |
| OpenAI `keywords[]`, `timestamp_granularities[]` | held | HTTP 200; docs list `keywords` for gpt-transcribe only |
| OpenAI diarize `diarized_json` + `chunking_strategy=auto` | held | HTTP 200, segments with speaker, start, end, text |
| Deepgram `keyterm` and flags | held | HTTP 200, `results.utterances[]` with int `speaker` |
| Deepgram whole-file size and 504 | open | only the 5-minute clip ran; the 42 MB whole-file call is part of the full run |
| OpenRouter STT field names | doc-confirmed, live open | API reference: `diarize` (bool, needs `verbose_json`), `keyterms`, `input_audio{data,format}`; no `diarization` field |
| OpenRouter STT word grouping and `audio_event` duplication | open | needs a live response; reference says `segments[].speaker` (int) and `speaker_label` (str), `words[].type` word or audio_event |
| Gemini Responses request shape | doc-confirmed, live open | docs show `input_audio{data,format}` with `mp3` |
| Gemini reply shape, timestamps, speaker labels | open | requires a live response; spot-check first minute against the clip when it can run |
| Speaker ids zero-based | held | Deepgram ints 0 to 2; OpenAI diarize uses letters, rendered "Speaker A" |
| OpenAI chunk-relative times | held | whisper-1 first segment starts at 0.64 s, last ends 299.2 s of a 300 s clip |
| Last Gemini segment ends at part.end | by design | reworded as a design note, not an assumption |
| report.py excerpt windows | held | recording is 7224 s, last window ends 6720 s |
| audit.py timeout | held | about 6 s per page |
| audit.py Lighthouse JSON shape, Chrome | held | score 100 and no failed audits on four pages; Chrome 150 with `--no-sandbox` |
| render.py CSS contrast | open | Lighthouse 100 and axe 0 violations on four pages (colour-contrast included), but the 3:1 non-text rule is not covered by axe; left for Task 10 |

## Contender slugs, prices and OpenAI facts

- OpenRouter listing (public `/api/v1/models`): `google/gemini-3.5-flash` and `elevenlabs/scribe-v2` exist.
  Gemini audio input is priced per token ($3 per million audio tokens). When this note was written
  `price_per_min` was left None and the run summary used the reported `usage.cost`. Later, commit ef42064 set
  Gemini to 0.0194 USD per minute, taken from one smoke run. The full run then reported $1.5150 for 7224 s,
  about 0.0126 USD per minute, so the registry value is higher than the full-run rate (one smoke run is a
  weak basis for a per-minute price). Scribe v2 is $0.0000611 per second, about $0.0037 per minute in the
  registry; the full run reported $0.5418 for 7224 s, about 0.0045 USD per minute, also above the registry
  value. `reported_cost_usd` in `summary.json` is the authoritative figure for both.
- OpenAI pricing page: whisper-1 $0.006, gpt-transcribe $0.0045, gpt-4o-transcribe-diarize $0.006 per minute.
  Changed: diarize None to 0.006. Deepgram Nova-3 $0.0043 plus keyterm $0.0013 equals the existing 0.0056.
- OpenAI deprecations page: whisper-1 is deprecated with shutdown 2027-02-26; replacements `gpt-live-transcribe` or `gpt-transcribe`.
  The API reference says the same for gpt-4o-transcribe-diarize, which is the other legacy contender.
- gpt-transcribe returns `text`, `languages`, `usage` only (no timestamps, no segments); `json` is its only format.

## Code changes

1. `audio.py`: record source size and sha256; refuse a stale `original.mp3`.
2. `audit.py`: Lighthouse rejects `file://` with INVALID_URL. The page is now served from a temp copy on
   127.0.0.1 for the Lighthouse call (axe still uses the file URL and works).
3. `contenders.py`: prices for diarize and Scribe v2.

Fix round 1 (review findings):

4. `audit.py`: under WSL, Chrome writes `C:\Users\...\lighthouse.*` temp dirs (they can hold page text) into its
   working directory, which had been the repo root. Lighthouse now runs from a throwaway temp directory, and
   `.gitignore` ignores `lighthouse.*` and `**/lighthouse.*/` as a safety net. If one still appears in the repo
   root, delete it; do not commit it.
5. `normalize.py`: a contender whose vendor returns no timing (gpt-transcribe always; others only when their
   segment lists are missing) now carries a Transcript note, shown on the page and in the report Notes cell.
6. `audio.py`: a rerun of `prep` with the source file missing checks `original.mp3` against the sha256 recorded in
   `prep.json` instead of failing.

## Observations, not fixed

- Deepgram's last utterance ended 2 s after the end of the audio (301.99 s against 300.06 s). Cosmetic.
- gpt-4o-transcribe-diarize took 92.7 s for 5 minutes, so a full run is roughly 3 minutes per 10-minute chunk.
