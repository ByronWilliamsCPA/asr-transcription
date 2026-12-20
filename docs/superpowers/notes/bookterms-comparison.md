# Key-term boost comparison: deepgram-nova-3 baseline vs deepgram-nova-3-book

Status: findings only. There is no ground truth for this meeting, so nothing here says the book run is more accurate. A change is a difference between two machine transcripts, not a fix or an error. Human review of the changed passages decides.

## What was compared

- Baseline: `results/baseline/deepgram-nova-3/` (read only, sha256 manifest verified before and after the paid call). Raw Deepgram response `raw/part-000.json`, 7 key terms sent.
- Book run: `results/full/deepgram-nova-3-book/` (one full pass over `audio/work.mp3`, 7224.372 s). Same vendor, model `nova-3`, parameters and audio (same input sha256 `7eb4e924...` in both response metadata, same model version `2026-12-10.24791`). Only the key terms differ: 69 terms from `config/keyterms_book.txt` (commit e53e772). The sidecar records `hints_sha256` 5d3c8504....
- Run facts: 1 attempt, accepted, wall 16.18 s, estimated cost USD 0.6743 (baseline: 17.2 s, 0.6743).
- Method: word-level alignment (`difflib.SequenceMatcher`, no junk heuristic) of the raw Deepgram words, split into lowercase alphanumeric tokens, so punctuation and case are ignored and every token keeps its Deepgram start time and speaker id. Changed regions separated by at most one equal token would be merged into one passage; in this data no merge was needed, so passage count equals changed-region count. Term counts are whole-token, case-insensitive sequence matches (so `Wilson-Body` matches `wilson body`); a surname term also counts occurrences inside a listed full name, so those counts overlap.
- Analysis script: throwaway, kept outside the repo. Machine-readable passages: `results/full/deepgram-nova-3-book/diff-vs-baseline.json` (gitignored).

## Headline

- 65 changed passages out of 18373 baseline tokens; 18309 tokens aligned unchanged (99.65 percent). 64 baseline tokens and 67 book tokens sit inside changed passages.
- 49 passages overlap an occurrence of a listed term (either side). 16 do not. Tally convention: insertions are counted separately from listed-term passages. An insertion counts as term-involving only if the inserted token is itself a listed term (passage 8, `Lobdell`); it is not counted as touching an adjacent listed term. That gives 49 term-involving and 16 collateral. A stricter reading that counts the insertion `pub...` (passage 26), which sits directly before the unchanged `Private equity`, as touching `private equity` gives 50 and 15. Of those 16: 9 touch a rare token of a listed multiword name (Kane, Raneen, Elmer, Louise, spoken without the full name), 2 are a near miss of a listed term (`NFI Odyssey` to `NFI-ODCEY`), and 5 are unrelated to any listed term.
- Reading by plain judgment (no ground truth): 42 of the 49 term passages replace a phonetically similar baseline word with the listed spelling (`SAFE` to `SAIF`, `Alborn` to `Albourne`, `IMV` to `INV`); 4 are ambiguous; 3 look wrong on reading the text (no audio or ground truth checked; two lost `OPERF`, one `SEIU` to `SAIF`).
- Control terms (not boosted): all five identical, baseline vs book (see section e).
- Same text length: 17860 Deepgram words in both runs, same duration covered, 17 speakers in both.

## a. Totals

| | Baseline | Book run |
|---|---|---|
| Deepgram words | 17860 | 17860 |
| Alphanumeric tokens | 18373 | 18376 |
| First word start, last word end (s) | 0.80, 7223.88 | 0.80, 7223.88 |
| Speakers (distinct diarization ids) | 17 | 17 |
| Speaker changes between consecutive words | 145 | 144 |
| Normalized segments (`build` output) | 1727 | 1725 |

Aligned changed passages: **65** (60 replacements, 4 insertions, 1 deletion). Separately, 44 aligned words differ only in punctuation or case; these are ignored everywhere else in this note.

## b. Counts for each of the 69 boosted terms

