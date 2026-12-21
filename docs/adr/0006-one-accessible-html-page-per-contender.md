# 0006. One accessible HTML page per contender

- Status: Accepted
- Date: 2026-12-21 (decided during the pilot, written 2026-12-21)

## Context

The pilot judges transcripts as drafts of an accessible alternative for audio.
Three things follow. The deliverable should be something a person can open and
use, not a JSON file. The pages should differ only because the transcripts differ,
so that layout does not colour the comparison. And the pages must themselves meet
the accessibility criteria they are meant to help satisfy.

## Decision

- Render each contender's normalized transcript to one self-contained HTML page,
  `results/<run>/transcript.html`, with one shared template and one shared set of
  merging and sectioning rules (`src/asr_transcription/render.py`). The page makes no
  network requests and needs no JavaScript.
- Accessibility properties the page must have, each tied to a WCAG 2.1 criterion
  and checked by `asr-transcription audit` (axe-core with the `wcag2a`, `wcag2aa`,
  `wcag21a` and `wcag21aa` tags, plus Lighthouse) or by tests:
  - `lang="en"` on the page (3.1.1) and a `<title>` that names the contender (2.4.2);
  - exactly one `<h1>`, and an `<h2>` per agenda section, in order (1.3.1, 2.4.6);
    where a part of the audio has no timestamps, it gets a plain "Part starting at"
    heading instead of an agenda title it might not belong under;
  - a skip link as the first focusable element, landmarks (`header`, labelled `nav`,
    `main`, labelled `section`, a top-level `aside`) and a `<time datetime>` on every
    turn (2.4.1, 1.3.1);
  - text and focus colours that meet contrast minimums (1.4.3 and 1.4.11), enforced
    by `tests/test_render.py`;
  - no fixed widths, wrapping of long tokens, and a viewport tag (1.4.10);
  - a visible notice, "About this draft", stating that the text is machine-generated
    and has not been reviewed by a person.
- All transcript text goes through template autoescaping, because transcripts are
  untrusted data.
- A second page type, the blinded review page (`src/asr_transcription/review.py`), collects a
  person's judgment on the passages that differ between two runs. It shows two
  versions as A and B in a seeded, balanced order that is recorded only in a separate
  key file, never shows speaker labels or agenda titles (both can give a run away),
  marks changed words by more than colour, uses native radio buttons in a `fieldset`
  with a `legend`, and saves answers only in the browser until the reviewer downloads
  them. It sets a Content-Security-Policy that allows no external origin. It limits
  accidental unblinding; it cannot prevent deliberate unblinding.

## Consequences

- Because every page uses one template, the automated audit scores all six pages the
  same. It checks the delivery side only and does not separate the contenders; the
  contenders are separated by the reviewer scores (ADR 0001).
- Automated checks do not cover everything: reading order with a screen reader,
  reflow at 320 px, user text-spacing overrides, language of parts (3.1.2) and the
  accuracy of the words (SC 1.2.1) all need a person or a real browser. A passing
  audit is not a compliance claim.

#ASSUME: reflow and text spacing hold because the CSS has no fixed widths or heights.
#VERIFY: open a page at 320 px width and with user-overridden text spacing in a real
browser, and read it with a screen reader.

Supporting evidence from the pilot is in the repository history (commits that
touched `docs/superpowers/notes/`), not in the current tree.
