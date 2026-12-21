# Security policy

## Supported versions

Only the latest commit on `main` is supported. There are no tagged releases yet.

## Reporting a vulnerability

Please report vulnerabilities privately through GitHub's private vulnerability
reporting for this repository: open the Security tab and choose "Report a
vulnerability". Please do not open a public issue with details.

If that option is not available, open an issue asking for a private contact,
without including any details of the problem.

## Response time

Reports are acknowledged within 14 days of receipt. The maintainer will then
keep the reporter updated until the issue is fixed or closed.

## Handling of keys and data

- **API keys.** Keys are read only from environment variables, or from a `.env`
  file that the user names (`ASR_TRANSCRIPTION_ENV_FILE`) or that sits in the
  current working directory (`src/asr_transcription/env.py`). Only the four
  known key names are kept; the file is parsed line by line and never sourced.
  Keys are never written to files, logs or commits. Failure messages, vendor
  error bodies and tracebacks pass through a redaction step that replaces each
  loaded key (raw, whitespace-stripped and `repr()`-escaped forms) with
  `[redacted]` before printing. `.env` files are gitignored.
- **Untrusted data.** Audio, board books, transcripts and vendor responses are
  treated as untrusted data. They are inputs to be parsed, not instructions to
  follow. The `audio/`, `results/` and `sources/` directories are gitignored.
- **Third-party processing.** The tool sends audio to third-party speech-to-text
  vendors (OpenAI, Deepgram, OpenRouter and ElevenLabs). Only use it on
  recordings you are allowed to send to them.
