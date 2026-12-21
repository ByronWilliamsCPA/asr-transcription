# 0005. Two-vendor cross-check as a review-prioritisation policy

- Status: Accepted
- Date: 2026-12-21 (decided during the pilot, written 2026-12-21)

## Context

A person has to review any transcript that is to be published as an accessible
alternative, and listening to two hours of audio is slow. With no ground truth
(ADR 0001), the harness cannot say which words are wrong. It can say where two
independent services disagree, and how confident each was about its own words.
The question is how much audio a reviewer would need to listen to under different
rules that use that information.

## Decision

`asr-transcription crosscheck` (`src/asr_transcription/crosscheck.py`) works offline on results
already on disk and makes no vendor calls. It uses two vendors, ElevenLabs (the
native run) and Deepgram:

1. Normalise both transcripts to comparison tokens (case, punctuation, numbers,
   contractions and fillers).
2. Align them word by word into positions, and classify each position as agree or
   disagree, and as high or low confidence. A position is high when every side that
   has a word there is at or above its cutoff.
3. Turn the positions that a rule flags into review windows (3 positions of context on
   each side, windows merged when the gap is at most 2.0 seconds) and report the
   seconds a reviewer would cover, with listening time at 1.5x playback.

The module sizes several rules (P1 to P5, plus P2b): everything that is not
"agree and high"; disagreement with low confidence; any disagreement; any
low-confidence word; and where the two services' own low-confidence sets differ. P2b
is P2 with every one-sided position (a word one service has and the other lacks)
counted as low confidence. A "term watch" adds positions near a listed name.

Decisions about what the cross-check does not claim:

- **The cutoff is deliberately left open.** The module reports four cutoffs (0.80,
  0.90, 0.95, 0.99) and a matched-cutoff variant, and picks none. Confidence is
  uncalibrated and differs in scale between vendors, so the right cutoff has to be
  tuned from human labels on a reviewed sample.
- **Term watch is matcher-based and its recall is unmeasured.** Its candidates and
  its flags come from the same matcher, so a "catch rate" would only show the matcher
  agreeing with itself. Only the extra review seconds it costs are meaningful. The
  small twin list (words such as "safe" for SAIF) was read off confusions in this one
  meeting, so any catch rate it earns is in-sample.
- **Agreement is not correctness.** A word that both services get wrong with high
  confidence is not flagged by any agreement-based rule. The pilot's own example is
  the name SAIF (the subject of an agenda item, "SAIF Annual Review"): Deepgram wrote it as "SAFE"
  consistently (`REPORT.md`, Reviewer scores). If a second service makes the same
  mistake, agreement and confidence both say the word is fine. The twin list
  (`DEFAULT_TWINS` in `crosscheck.py`, which pairs "safe" with SAIF) lets the term
  watch flag such words regardless of agreement, but it was read off this one
  meeting and does not generalise.
- The output says it is not an error rate and never says which vendor is right.

## Consequences

- The policies size a review; they do not certify a transcript (ADR 0001).
- A human-labelled sample of the audit sample the module writes is the missing step
  that would turn the sizes into recall and precision figures.

#ASSUME: ElevenLabs and Deepgram make mostly independent errors, so agreement is a
useful signal.
#VERIFY: a human-labelled sample of the aligned positions, including positions where
both agree.

Supporting evidence from the pilot is in the repository history (commits that
touched `docs/superpowers/notes/`), not in the current tree.
