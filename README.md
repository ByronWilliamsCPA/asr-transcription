# ASR transcription

Compares speech-to-text models on one public meeting recording and renders
each result as an accessible HTML transcript. The decisions behind the design
are recorded in [`docs/adr/`](docs/adr/README.md); the results are in
[`REPORT.md`](REPORT.md).

The study used one public meeting recording. The recording is not included in
this repository (`audio/`, `results/` and `sources/` are gitignored), so to
reproduce a run you supply your own audio file.

## Setup

Requires Python 3.12 or newer and [uv](https://docs.astral.sh/uv/). `prep` and
the audio steps also call `ffmpeg` and `ffprobe`; `audit` needs `npm install`,
`node` and Google Chrome or Chromium on the PATH.

    uv sync --all-extras

API keys are read by exact name. The four names are `OPENAI_API_KEY`,
`DEEPGRAM_API_KEY`, `OPENROUTER_API_KEY` and `ELEVENLABS_API_KEY`; a contender
needs only the key for its own vendor. Supply them one of three ways:

1. Export them in the shell. Exported variables always take precedence.
2. Put them in a `.env` file in the directory you run the command from.
3. Set `ASR_TRANSCRIPTION_ENV_FILE` to the path of a file that defines them.
   When it is set, that file is used instead of `./.env`.

No other location is searched. Only those four names are read from a file; the
file is parsed line by line and never sourced. Keys are never written to files
or logs.

## Typical run

    uv run asr-transcription prep --source "/path/to/meeting.mp3"
    uv run asr-transcription run all --smoke
    uv run asr-transcription build all --smoke
    uv run asr-transcription run all
    uv run asr-transcription build all
    uv run asr-transcription audit
    uv run asr-transcription report

`run` sends audio to the vendors and is paid. The native ElevenLabs contenders
are skipped by `run all` and need their id typed. Other commands
(`review-page`, `review-tally`, `crosscheck`, `shape`) work offline on results
already on disk; see `uv run asr-transcription --help`.

## Project files

- [LICENSE](LICENSE): MIT
- [SECURITY.md](SECURITY.md): reporting a vulnerability, and how keys and data are handled
- [CONTRIBUTING.md](CONTRIBUTING.md): development setup and checks
- [CHANGELOG.md](CHANGELOG.md)
- [docs/adr/](docs/adr/README.md): architecture decision records