Occurrences of each term in the baseline and in the book run. A change is marked with `*`.

| Term | Baseline | Book | |
|---|---|---|---|
| HFRI | 1 | 1 |  |
| Alline Akintore | 0 | 0 |  |
| Pia Wilson-Body | 0 | 0 |  |
| Elmer Huh | 0 | 0 |  |
| Kevin Olineck | 0 | 0 |  |
| Scott Wickizer | 0 | 2 | * |
| Albourne | 0 | 5 | * |
| Ryan Lobdell | 2 | 3 | * |
| Justin Deierling | 0 | 2 | * |
| Raneen Jalajel | 0 | 1 | * |
| Akintore | 0 | 2 | * |
| Wilson-Body | 0 | 0 |  |
| Olineck | 0 | 0 |  |
| Wickizer | 0 | 2 | * |
| Lobdell | 2 | 3 | * |
| Deierling | 0 | 2 | * |
| Jalajel | 0 | 1 | * |
| Diversifying Strategies | 7 | 9 | * |
| Aon | 5 | 5 |  |
| OPERF | 32 | 30 | * |
| SAIF | 0 | 22 | * |
| PERS | 6 | 7 | * |
| ACWI | 1 | 2 | * |
| ODCE | 0 | 0 |  |
| Elizabeth Steiner | 0 | 0 |  |
| Equity Long Short | 7 | 7 |  |
| NCREIF | 0 | 1 | * |
| Rex Kim | 0 | 0 |  |
| Tim Kane | 0 | 2 | * |
| Burgiss | 0 | 1 | * |
| Jamie McCreary | 0 | 1 | * |
| Steiner | 2 | 2 |  |
| McCreary | 0 | 1 | * |
| Diversifying Strategies Portfolio | 1 | 2 | * |
| Alternative Risk Premia | 0 | 0 |  |
| Opportunity Portfolio | 0 | 0 |  |
| Oregon Investment Council | 2 | 2 |  |
| Tim Miller | 0 | 0 |  |
| Louise Howard | 1 | 1 |  |
| Brandon Patterson | 1 | 1 |  |
| Stephen Kennedy | 0 | 0 |  |
| basis points | 7 | 7 |  |
| Russell 3000 | 0 | 0 |  |
| asset allocation | 8 | 8 |  |
| private equity | 42 | 42 |  |
| Discretionary Macro | 1 | 1 |  |
| Bloomberg Aggregate | 3 | 3 |  |
| Oregon State Treasury | 0 | 0 |  |
| State Accident Insurance Fund | 1 | 1 |  |
| Systematic Macro | 0 | 0 |  |
| Oregon Public Employees Retirement Fund | 0 | 0 |  |
| Meketa | 0 | 0 |  |
| Mika Malone | 0 | 0 |  |
| Aksia | 0 | 0 |  |
| ACWI IMI | 0 | 0 |  |
| NFI-ODCE | 0 | 0 |  |
| Ashley Woeste | 0 | 0 |  |
| Colin Bebee | 0 | 0 |  |
| Paola Nealon | 0 | 0 |  |
| Tad Fergusson | 0 | 0 |  |
| Philip Larrieu | 0 | 0 |  |
| EAFE | 0 | 0 |  |
| CSF | 0 | 0 |  |
| INV | 0 | 3 | * |
| Bebee | 0 | 0 |  |
| Nealon | 0 | 0 |  |
| Woeste | 0 | 0 |  |
| Fergusson | 0 | 0 |  |
| Larrieu | 0 | 0 |  |

Terms whose count changed: 22 of 69. 13 terms are present in both runs with identical counts; 34 terms occur in neither run (most are the standing terms from other meetings, or names this audio never says, which cannot show a gain). Nothing in the 'neither' group was inserted.

Counts that went down: `OPERF` 32 to 30. See passages 20 and 62 below.

## c. Insertion probe

Every term that is absent from the baseline but present in the book run, plus every term whose count rose by 3 or more (`Albourne`, `SAIF` and `INV`, all also zero in the baseline). Context is at most 12 words from the book run; the baseline reading at the same place follows. Judgments are by reading the two texts and, where relevant, the board book vocabulary, not by listening.

