# Architecture decision records

Decisions made during the ASR transcription pilot, written once the pilot's
conclusions were settled. Each record states the context, the decision and its
consequences. The pilot's results are in `REPORT.md` at the repository root.

- [0001](0001-no-ground-truth-no-wer.md): No ground truth and no word error rate; qualitative review plus a WCAG checklist.
- [0002](0002-native-apis-for-headline-contenders.md): Native OpenAI and Deepgram APIs for the headline contenders; OpenRouter only for the extras.
- [0003](0003-save-raw-responses-parse-at-build.md): Save the raw vendor response and parse at build time.
- [0004](0004-single-attempt-native-elevenlabs-calls.md): Native ElevenLabs calls are single-attempt: never chunked, never retried.
- [0005](0005-two-vendor-cross-check-review-policy.md): Two-vendor cross-check as a review-prioritisation policy.
- [0006](0006-one-accessible-html-page-per-contender.md): One accessible HTML page per contender, and a blinded review page.
