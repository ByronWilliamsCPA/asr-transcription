# Contributing

## Setup

    uv sync --all-extras

## Checks

Run these before opening a pull request:

    uv run pytest
    uv run ruff check .
    uv run basedpyright src/

The tests make no network calls and need no API keys.

## Conventions

- Use [Conventional Commits](https://www.conventionalcommits.org/) for commit
  messages and pull request titles. Signed commits are preferred.
- Never commit API keys, audio, board books, transcripts or vendor responses.
  `.env`, `audio/`, `results/` and `sources/` are gitignored; keep it that way.
- Do not run `run` against a vendor from tests or CI: it is a paid call.
- Decisions live in `docs/adr/`. If a change alters behaviour that an ADR
  describes, or makes a new decision, add or update an ADR and list it in
  `docs/adr/README.md`.

See [SECURITY.md](SECURITY.md) for reporting vulnerabilities.