### Scott Wickizer: baseline 0, book 2

Judgment: likely real: baseline `Wickeiser`/`Wickeser`, both introductions of the same speaker.

| Time | Book (at most 12 words) | Baseline at the same place |
|---|---|---|
| 00:01:51 | directly to my right, and Scott Wickizer, two down on my right. | my right, and Scott Wickeiser, two down on |
| 00:18:18 | for the record, I am Scott Wickizer, investment officer for DSP. Turning | record, I am Scott Wickeser, investment officer for |

### Albourne: baseline 0, book 5

Judgment: likely real: baseline `Alborn`/`Allborn`/`Alborne`/`Auburn`, all in consultant context ('Albourne consulting team', 'speak with ... every two weeks').

| Time | Book (at most 12 words) | Baseline at the same place |
|---|---|---|
| 00:02:01 | two familiar faces from our Albourne consulting team, Steve Kennedy and | faces from our Alborn consulting team, Steve |
| 00:23:21 | to Steve and Justin from Albourne, to discuss the market environment | and Justin from Allborn, to discuss the |
| 00:26:46 | Deierling, portfolio analyst with with Albourne. So this slide is showing | analyst with with Allborn. So this slide |
| 00:34:22 | thank you, and thank you, Albourne. Tim, at the start of | and thank you, Alborne. Tim, at the |
| 00:36:18 | have, and we speak with Albourne every two weeks on topics | we speak with Auburn every two weeks |

### Justin Deierling: baseline 0, book 2

Judgment: likely real: baseline `Deerling`/`Dearling` at self-introduction.

| Time | Book (at most 12 words) | Baseline at the same place |
|---|---|---|
| 00:02:04 | consulting team, Steve Kennedy and Justin Deierling. So thank you for making | Steve Kennedy and Justin Deerling. So thank you |
| 00:26:44 | For the record, I'm Justin Deierling, portfolio analyst with with Albourne. | record, I'm Justin Dearling, portfolio analyst with |

### Raneen Jalajel: baseline 0, book 1

Judgment: likely real: baseline `Renee Jalejel`, self-introduction 'partner at Aon'.

| Time | Book (at most 12 words) | Baseline at the same place |
|---|---|---|
| 00:52:20 | morning. So, for the record, Raneen Jalajel, partner at Aon. Accompanying me | for the record, Renee Jalejel, partner at Aon. |

### Akintore: baseline 0, book 2

Judgment: likely real: baseline `Akankari`/`Akintor`, addressing the chair.

| Time | Book (at most 12 words) | Baseline at the same place |
|---|---|---|
| 00:01:18 | review. Alright. Good morning, chair Akintore and council members. For the | Good morning, chair Akankari and council members. |
| 01:57:50 | That's all. Thank you. Chair Akintore, Treasurer Steiner, members of the | Thank you. Chair Akintor, Treasurer Steiner, members |

### Wickizer: baseline 0, book 2

Judgment: likely real (same two occurrences as the full name).

| Time | Book (at most 12 words) | Baseline at the same place |
|---|---|---|
| 00:01:51 | to my right, and Scott Wickizer, two down on my right. | right, and Scott Wickeiser, two down on |
| 00:18:19 | the record, I am Scott Wickizer, investment officer for DSP. Turning | I am Scott Wickeser, investment officer for |

### Deierling: baseline 0, book 2

Judgment: likely real (same two occurrences).

| Time | Book (at most 12 words) | Baseline at the same place |
|---|---|---|
| 00:02:04 | team, Steve Kennedy and Justin Deierling. So thank you for making | Kennedy and Justin Deerling. So thank you |
| 00:26:44 | the record, I'm Justin Deierling, portfolio analyst with with Albourne. | I'm Justin Dearling, portfolio analyst with |

### Jalajel: baseline 0, book 1

Judgment: likely real (same occurrence).

