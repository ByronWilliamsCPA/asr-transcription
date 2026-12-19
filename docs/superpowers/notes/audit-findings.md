# Task 10 audit findings (accessibility of the rendered pages)

Scope: the four contenders that have results (whisper-1, gpt-transcribe, gpt-4o-transcribe-diarize,
deepgram-nova-3). gemini-3-5-flash and elevenlabs-scribe-v2 are blocked by OpenRouter billing (HTTP 402)
and have no transcript page, so they were not built or audited. `audit all` prints `skipped: no
transcript.html` for them and exits 0; the report lists them under "Contenders not run".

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
- Text spacing (1.4.12): unitless `line-height: 1.6`, no fixed heights, so no clipping.
- Page basics (3.1.1, 2.4.2, 1.3.1): `lang="en"`, a `<title>` naming the contender, exactly one `<h1>`,
  headings in order (h1, then h2 for Contents and each section), a skip link as the first focusable
  element targeting `<main id="main" tabindex="-1">`, `header`, `nav` (labelled), `main`, labelled
  `section` elements, and a `<time datetime>` on every turn. Counts per page: one h1 and one lang on all four.
- Focus (2.4.7, 2.4.11): `:focus-visible` gives a 3 px outline with an offset; nothing is sticky or fixed,
  so focus cannot be obscured.

## Template change

One change to `TEMPLATE` in `src/asr_pilot/render.py`: the "About this draft" `<aside>` moved out of
`<header>` to a top-level sibling after it. An `<aside>` inside `<header>` is a complementary landmark
nested in the banner landmark, which axe's best-practice rule `landmark-complementary-is-top-level` flags.
Not caught by Lighthouse or by the WCAG-tag axe run, found by reading the template. Tests added first and
seen failing: `test_complementary_notice_is_a_top_level_landmark`, and
`test_every_css_colour_meets_text_contrast_on_the_white_page_background` (pins the ratios above). The
`#ASSUME`/`#VERIFY` contrast tags were resolved and replaced by a comment stating the computed values.

## Report change

`build_report` now adds a "Contenders not run" section listing contenders without results, so a partial
run is visible in `REPORT.md` instead of the missing columns being silent. Tests:
`test_report_lists_contenders_without_results_as_not_run`,
`test_report_has_no_not_run_section_when_every_contender_ran`.
