# Deepgram book-terms run-to-run noise: re-run findings (2026-12-19)

Status: findings only. There is no ground truth for this meeting. Nothing here says either run is more accurate, and a change is a difference between two machine transcripts, not a fix or an error.

Source: `.superpowers/sdd/noise-rerun-report.md` (the full tables, including the 65-passage classification and all term counts). This note keeps the conclusions and their limits.

## Question

`bookterms-comparison.md` compared the baseline (`deepgram-nova-3`, 7 key terms) with the book run (`deepgram-nova-3-book`, 69 key terms) and found 65 changed passages, 49 involving a listed term and 16 not. It could not say whether the 16 were an effect of the key-term list or ordinary run-to-run variation, because each condition had been run once, on different days. This re-run repeats the book condition to measure that.

## What was run

- One paid full re-run of `deepgram-nova-3-book` (`run --force`), same audio (`audio/work.mp3`, 7224.372 s), same 69 hint terms (`hints_sha256` identical in both sidecars), same model version `2026-12-10.24791`, about 5 hours after the first book run.
- Labels: base = frozen `results/baseline/deepgram-nova-3`; run1 = the original book run, kept as `results/baseline/deepgram-nova-3-book-run1`; run2 = the re-run, kept as `results/baseline/deepgram-nova-3-book-run2`. Both copies are read-only and have sha256 manifests.
- Method: lowercase alphanumeric tokens from each Deepgram `punctuated_word`, aligned with `difflib.SequenceMatcher(autojunk=False)`. The method reproduces the frozen `diff-vs-baseline.json` of run1 exactly (65 passages, same kinds and token ranges).

## Findings

1. **Text is deterministic for this input and hint set.** run1 and run2 both have 17,860 words, and the `word` field is equal at every position: 0 changed, 0 inserted, 0 deleted words, 0 text passages. Only 2 of 17,860 words differ in punctuation (a trailing comma dropped at 00:21:58, a comma against a period at 01:55:13).
2. **All 65 changed passages reproduce.** Of the 65 base-versus-run1 passages, run2 equals run1 in all 65: 49 of 49 that involve a listed term and 16 of 16 collateral ones. None reverts to the baseline text and none differs from both. Term counts for the 21 spot terms, the 69 book terms and the 5 unboosted control terms are identical in run1 and run2.
3. **So the 16 collateral changes are very likely an effect of the key-term list on this model version, not run-to-run noise.** They reproduced in a repeat of the book condition, and the text was deterministic there (0 of 17,860 words differ). That attribution assumes the baseline call is as repeatable as the book call, which was not tested: the baseline was run once and not repeated. Examples: `Cain` to `Kane`, `Renee` to `Raneen`, `Luis` to `Louise`, `NFI Odyssey` to `NFI-ODCEY`. This says they are very likely caused by the list. It does not say they are right or wrong; that is still unverified.
4. **Timings shift slightly.** 110 words have a start or end time difference. Almost all start shifts are 0.08 s steps (56 words), 53 words differ only in end time, and the largest start shift is 0.16 s (1 word). 1,146 words have a confidence difference, with a mean absolute difference of 0.0002; 4 words differ by more than 0.05, the largest being 0.49 on `with` at 00:21:59.
5. **Speaker ids are the unstable part.** 2,639 of 17,860 words (14.8 percent) carry a different speaker id in run2, in 25 time spans. Only labels 3 and 4 are involved (27 turns from 3 to 4 and 2 turns from 4 to 3, of 145 turns). The turn boundaries are identical in both runs and the other 15 speaker ids match word for word. It is a partial label swap between two clusters, not a global rename and not a change of who speaks when. The text is identical. Recomputed from the two raw files (`results/baseline/deepgram-nova-3-book-run1/raw/part-000.json` and `-run2`): all 837 words labelled 4 in run1 are 3 in run2, and 1,802 of the 1,816 words labelled 3 are 4 in run2, so after exchanging the two labels only 14 words differ (a 6.6-second stretch from 00:04:29 that is label 3 in both runs). This was measured on the key-term variant `deepgram-nova-3-book`, not on the scored `deepgram-nova-3` run.
6. **Raw payloads are not byte-identical** even after ignoring `request_id`, `created` and utterance ids, because of the timing, confidence and speaker differences above. Utterance counts differ (1,725 against 1,730), which comes from diarization, not from text.

## What this means for the transcript pages

- Wording of the Deepgram contenders can be treated as repeatable for a given audio file, model version and hint list.
- Speaker labels cannot. If a transcript page maps speaker ids to names, the mapping for labels 3 and 4 must not be assumed to carry over from one run to another.

## Caveats

- A single re-run. Two runs agreeing says the output is stable here; it does not bound how often it would differ over many runs.
- Same audio, parameters and model version, a few hours apart. Nothing is learned about drift across model versions or days.
- The spot terms are in-sample: the list was built partly from the same meeting's context, so counts for them are not independent evidence.
- This repeated the book condition, not the baseline call. The baseline is therefore still a single run.
- No claim of improved accuracy is made. Without human-verified ground truth, a reproducible change is only a reproducible difference.
- `build` does not regenerate `diff-vs-baseline.json`, so the copy in the run2 folder is run1's file, not a run2 diff.
- The live folder `results/full/deepgram-nova-3-book` was restored to run1 after the re-run (`diff -r` against run1 empty, 7 of 7 checksums OK); `results/full/deepgram-nova-3` was verified 9 of 9 before and after.

## Cost

One paid call: wall 21.0 s (run1: 16.18 s), estimated cost USD 0.6743, `reported_cost_usd` null.