| Time | Book (at most 12 words) | Baseline at the same place |
|---|---|---|
| 00:52:21 | So, for the record, Raneen Jalajel, partner at Aon. Accompanying me | for the record, Renee Jalejel, partner at Aon. |

### SAIF: baseline 0, book 22

Judgment: 20 of 22 replace a baseline `SAFE` (same sound, SAIF annual review context): likely real. Passage 60 (`safe stability` to `SAIF's ability`) is ambiguous. Passage 64 looks wrong on reading the text (no audio or ground truth checked): `SEIU Local five zero ...` became `SAIF Local five zero ...` (a union local; SEIU is the likelier word).

| Time | Book (at most 12 words) | Baseline at the same place |
|---|---|---|
| 01:32:30 | for today, which is the SAIF annual review with Louise and | which is the SAFE annual review with |
| 01:32:48 | today, commonly referred to as SAIF. As always, this is your | referred to as SAFE. As always, this |
| 01:33:00 | from us in regards to SAIF, so definitely ask questions as | in regards to SAFE, so definitely ask |
| 01:33:08 | ask questions as needed. So SAIF is Oregon's not for | as needed. So SAFE is Oregon's |
| 01:33:29 | It's operationally controlled by the SAIF Corporation with additional oversight from | controlled by the SAFE Corporation with additional |
| 01:34:06 | we work really closely with SAIF in regards to the management | really closely with SAFE in regards to |
| 01:34:34 | to meet their needs. For SAIF, we evaluate the investment opportunities | their needs. For SAFE, we evaluate the |
| 01:35:02 | in the asset allocation for SAIF. You'll notice that 80% | asset allocation for SAFE. You'll notice |
| 01:36:10 | a deliberate balance between meeting SAIF's financial obligations, managing their | balance between meeting SAFE's financial obligations, |
| 01:37:34 | we work so closely with SAIF and the manager of this | so closely with SAFE and the manager |
| 01:38:34 | as of June 30, the SAIF portfolio generated 2.7 a | June 30, the SAFE portfolio generated 2.7 |
| 01:39:46 | of this... Of of the SAIF portfolio in June 1995, it's | Of of the SAFE portfolio in June |
| | (10 more, see the JSON) | |

### NCREIF: baseline 0, book 1

Judgment: likely real: baseline `Nacreave Fund Index` for the NCREIF fund index (NFI = NCREIF Fund Index).

| Time | Book (at most 12 words) | Baseline at the same place |
|---|---|---|
| 01:15:19 | NFI-ODCEY stands for the NCREIF fund index open and diversified | stands for the Nacreave Fund Index open |

### Tim Kane: baseline 0, book 2

Judgment: likely real: baseline `team Kane`, `Tim Kain`; the surname alone also changed twice (`Mr. Cain` to `Mr. Kane`), see section d.

| Time | Book (at most 12 words) | Baseline at the same place |
|---|---|---|
| 00:01:10 | I'd like to invite Tim Kane with the diversifying strategies to | like to invite team Kane with the diversifying |
| 00:01:28 | Alright. For for the record, Tim Kane, senior investment officer for the | for the record, Tim Kain, senior investment officer |

### Burgiss: baseline 0, book 1

Judgment: likely real: baseline `Burgess` in 'benchmarks through the ... like private equity'.

| Time | Book (at most 12 words) | Baseline at the same place |
|---|---|---|
| 01:21:59 | peer universe benchmarks through the Burgiss, like private equity, for example. | benchmarks through the Burgess, like private equity, |

### Jamie McCreary: baseline 0, book 1

Judgment: likely real: baseline `Jamie McCreery`, self-introduction.

| Time | Book (at most 12 words) | Baseline at the same place |
|---|---|---|
| 01:32:37 | council members. For the record, Jamie McCreary, service model program manager, and | For the record, Jamie McCreery, service model program |

### McCreary: baseline 0, book 1

Judgment: likely real (same occurrence).

| Time | Book (at most 12 words) | Baseline at the same place |
|---|---|---|
| 01:32:37 | members. For the record, Jamie McCreary, service model program manager, and | the record, Jamie McCreery, service model program |

