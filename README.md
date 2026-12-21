# ASR transcription

Compares speech-to-text models on one public meeting recording and renders
each result as an accessible HTML transcript. The decisions behind the design
are recorded in `docs/adr/`; the results are in `REPORT.md`.

Keys: set `OPENAI_API_KEY`, `DEEPGRAM_API_KEY` and `OPENROUTER_API_KEY` in the
environment, or point `ASR_PILOT_ENV_FILE` at a `.env` that defines them. Only
those three names are read; the file is never sourced.

Typical run:

    uv run asr-transcription prep --source "/path/to/meeting.mp3"
    uv run asr-transcription run all --smoke
    uv run asr-transcription build all --smoke
    uv run asr-transcription run all
    uv run asr-transcription build all
    uv run asr-transcription audit
    uv run asr-transcription report
