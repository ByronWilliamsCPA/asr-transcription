# Task 10 audit findings (accessibility of the rendered pages)

Scope: the four contenders that have results (whisper-1, gpt-transcribe, gpt-4o-transcribe-diarize,
deepgram-nova-3). gemini-3-5-flash and elevenlabs-scribe-v2 are blocked by OpenRouter billing (HTTP 402)
and have no transcript page, so they were not built or audited. `audit all` prints `skipped: no
transcript.html` for them and exits 0; the report lists them under "Contenders without results".

## Tool results (after the template fix, pages rebuilt and re-audited)

| Contender | Lighthouse accessibility | Lighthouse failed audits | axe violations | axe incomplete |
|---|---|---|---|---|
| whisper-1 | 100 | none | 0 | 0 |
| gpt-transcribe | 100 | none | 0 | 0 |
| gpt-4o-transcribe-diarize | 100 | none | 0 | 0 |
| deepgram-nova-3 | 100 | none | 0 | 0 |

The four summaries are identical, so nothing content-driven showed up. The longest unbroken token in any
page is 26 characters, and the CSS wraps long text anyway (`overflow-wrap: anywhere`).

The axe run uses the `wcag2a`, `wcag2aa`, `wcag21a`, `wcag21aa` tags only (`scoring/axe_audit.mjs`), so
best-practice rules such as `region` and `landmark-*` are not exercised by the tooling. They were checked
by reading the template instead (see "Template change").

## Contrast ratios (WCAG 2.1 SC 1.4.3 and 1.4.11)

Computed from the relative-luminance formula; every pair is on the `#ffffff` page background. The same
calculation now runs in `tests/test_render.py` against the CSS in `TEMPLATE`.

| Use | Colour | Ratio | Required | Result |
|---|---|---|---|---|
| Body text | #1a1a1a | 17.40:1 | 4.5:1 | pass |
| Timestamps and sound cues | #3d3d3d | 10.86:1 | 4.5:1 | pass |
| Links and skip link text | #0b4f9c | 8.04:1 | 4.5:1 | pass |
| Focus outline (3 px solid) | #0b4f9c | 8.04:1 | 3:1 | pass |
| Notice box border | #1a1a1a | 17.40:1 | 3:1 | pass |
| Section heading rule (decorative) | #767676 | 4.54:1 | 3:1 | pass |

## Other criteria, checked in `render.py` and the produced HTML

- Reflow (1.4.10): no fixed widths; `max-width: 46rem` with `margin: 0 auto`, `overflow-wrap: anywhere`, a
  viewport meta tag; the skip link is moved off screen with a negative `left`, which does not create a
  horizontal scrollbar. Reasoned from the CSS; no browser run beyond the audit tooling.
- Text spacing (1.4.12): unitless `line-height: 1.6` and no fixed heights; no clipping was seen in the CSS.
  Not tested in a browser (see "Not covered by automation").
- Page basics (3.1.1, 2.4.2, 1.3.1): `lang="en"`, a `<title>` naming the contender, exactly one `<h1>`,
  headings in order (h1, then h2 for Contents and each section), a skip link as the first focusable
  element targeting `<main id="main" tabindex="-1">`, `header`, `nav` (labelled), `main`, labelled
  `section` elements, and a `<time datetime>` on every turn. Counts per page: one h1 and one lang on all four.
- Focus (2.4.7): `:focus-visible` gives a 3 px outline with an offset; nothing is sticky or fixed, so focus
  should not be obscured. (SC 2.4.11 Focus Not Obscured is WCAG 2.2, informative only: the pilot targets 2.1 AA.)

## Template change

One change to `TEMPLATE` in `src/asr_pilot/render.py`: the "About this draft" `<aside>` moved out of
`<header>` to a top-level sibling after it. An `<aside>` inside `<header>` is a complementary landmark
nested in the banner landmark, which axe's best-practice rule `landmark-complementary-is-top-level` flags.
Not caught by Lighthouse or by the WCAG-tag axe run, found by reading the template. Tests added first and
seen failing: `test_complementary_notice_is_a_top_level_landmark`, and
`test_every_css_colour_meets_text_contrast_on_the_white_page_background` (pins the ratios above). The
`#ASSUME`/`#VERIFY` contrast tags were resolved and replaced by a comment stating the computed values.

## Report change

`build_report` now adds a "Contenders without results" section listing contenders without results, so a
partial run is visible in `REPORT.md` instead of the missing columns being silent. Each line says what the
disk shows: "not attempted" (no `raw/` directory); "attempted, no results" (an empty `raw/`); "run finished,
N raw parts on disk, transcript not built" (every expected part is saved and `summary.json` agrees, but
there is no `normalized.json`); or "run started" with a part count when the run is not confirmed finished.
The report does not claim why a run produced nothing, because the disk does not record it. Tests:
`test_report_distinguishes_attempted_from_never_attempted_contenders`,
`test_run_finished_but_not_built_is_not_described_as_a_failure`,
`test_part_files_without_a_matching_summary_are_reported_as_an_unfinished_run`,
`test_empty_raw_directory_is_attempted_with_no_results`,
`test_report_has_no_without_results_section_when_every_contender_ran`.

## Not covered by automation

"Lighthouse 100 and 0 axe violations" is not a compliance claim. It means the automated rules that exist
found nothing in these four pages; it says nothing about the criteria below, which need a human or a real
browser. No output of this pilot can be certified as WCAG 2.1 AA compliant.

- The axe run uses only the `wcag2a`, `wcag2aa`, `wcag21a` and `wcag21aa` tags. Best-practice rules such as
  `region` and `landmark-*` are not run. The `<aside>` move (see "Template change") was made from reading
  the markup and was not confirmed by a best-practice run.
- Transcript accuracy and equivalence (SC 1.2.1): whether the text presents the same information as the
  audio. Needs a human reader against the recording.
- Speaker identification and heading structure (SC 1.3.1): whether speakers are attributed correctly and
  whether the section headings reflect the real agenda. Tools only check that the markup is well formed.
- Heading and label quality (SC 2.4.6): whether headings and labels describe their topic or purpose.
- Language of parts (SC 3.1.2): not checked; the page declares `lang="en"` and any passage in another
  language is not marked up.
- Reflow (SC 1.4.10) and text spacing (SC 1.4.12): verified only by reading the CSS. Not tested in a real
  browser at 320 px width or with user-overridden text spacing.
- Screen-reader reading order and announcements: not tested with any screen reader.
- Keyboard focus appearance in a real browser: the outline is defined in CSS and its contrast computed, but
  focus order and visibility were not exercised by hand.