### INV: baseline 0, book 3

Judgment: likely real: policy numbers `INV 1203`, `INV 1204`, `INV 1001`; baseline `IMV`, `IMV`, `INB`.

| Time | Book (at most 12 words) | Baseline at the same place |
|---|---|---|
| 00:04:59 | they relate to DSP from INV 12 o three and INV | to DSP from IMV 12 o three |
| 00:05:01 | INV 12 o three and INV 12 o four. These investment | o three and IMV 12 o four. |
| 01:33:48 | and that is reflected in INV one zero zero one, the | is reflected in INB one zero zero |

Terms present in both runs whose count rose by 1 or 2 (not zero in the baseline, so outside the strict probe):

- `Lobdell` and `Ryan Lobdell`, 2 to 3 (passage 8, 00:06:24): the book run adds the word `Lobdell` ('over to Ryan Lobdell to take us'). This is a word the baseline does not have. In the baseline, `Ryan` is one word spanning 383.50 to 385.02 s (about 1.5 s, overlapping the next word, `to`, which starts at 384.81 s). The book run's `Lobdell` is at 384.165 to 384.805 s, inside that stretch, which fits a word the baseline missed. Likely real, but it is an added word.
- `Diversifying Strategies`, 7 to 9 (passages 9 and 16, 00:06:35 and 00:27:15): `Diverse Bank Strategies` to `Diversifying Strategies` is likely real. Passage 16 changes `the diversified strategies portfolio` to `the Diversifying Strategies portfolio`: both read as English, so this one is ambiguous.
- `PERS`, 6 to 7 (passage 34, 01:30:27): `BRRS board` to `PERS board`, likely real.
- `ACWI`, 1 to 2 (passage 29, 01:15:03): `MSCI equity` to `MSCI ACWI`, ambiguous (the sentence compares a public equity benchmark with MSCI something); listening needed.

## d. Changed passages that overlap no exact listed-term occurrence

16 passages. All are one token on each side (or a one-token insertion), so there are fewer than the 25 examples requested; all 16 are shown rather than a sample. Text is the changed words plus three words of context each side (at most 25 words each).

| Id | Time | Kind | Baseline | Book | Relation to the list |
|---|---|---|---|---|---|
| 10 | 00:07:33 | replace | security selection skill, or market timing skill | security selection skill, where market timing skill | unrelated to any listed term |
| 11 | 00:12:17 | replace | of me, Mr. Cain, my lack of | of me, Mr. Kane, my lack of | name token of a listed full name |
| 19 | 00:39:00 | insert | Thank you, Caspar Miller, for for | Thank you, Caspar or Miller, for for | unrelated to any listed term |
| 21 | 00:47:00 | replace | you said, Mr. Cain, where you're | you said, Mr. Kane, where you're | name token of a listed full name |
| 22 | 00:52:08 | replace | I wanna thank Ronen and Brandon from | I wanna thank Raneen and Brandon from | name token of a listed full name |
| 24 | 00:53:50 | insert | strategies team where asked, well, what's | Strategies team where it asked, well, what's | unrelated to any listed term |
| 25 | 00:55:15 | replace | benchmarks. Council member Ulmer might have seen | benchmarks. Council member Elmer might have seen | name token of a listed full name |
| 26 | 01:06:43 | insert | we expect from private equity? And | we expect from pub... Private equity? And | unrelated to any listed term |
| 27 | 01:07:32 | replace | over. Thank you, Renee. So for the | over... Thank you, Raneen. So for the | name token of a listed full name |
| 28 | 01:10:22 | replace | equity. And as Renee noted, the current | equity. And as Raneen noted, the current | name token of a listed full name |
| 30 | 01:15:13 | replace | is the NFI Odyssey plus 50 basis | is the NFI-ODCEY plus 50 basis | near miss of listed NFI-ODCE |
| 31 | 01:15:18 | replace | points. The NFI Odyssey stands for the | points. The NFI-ODCEY stands for the | near miss of listed NFI-ODCE |
| 36 | 01:32:32 | replace | annual review with Luis and Jamie. Thank | annual review with Louise and Jamie. Thank | name token of a listed full name |
| 38 | 01:32:41 | replace | I'm joined by Luis, and we're | I'm joined by Louise, and we're | name token of a listed full name |
| 54 | 01:41:56 | replace | comp rates low. Yep. And Yeah. Please | comp rates low. Yeah. And Yeah. Please | unrelated to any listed term |
| 61 | 01:53:13 | replace | Brandon and and Runeen have said. Yeah. | Brandon and and Raneen have said. Yeah. | name token of a listed full name |

