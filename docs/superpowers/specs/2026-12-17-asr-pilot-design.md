# ASR Transcription Pilot: Design

Date: 2026-12-17
Status: Draft, awaiting owner review

## Goal

Compare speech-to-text options on one public meeting recording and judge how
good a starting draft each produces for a WCAG 2.1 AA accessible transcript.

- Audio under test: Oregon Investment Council (OIC) meeting audio, 2026-10-21
  (`10.21.26-OIC-Audio.mp3`, published by Oregon State Treasury). The owner has
  a local copy.
- Must include: Whisper (OpenAI hosted) and Deepgram.
- Extra candidates via OpenRouter where they might produce a more compliant
  transcript.

## Decisions made during brainstorming

| Topic | Decision |
|---|---|
| Ground truth | None. Qualitative side-by-side review plus a WCAG checklist. No WER figure. |
| Whisper deployment | Hosted (OpenAI), not local. |
| Harness approach | Native OpenAI and Deepgram APIs for the headline contenders; OpenRouter for extras. |
| Deliverable | Accessible HTML page per contender, rendered by one shared template. |
| Location | `~/dev/asr-transcription-pilot`, outside the homelab-infra repo. |

## Contenders

| # | Model | Via | Role |
|---|---|---|---|
| 1 | `whisper-1` | OpenAI native | Literal Whisper baseline. No diarization. Deprecated, shuts down 2027-02-26. |
| 2 | `gpt-transcribe` | OpenAI native | Whisper successor. Supports `keywords`. |
| 3 | `gpt-4o-transcribe-diarize` | OpenAI native | Speaker labels via `diarized_json`. Price unverified. |
| 4 | Deepgram `nova-3` | Deepgram native | Diarization, paragraphs, utterances, `keyterm`. |
| 5 | Gemini 3.5 Flash | OpenRouter chat with audio | Prompted transcript: speaker labels, sound cues, agenda-aware structure. |
| 6 | ElevenLabs Scribe v2 | OpenRouter transcription endpoint | Audio-event tagging, diarization. |

Model names and limits come from a 2026-12-17 doc review done by a summarizing
agent. Re-verify each against the vendor docs before the first paid call.

## Pipeline

1. Copy the original MP3 into `audio/` (read-only). Never modify the original.
2. `ffprobe` for duration, bitrate and size.
3. Make a mono 16 kHz working copy. Split at silences into chunks under the
   25 MB upload cap for the OpenAI models. Deepgram and Gemini get the whole file
   where limits allow.
4. Smoke test: run all six on a 5-minute clip before any full-file spend.
5. Full runs. Save every raw response to `results/<model>/raw.json`, plus cost
   and latency in `run.log`.
6. `normalize.py` converts each raw response to a common JSON shape: segments
   with start, end, speaker, text, and sound cues.
7. `render_html.py` renders each normalized file with one shared template.
8. Score (below) and write `REPORT.md`.

Raw responses are cached on disk so re-normalizing or re-rendering never
re-bills a transcription.

## Scoring

Content, scored 1 to 5 with notes per contender:

- Completeness: dropped passages, text invented over silence or at chunk joins.
- Speaker identification: present, consistent across the file, real names versus
  "Speaker N".
- Names and jargon: spot-check of about 20 terms (board member names, motions,
  votes, finance terms) taken from the official OIC minutes. The minutes are not
  verbatim, so they serve as an answer key for names and decisions only.
- Non-speech cues: applause, laughter, gavel, call to order.
- Readability: punctuation, paragraphing, timestamps.

Delivery, objective, run on each HTML page with axe-core and Lighthouse:

- 3.1.1 page language
- 2.4.2 page title
- 1.3.1 and 2.4.6 headings per agenda item
- 1.4.3 contrast
- 2.4.1 skip link
- 1.4.10 reflow

Plus a manual SC 1.2.1 and technique G158 checklist.

## WCAG background

SC 1.2.1 (Audio-only, prerecorded, Level A, therefore also required at AA)
requires an alternative that "presents equivalent information". W3C's
Understanding page and technique G158 describe speaker identification and
significant non-speech sounds as part of a good transcript; they are guidance,
not literal SC text. The scoring treats them as quality criteria, not pass/fail.

## Caveat the report must state

With no ground truth, no output can be certified AA-compliant: "equivalent
information" cannot be promised for an unreviewed machine transcript. The report
ranks contenders as starting drafts for a human review pass and describes how
much cleanup each appears to need.

## Error handling and safety

- Retries with exponential backoff; every run records cost, latency and chunk
  boundaries.
- If Deepgram returns a 504 on the full file (reported for requests over about
  10 minutes), fall back to callback or URL mode, then to chunking.
- API keys come from environment variables only. Never written to files, logs or
  commit history.
- The MP3 is untrusted input: kept in its own directory, scripts kept elsewhere,
  paths passed as arguments, Python that reads it run with `-I`.
- Audio is public, so no privacy handling is required for the audio itself.

## Layout

```
asr-transcription-pilot/
  audio/            original (read-only) and work/ (mono 16 kHz chunks)
  src/              runners per vendor, normalize.py, render_html.py
  results/<model>/  raw.json, normalized.json, transcript.html, run.log
  scoring/          rubric, spot-check terms, axe and Lighthouse reports
  docs/superpowers/specs/   this document
  REPORT.md
```

## Prerequisites and open items

- Local MP3 path (not yet known).
- Keys needed: OpenAI, Deepgram, OpenRouter. Their presence is not yet checked.
- Tooling check: `ffmpeg`, `ffprobe`, `uv`, and a headless browser for Lighthouse.
- Unverified facts to confirm first: OpenRouter per-model audio duration limits
  and pricing; `gpt-4o-transcribe-diarize` price; whether `gpt-transcribe`
  returns timestamps; Deepgram WebVTT or SRT helpers; reliability of prompted
  diarization and timestamps on a multi-hour file.
- Environment: the Bash tool failed with `EACCES` creating its temp directory
  during this session, so no shell checks have been run yet.
