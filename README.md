# ASR transcription proof of concept

## Summary

Automatic transcripts of meeting audio are often not accurate enough to use as
they are. This proof of concept looks at one way to improve on that: send the
audio to several speech-to-text services, compare what each one returns, and
render each result as an accessible HTML transcript that a person can then
review and correct.

It does this for one public meeting recording of about two hours. Each service
tested is called a **contender** in this repository: one speech-to-text model,
reached through one vendor's API (the way a program talks to that vendor's
service), with one set of settings. There are six scored contenders, plus
variants and experimental extras.

What was and was not measured:

- No human-checked reference transcript exists for the recording, so the
  project reports **no word error rate and no accuracy percentage**
  ([ADR 0001](docs/adr/0001-no-ground-truth-no-wer.md)).
- The contenders were compared qualitatively by one reviewer, who scored each
  from 1 to 5 on completeness, speakers, names and jargon, sound cues and
  readability ([scoring/rubric.md](scoring/rubric.md)). Names were checked
  against the published minutes and agenda. Nothing was checked against the
  audio.
- The generated HTML pages were checked with automated accessibility tools
  (axe-core and Lighthouse). A passing result describes the page markup only,
  not whether the words are correct.
- **No Microsoft Teams transcript is one of the contenders.** This repository
  contains no comparison with Teams and cannot show that any contender is more
  accurate than Teams, or less.
- No output is certified as meeting WCAG 2.1 AA. The project treats every
  result as a starting draft for a human review pass.

The recording itself is not in this repository. To reproduce a run you supply
your own audio file.

## Where to find the results

- [REPORT.md](REPORT.md) is the written report for the study: run summary,
  transcript statistics, side-by-side excerpts, reviewer scores, a
  recommendation, and the limits of the comparison. It also says which meeting
  was used. Its status section states:
  "There is no ground truth, so the ranking below stays provisional: it says
  which draft looks like the best place for a human reviewer to start, not which
  service is accurate."
- Its recommendation section adds: "Whichever draft is chosen, a person has to
  listen to the whole meeting to confirm who speaks."
- [docs/adr/](docs/adr/README.md) holds the architecture decision records:
  why there is no word error rate (0001), why some vendors are called through
  their own APIs (0002), why raw responses are saved and parsed later (0003),
  why one ElevenLabs call is never retried (0004), the two-vendor cross-check
  policy (0005), and the accessible page design (0006).

## Data handling and cost

These facts come from the source code (`src/asr_transcription/vendors.py`,
`contenders.py`, `env.py`) and [SECURITY.md](SECURITY.md).

- The `run` command uploads audio to third-party vendors. The API addresses in
  the code are `api.openai.com` (OpenAI), `api.deepgram.com` (Deepgram),
  `openrouter.ai` (OpenRouter, which forwards requests to Google Gemini and to
  ElevenLabs) and `api.elevenlabs.io` (ElevenLabs, native API).
- Besides the audio, each request can carry a list of key terms (names and
  jargon that the vendor should expect) read from `config/keyterms.txt` or
  `config/keyterms_book.txt`. The Gemini request also carries a text prompt.
- The `build`, `audit`, `report` and `crosscheck` commands make no vendor
  calls. `audit` also hides the API keys from the Node and Chrome processes it
  starts.
- API keys are read only from environment variables, or from a `.env` file in
  the current directory or the file named by `ASR_TRANSCRIPTION_ENV_FILE`. Only
  the four key names below are read from a file, and the file is never run as
  a script. Keys are not written to files or logs, and failure messages pass
  through a redaction step. See [SECURITY.md](SECURITY.md).
- The recording used in this study is a public meeting. If you use audio that
  is not public, it is sent to the vendors listed above, so your organization
  must review their terms and decide whether that is allowed before you run
  `run` on it. SECURITY.md says the same: only use it on recordings you are
  allowed to send to them.
- `run` makes paid requests, and the full two-hour recording is billed per
  contender. The native ElevenLabs contenders are skipped by `run all` so that
  each paid call needs its id typed. A native ElevenLabs request is made once
  and never retried, because a retry could bill the same audio twice
  ([ADR 0004](docs/adr/0004-single-attempt-native-elevenlabs-calls.md)). The
  code records that OpenRouter requests were refused with HTTP 402 (account
  balance too low) until the account was credited. Costs from the study are in
  the "Cost and time" section of [REPORT.md](REPORT.md); check the vendors'
  current prices before any new run.
- `run --smoke` uses a five-minute clip, which is a cheaper way to check that a
  key and a contender work.

## Adopting this in your environment

### Accounts and keys

A contender needs only the key for its own vendor. Set these variables by exact
name:

| Variable | Needed for |
| --- | --- |
| `OPENAI_API_KEY` | `whisper-1`, `gpt-transcribe`, `gpt-4o-transcribe-diarize` |
| `DEEPGRAM_API_KEY` | `deepgram-nova-3`, `deepgram-nova-3-book` |
| `OPENROUTER_API_KEY` | `gemini-3-5-flash`, `elevenlabs-scribe-v2` |
| `ELEVENLABS_API_KEY` | the native ElevenLabs contenders (`elevenlabs-scribe-v3-native`, `elevenlabs-scribe-v2-native`, `elevenlabs-scribe-v3-native-defaults`) |

Export them in the shell, or put `NAME=value` lines in a `.env` file in the
directory you run the commands from. Exported variables take precedence. If
`ASR_TRANSCRIPTION_ENV_FILE` is set, that file is used instead of `./.env`. No
other location is searched.

### Runtime prerequisites

- Python 3.12 or newer and [uv](https://docs.astral.sh/uv/).
- `ffmpeg` and `ffprobe` on the PATH, for `prep` (the code calls both).
- For `audit` only: Node.js with `npm`, and Google Chrome or Chromium that
  `google-chrome` or `chromium` resolves to on the PATH.
- Network access to the vendor APIs above, for `run` only.

### What was verified

The commands in this README were run on Ubuntu 24.04 under WSL2, from a clean
clone of the committed branch. Apart from the test suite (see
[Windows notes](#windows-notes)), nothing was run on native Windows. As written,
the `audit` step looks for `google-chrome` or `chromium` on the PATH and starts
`node_modules/.bin/lighthouse`, so it should not be expected to work on native
Windows without changes. On a Windows machine, use WSL2 or a Linux host.

The steps that need keys (`run` and everything that depends on its output) were
not re-run for this README. For them only the options were checked against
`--help` output.

### Windows notes

- The test suite was verified on native Windows with Python 3.12 and uv.
- Environment files are read as UTF-8.
- Windows does not support the POSIX `0600` permission mode. The review key file
  (`review-key.json`, which unblinds the review) therefore takes the permissions
  of the folder it is written to. Keep the results folder somewhere only the
  reviewer's account can read.
- A few tests are POSIX-only and run on Linux CI.

### Known limitations and open items

These come from [REPORT.md](REPORT.md), the ADRs and the code.

- The ranking is provisional. It rests on one reviewer, one meeting, and one run
  of each contender. Differences inside the top three and inside the bottom
  three are within the margin of the reviewer's judgment (REPORT.md, "Limits of
  this comparison").
- The comparison is not like for like. Five contenders were sent the audio in 12
  chunks, so speaker labels restart in each chunk; Deepgram took the whole file
  in one request. Key terms and prompts were not sent equally to every
  contender (REPORT.md, "Limits of this comparison").
- Agreement between two services is not correctness. The cross-check (below)
  sizes how much audio a reviewer would have to listen to; it never says which
  vendor is right, and a word both services get wrong is not flagged
  ([ADR 0005](docs/adr/0005-two-vendor-cross-check-review-policy.md)).
- The step that would turn the ranking into measured accuracy is not done: a
  human-corrected reference transcript for at least part of the recording
  (ADR 0001, ADR 0005).
- Automated page checks do not cover screen reader reading order, reflow at
  320 px, text-spacing overrides or the accuracy of the words, so a person
  still has to check those before any transcript is published
  ([ADR 0006](docs/adr/0006-one-accessible-html-page-per-contender.md), and the
  checklist in REPORT.md).
- `whisper-1` is a deprecated model, kept only as a baseline
  ([ADR 0002](docs/adr/0002-native-apis-for-headline-contenders.md)). Model
  names, limits and prices in `src/asr_transcription/contenders.py` were correct
  on the dates they were read and should be re-checked before a new paid run.
- The code is tied to the one study meeting in places. The page title uses a
  fixed meeting title (`MEETING_TITLE` in `src/asr_transcription/config.py`),
  and the files in `config/` and `scoring/` (key terms, agenda, held-out terms)
  are for that meeting. Using another recording means replacing those files and
  that constant.
- `review-page` reads a `diff-vs-baseline.json` file from the run folder, and no
  command in this repository writes it. That command therefore cannot be
  reproduced from a fresh clone.
- There are no tagged releases. Only the latest commit on `main` is supported
  ([SECURITY.md](SECURITY.md)).

## Quick start (no keys needed)

```bash
git clone https://github.com/ByronWilliamsCPA/asr-transcription.git
cd asr-transcription
uv sync
uv run asr-transcription --help
uv run pytest
```

`uv sync` installs the package and the development tools. The tests make no
network calls and need no API keys. Each subcommand also accepts `--help`, for
example `uv run asr-transcription audit --help`.

## Reproducing the pipeline end to end

Run the commands from the repository root. Replace `path/to/meeting.mp3` with
your own recording. The `--smoke` steps use a five-minute clip and write to
`results/smoke`; the steps without it use the whole recording and write to
`results/full`.

```bash
uv run asr-transcription prep --source "path/to/meeting.mp3"
uv run asr-transcription run all --smoke
uv run asr-transcription build all --smoke
uv run asr-transcription run all
uv run asr-transcription build all
npm ci
uv run asr-transcription audit all
uv run asr-transcription report
```

| Step | What it does | Needs |
| --- | --- | --- |
| `prep` | Copies the source MP3, re-encodes it, finds silences and cuts it into chunks of about 10 minutes (set with `--target`, at least 60 seconds) plus a five-minute smoke clip. Writes `audio/`. | `ffmpeg`, `ffprobe` |
| `run` | Sends audio to each vendor and saves the raw responses under `results/<full or smoke>/<contender>/raw/`. Paid. | the vendor keys |
| `build` | Parses the raw responses, writes `normalized.json` and one `transcript.html` per contender. No network, free to repeat. | nothing |
| `audit` | Runs Lighthouse and axe-core on each `transcript.html` and writes the results to `audit/` in the contender folder. | `npm ci`, Node.js, Chrome or Chromium |
| `report` | Writes a generated report to `results/full/REPORT.md` (`results/smoke/REPORT.md` with `--smoke`). | nothing |

Notes:

- `run`, `build` and `audit` take a contender id or `all` as a required
  argument. `audit` with no argument fails with "the following arguments are
  required: contender".
- `audit` and `build` skip a contender that has no results yet, and `audit`
  exits with an error if nothing at all was audited.
- `run all` skips the native ElevenLabs contenders. Run one by name, for
  example `uv run asr-transcription run elevenlabs-scribe-v3-native`. Use
  `--force` to ignore cached raw responses.
- The `results/full/REPORT.md` that `report` writes is separate from the
  committed [REPORT.md](REPORT.md), which also contains the reviewer's scores
  and recommendation.

### Other commands

These work on results already on disk and make no vendor calls.

- `crosscheck` is the **cross-check**: it aligns the native ElevenLabs
  transcript with each Deepgram transcript word by word and reports where the
  two disagree, to size how much audio a reviewer would need to listen to under
  different rules ([ADR 0005](docs/adr/0005-two-vendor-cross-check-review-policy.md)).
  By default it needs the runs `elevenlabs-scribe-v3-native`,
  `deepgram-nova-3`, `deepgram-nova-3-book` and `elevenlabs-scribe-v2` under
  `results/full`; `--no-openrouter` leaves out the last one. It writes to
  `results/analysis/crosscheck`.
- `review-page` and `review-tally` write a blinded A/B review page for the
  passages that differ between two runs, and resolve the reviewer's exported
  answers against a key file. See the limitation above about `review-page`.
- `shape PATH` prints the key names and value types of a raw vendor response.

## Project layout

- `src/asr_transcription/`: the package. `cli.py` holds the subcommands,
  `vendors.py` the API calls, `contenders.py` the contender list,
  `normalize.py` the parsers, `render.py` the HTML pages, `audit.py` the
  accessibility checks, `report.py` the generated report.
- `tests/`: the pytest suite.
- `config/`: key-term lists, the meeting agenda and extra names for the
  cross-check.
- `scoring/`: the review rubric, held-out spot-check terms and
  `axe_audit.mjs`, the axe-core script that `audit` runs.
- `docs/adr/`: architecture decision records.
- `REPORT.md`: the written report for the study.
- `audio/`, `results/` and `sources/` are created or filled locally and are
  gitignored.
- `package.json`: the Node dependencies (axe-core, Lighthouse, puppeteer-core)
  used only by the `audit` command.

## For developers

Set up with `uv sync`, then run:

```bash
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run basedpyright src/
```

Install the git hooks with `pre-commit install`. The repository's
`.pre-commit-config.yaml` sets `default_install_hook_types`, so that one command
installs both the pre-commit hook and the commit-msg hook. The hooks run ruff,
bandit, detect-secrets, basedpyright, pydoclint, interrogate, commitizen (which
checks the commit message) and a check that rejects the em-dash character.

Conventions, in more detail in [CONTRIBUTING.md](CONTRIBUTING.md):

- Use [Conventional Commits](https://www.conventionalcommits.org/) for commit
  messages and pull request titles, and sign your commits (`git commit -S`).
- Never commit API keys, audio, board books, transcripts or vendor responses.
- Do not run `run` against a vendor from tests or CI, because it is a paid call.
- If a change alters behavior that an ADR describes, or makes a new decision,
  add or update an ADR and list it in [docs/adr/README.md](docs/adr/README.md).

[AGENTS.md](AGENTS.md) and [CLAUDE.md](CLAUDE.md) hold the same conventions for
AI coding agents working in this repository.

## Decisions and standards

- [docs/adr/](docs/adr/README.md): architecture decision records.
- [CONTRIBUTING.md](CONTRIBUTING.md): development setup and checks.
- [SECURITY.md](SECURITY.md): reporting a vulnerability, and how keys and data
  are handled.
- [CHANGELOG.md](CHANGELOG.md): notable changes.

## License

MIT. See [LICENSE](LICENSE). The repository follows the
[REUSE](https://reuse.software/) specification, with licensing declared in
[REUSE.toml](REUSE.toml).