Reading: the 9 name-token changes (`Cain` to `Kane` twice, `Renee`/`Ronen`/`Runeen` to `Raneen` four times, `Ulmer` to `Elmer`, `Luis` to `Louise` twice) look like the listed full names carrying over to the first or last name when the full name is not spoken; on reading they look like improvements, but the cause is not established. The two `NFI Odyssey` passages are covered in section f. The 5 unrelated passages (ids 10, 19, 24, 26, 54) are small function-word or disfluency changes (`or` to `where`; `Caspar Miller` to `Caspar or Miller`; `where asked` to `where it asked`; `private equity` to `pub... Private equity`; `And Yeah` to `Yeah. And Yeah`). Neutral on the evidence available. These 5 are differences between the two runs. At the time of writing run-to-run variation had not been measured; a later re-run of the book condition (`noise-rerun-findings.md`) reproduced all 16 collateral changes, these 5 included, with identical text (0 of 17,860 words differ). They are therefore very likely an effect of the key-term list on this model version rather than run-to-run noise; this assumes the baseline call is as repeatable as the book call, and the baseline was not repeated. Whether any of them is right or wrong is still unverified. They change 5 tokens in an audio file of about 18,000 tokens.

## Passages that overlap a listed term, by outcome

- Likely beneficial (a phonetically similar baseline word becomes the listed spelling): 42 passages, mostly `SAFE` to `SAIF` (20), `Alborn` and variants to `Albourne` (5), the speaker names Wickizer, Deierling, Jalajel, McCreary and Akintore (8), `Tim Kane` (2), `INV` (3), `Diversifying Strategies` in passage 9 (1), and `PERS`, `NCREIF`, `Burgiss` (3).
- Ambiguous: 4 passages: id 8 (the added `Lobdell`, leans real), id 16 (`diversified` to `Diversifying`), id 29 (`MSCI equity` to `MSCI ACWI`), id 60 (`safe stability` to `SAIF's ability`).
- Look wrong on reading the text (no audio or ground truth checked): 3 passages.
  - Id 64, 01:57:57: `with our union, SEIU Local five zero` became `SAIF Local five zero`. Differs from the baseline and looks wrong on reading the text.
  - Id 20, 00:43:48: baseline `of the overall OPERF portfolio` became `of the overall portfolio`; the listed word `OPERF` was dropped, and the timestamp of `portfolio` moved from 2629.01 s to 2628.45 s.
  - Id 62, 01:53:38: baseline `I see OPERF performance` became `I see OPER performance`; the listed term became a form that looks wrong on reading the text.

## e. Spot terms

Counting method as in `report.py`: occurrences of the lowercased term as a substring of the joined speech text of `normalized.json`. `scoring/spot_terms.txt` has 21 terms. 16 are covered by the book list (by full term or as a word of a listed name) and the 5 controls are not.

### Boosted spot terms (16), in-sample

| Term | Baseline | Book |
|---|---|---|
| Akintore | 0 | 2 |
| Olineck | 0 | 0 |
| Steiner | 2 | 2 |
| Kane | 1 | 4 |
| Lobdell | 2 | 3 |
| Wickizer | 0 | 2 |
| Howard | 1 | 1 |
| McCreary | 0 | 1 |
| Kennedy | 2 | 2 |
| Deierling | 0 | 2 |
| Jalajel | 0 | 1 |
| Patterson | 1 | 1 |
| Albourne | 0 | 5 |
| Aon | 5 | 5 |
| SAIF | 0 | 22 |
| Diversifying Strategies | 7 | 9 |

