# 0004. Native ElevenLabs calls are single-attempt

- Status: Accepted
- Date: 2026-12-21 (decided during the pilot, written 2026-12-21)

## Context

The other contenders are protected against transient failures: a request that
fails with a retryable error is retried with backoff, and a whole-file Deepgram
request that times out (HTTP 504 or a read timeout) falls back to chunks.

The native ElevenLabs speech-to-text call is different. It is one paid request for
the whole file, and the vendor may have processed and billed the audio even when the
client sees a timeout, a 5xx or a dropped connection. Two things then go wrong if
the harness repeats the call:

- a retry sends the same audio again and can bill it a second time;
- a fallback to chunks sends the same audio as 12 requests, which can bill it again,
  and it restarts the speaker labels in every chunk, so the labels stop meaning
  anything across the whole file.

## Decision

- A contender whose API is `elevenlabs_stt` has `single_attempt` true (see
  `src/asr_transcription/contenders.py`). The runner (`run_contender` and
  `run_with_fallback` in `src/asr_transcription/runner.py`) makes exactly one HTTP request for
  it. It is never retried on 429, 5xx or transport errors, and never chunked.
- On failure, the runner raises after that one request. It first records the error
  body (with the API key redacted) and an allow-list of response headers in
  `raw/failure.json` and in `run.log`. The headers may show whether the failed call
  was billed. Nothing is written under the `part-NNN` names, so a failure can never be
  read back as a result.
- The read timeout for the native call is raised to 3600 seconds, because a two-hour
  file is processed before the answer comes back.
- The native contenders are explicit-only: `run all` skips them, so each paid call
  needs its id typed.

## Consequences

- A native ElevenLabs failure needs a person to decide whether to pay for a second
  attempt. The harness never makes that decision.
- A transient error that a retry might have fixed ends the run instead.
- The cost of this choice is convenience; the benefit is that the number of paid
  requests for a native ElevenLabs run is bounded at one per part.

#CRITICAL: one repeated request can bill the same audio twice.
#VERIFY: `tests/test_runner.py::test_native_elevenlabs_failure_makes_one_attempt_and_never_chunks`
and `test_native_elevenlabs_failure_keeps_the_error_body_and_logs_the_failure`.

Supporting evidence from the pilot is in the repository history (commits that
touched `docs/superpowers/notes/`), not in the current tree.
