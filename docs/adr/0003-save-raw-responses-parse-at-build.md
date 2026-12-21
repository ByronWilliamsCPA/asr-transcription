# 0003. Separate the vendor call from parsing

- Status: Accepted
- Date: 2026-12-21 (decided during the pilot, written 2026-12-21)

## Context

Every transcription request is a paid call, and a full two-hour recording costs
real money per contender. The code that turns a vendor response into a common
transcript shape (`normalize.py`) and the code that renders the HTML page
(`render.py`) change often as edge cases appear. If parsing happened inside the
vendor call, every parser fix would risk a second paid request.

## Decision

- The run step (`asr-transcription run`) only calls the vendor and saves what came back,
  unparsed. For each part of the audio it writes `raw/part-NNN.json` (the response)
  and `raw/part-NNN.meta.json` (a sidecar). The sidecar records the contender, the
  part's time range and file name, and the parts mode (whole file or chunks). A
  contender with its own key-term list also records a digest of that list, and native
  ElevenLabs records the names of the request fields it sent (never their values).
- The sidecar is written last, so a crash between the two writes leaves a raw file
  that reads as a cache miss, not as a result.
- The build step (`asr-transcription build`) reads the raw files, checks each against its
  sidecar, parses them into a normalized transcript and renders the page. It makes no
  network call and costs nothing, so it can be repeated after any parser change.
- A raw file whose sidecar is missing or differs from what the current preparation
  would produce is refused, so a mix of two runs is never rendered as one meeting.
  Starting a new run removes the old summary and derived files first, so a failed run
  cannot leave a summary that claims success.

## Consequences

- Re-parsing, re-rendering and re-auditing are free and repeatable.
- Raw responses are the record of what each vendor returned. They can be large and
  are kept out of version control (`results/` is gitignored).
- Changing the request (for example editing a key-term list) makes the paid cache
  stale on purpose; the next run will call the vendor again.
- Because the parser is separate, a parsing bug never requires paying for the audio
  again, but a wrong request does.

#CRITICAL: a summary that survives a failed run would let `build` trust raw files
from two different runs. #VERIFY: `tests/test_runner.py` covers the removal of the
summary and derived files at run start.

Supporting evidence from the pilot is in the repository history (commits that
touched `docs/superpowers/notes/`), not in the current tree.
