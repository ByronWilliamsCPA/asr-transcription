# 0002. Native OpenAI and Deepgram APIs for the headline contenders

- Status: Accepted
- Date: 2026-12-21 (decided during the pilot, written 2026-12-21)

## Context

The brief required two services to be in the comparison: OpenAI's hosted Whisper
family and Deepgram. It also allowed extra candidates where they might produce a
more accessible transcript. OpenRouter offers many models behind one key and one
request shape, which makes extras cheap to add, but it sits between the harness and
the vendor and can hide or reshape vendor-specific request fields and responses.

## Decision

- Call OpenAI (`whisper-1`, `gpt-transcribe`, `gpt-4o-transcribe-diarize`) and
  Deepgram (`nova-3`) through their own native APIs. These are the headline
  contenders, so the harness uses each vendor's own parameters directly: key terms
  or keywords, diarization, timestamps and word confidence.
- Use OpenRouter only for the extras: Google Gemini 3.5 Flash (an audio prompt
  through the Responses endpoint) and ElevenLabs Scribe v2 (OpenRouter's
  transcription endpoint).
- Later in the pilot, add native ElevenLabs contenders (`scribe_v2` and `scribe_v3`
  through ElevenLabs' own speech-to-text API). They are marked explicit-only: `run all`
  skips them, so a paid call needs its id typed. The OpenRouter route sends the
  recording as 12 chunks, so speaker labels restart in each chunk; the native
  endpoint takes the whole file in one request (see ADR 0004 for how those calls
  are protected from double billing).
- API keys come from environment variables only (or a `.env` file named by
  `ASR_TRANSCRIPTION_ENV_FILE`, of which only the known key names are read and which is never
  sourced). Keys are never written to files, logs or commit history.

## Consequences

- Each headline result reflects what that vendor's own API returns.
- Two code paths exist for ElevenLabs, so its OpenRouter and native results are
  separate contenders and are not interchangeable.
- Whisper-1 is a deprecated model (shutdown announced for 2027-02-26 in the vendor's
  deprecation notice), kept as a literal baseline. Its place in the comparison is as
  a reference point, not a recommendation.
- Prices in the contender registry are estimates from vendor price pages read during
  the pilot. For the OpenRouter contenders, the cost OpenRouter reports is the
  authoritative figure, and the estimate for Gemini was wrong by a wide margin
  (`REPORT.md`, Cost and time).

#ASSUME: model names, limits and prices recorded in `src/asr_transcription/contenders.py`
were correct on the dates they were read.
#VERIFY: re-check each against the vendor documentation before any new paid run.

Supporting evidence from the pilot is in the repository history (commits that
touched `docs/superpowers/notes/`), not in the current tree.
