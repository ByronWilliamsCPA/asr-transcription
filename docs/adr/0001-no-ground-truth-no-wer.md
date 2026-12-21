# 0001. No ground truth and no word error rate

- Status: Accepted
- Date: 2026-12-21 (decided during the pilot, written 2026-12-21)

## Context

The pilot compares speech-to-text services on one public recording, the Oregon
Investment Council regular meeting of 21 October 2026 (about two hours). The goal
is to judge how good a starting draft each service produces for an accessible
transcript aimed at WCAG 2.1 AA.

No human-checked reference transcript exists for this recording. The published
minutes are not verbatim, so they can serve as an answer key for names and
decisions only. Producing a verbatim reference by hand was outside the scope of
the pilot.

## Decision

- Report no word error rate (WER) and no accuracy percentage.
- Compare the transcripts qualitatively, side by side. A reviewer scores each
  contender from 1 to 5 on completeness, speaker identification, names and
  jargon, sound cues and readability, using the anchors in `scoring/rubric.md`.
  Names are checked against the published minutes and agenda, and ordinary words
  against the other transcripts. Nothing is checked against the audio.
- Measure the delivery side (the generated HTML page) with automated tools
  (axe-core and Lighthouse) and a manual SC 1.2.1 and technique G158 checklist.
- State in the report that no output can be certified WCAG 2.1 AA without
  human-verified ground truth. SC 1.2.1 asks for an alternative that presents
  equivalent information, and an unreviewed machine transcript cannot promise that.
  The contenders are ranked only as starting drafts for a human review pass.

WCAG sets no accuracy threshold for transcripts. Audio-only prerecorded content
falls under SC 1.2.1, which is Level A and therefore also required at AA. The
W3C guidance and technique G158 describe speaker identification and significant
non-speech sounds as part of a good transcript; the pilot treats those as quality
criteria, not as pass or fail tests.

## Consequences

- Rankings are provisional. They say which draft looks like the best place for a
  reviewer to start, not which service is accurate.
- A score of "Lighthouse 100, 0 axe violations" describes the page markup only. It
  is not a compliance claim and does not touch transcript accuracy.
- Findings that compare two runs (for example, a key-term list against a baseline)
  report differences between two machine transcripts. A difference is not
  evidence of an error or a fix until a person has judged it.
- Later work (see ADR 0005 and the blinded review page in ADR 0006) exists to
  collect the human judgments this decision deliberately leaves out.

#ASSUME: reading the transcripts against the minutes and agenda is enough to rank
six services as starting drafts.
#VERIFY: a human-corrected reference for part of the recording would test whether
the ranking holds.

Supporting evidence from the pilot is in the repository history (commits that
touched `docs/superpowers/notes/`), not in the current tree.