Presence (term occurs at least once): baseline 8 of 16, book 15 of 16. Total occurrences: baseline 21, book 62. `Olineck` is absent from both runs. These terms were boosted, so this is not a held-out result and must not be ranked against the other contenders.

### Control spot terms (5), not boosted

| Term | Baseline | Book |
|---|---|---|
| Brookfield Infrastructure | 2 | 2 |
| Brookfield Global | 1 | 1 |
| Notable Capital | 2 | 2 |
| ARGA Emerging Markets | 1 | 1 |
| FFL Capital | 1 | 1 |

Presence: 5 of 5 in both runs; occurrences identical (7 and 7). No collateral change on the unboosted terms.

## f. The three known baseline mishearings

Each row shows the baseline and the book run at the same place.

| Term | Time | Baseline | Book run | Result |
|---|---|---|---|---|
| NFI-ODCE | 01:15:13, 01:15:18 | `NFI Odyssey plus 50 basis points`; `The NFI Odyssey stands for the Nacreave Fund Index` | `NFI-ODCEY plus 50 basis points`; `The NFI-ODCEY stands for the NCREIF fund index` | Changed, not to the listed form: the book run writes `NFI-ODCEY` (extra Y), so the exact term `NFI-ODCE` still has count 0. `Nacreave` became `NCREIF`. |
| ACWI IMI | 01:08:43 | `the MSCI All Quintu World Investable Market Index` | `the MSCI All Quintu World Investable Market Index` | Unchanged; the mishearing remains and `ACWI IMI` still has count 0. |
| INV | 00:04:59, 00:05:01, 01:33:48 | `IMV 12 o three and IMV 12 o four`; `INB one zero zero one` | `INV 12 o three and INV 12 o four`; `INV one zero zero one` | All three occurrences now read `INV`. |

Note: the speaker may say `NFI Odyssey` aloud for ODCE; that was not checked against the audio, so whether the baseline wording was a mishearing is for the reviewer.

## g. Speaker labels

Diarization is essentially unchanged: 17 speakers in both runs, 145 versus 144 speaker changes between consecutive words. Of 18309 aligned equal tokens, 21 carry a different speaker id (0.11 percent), in four places: 14 tokens at 00:04:29 move from speaker 2 to 3 and 5 tokens at 00:04:36 from 3 to 2 (a shifted turn boundary), 1 token at 00:34:18 (0 to 3) and 1 token at 01:07:28 (10 to 0). Per-speaker word counts differ by at most 10 words (speaker 2: 3659 vs 3651; speaker 3: 1806 vs 1816). Speaker ids are the same labelling in both runs for every other aligned token.

## Limits

- No ground truth. Judgments above come from reading both texts and the key-term list, not from listening to the audio. A listening pass over the 65 passages (about 65 short clips) would settle them.
- One run per condition. Deepgram output can vary between identical calls; the baseline and book runs were made on different days (2026-12-17 and 2026-12-19, local time, PST/UTC-8; Deepgram's own created timestamps are 2026-12-18T05:19Z for the baseline and 2026-12-19T23:02Z for the book run, in UTC) on the same model version. This note originally said some of the 16 non-term differences could be run-to-run variation. A later re-run of the book condition with the same 69 terms (`noise-rerun-findings.md`) reproduced all 65 changed passages, the 16 non-term ones included, with identical text; so they are very likely an effect of the key-term list on this model version, not noise. That re-run repeated the book condition, not the baseline call, so it does not test how repeatable the baseline is (the attribution assumes it is as repeatable as the book run), and it does not say whether the changes are right.
- Passages that involve a listed term are identified by overlap with an exact token-sequence match, so a baseline mishearing of a term that the book run did not correct (for example `ACWI IMI`) is not counted as a term passage.
- Fifteen of the 18 standing terms cannot be tested on this audio because nobody says them; they were an insertion probe, and none appeared in the book run.

