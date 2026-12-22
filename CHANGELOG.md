# Changelog

All notable changes to this project are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Added

- Command line tool `asr-transcription` with `prep`, `run`, `build`, `audit`,
  `report`, `review-page`, `review-tally`, `shape` and `crosscheck` commands.
- Contenders: OpenAI whisper-1, gpt-transcribe and gpt-4o-transcribe-diarize and
  Deepgram Nova-3 (with a variant using a board-book key-term list), all through
  their native APIs; Google Gemini 3.5 Flash and ElevenLabs Scribe v2 through
  OpenRouter; and explicit-only native ElevenLabs Scribe v2 and v3 contenders
  that `run all` skips.
- Raw vendor responses are saved first and parsed at build time, so a parser fix
  never costs a second paid request (ADR 0003). Native ElevenLabs calls are
  single-attempt, never chunked or retried (ADR 0004).
- One accessible, self-contained HTML page per contender, checked with Lighthouse
  and axe-core, and a blinded A/B review page with a tally command (ADR 0006).
- Offline two-vendor cross-check that sizes review-prioritisation policies from
  where ElevenLabs and Deepgram transcripts differ (ADR 0005).
- Architecture decision records in `docs/adr/`, including the choice to use no
  ground truth and report no word error rate (ADR 0001).
- `LICENSE` (MIT), `SECURITY.md`, `CONTRIBUTING.md` and this changelog.
- Windows notes in the README: the test suite was verified on native Windows,
  and the review key file takes the permissions of its folder there.
- A `Windows tests` workflow that runs the test suite on a native Windows runner
  for pull requests and pushes to `main`.

### Changed

- The environment variable that names a `.env` file is now
  `ASR_TRANSCRIPTION_ENV_FILE`. The key loader searches only that file, or `.env`
  in the current working directory; exported variables take precedence.

### Fixed

- Environment files are now read as UTF-8 on every platform, instead of the
  Windows code page. All other text files the tool reads or writes are also
  opened with an explicit UTF-8 encoding, and the lint config now flags any that
  are not.
- Passing a folder as the answers or key file to `review-tally` now reports "not
  a regular file" on Windows too, instead of a bare `PermissionError`.
