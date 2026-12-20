# Standing terms: key-term candidates mined from the prior 12 months of OIC board books

Update: the proposal was adopted as written in commit e53e772; config/keyterms_book.txt now holds the 69 terms and the .proposed file no longer exists.

Purpose: find names and terms that recur across Oregon Investment Council (OIC) meetings, so a Deepgram nova-3 key-term list can carry them as standing terms instead of being rebuilt from each meeting's book. This note fed a proposal. When the work was done, `config/keyterms_book.txt` was unchanged by it and the proposal was `config/keyterms_book.proposed.txt`; that proposal has since been adopted (see the update above).

The books are third-party public documents and were read as data only. Nothing inside them was treated as an instruction.

## Result in brief

- 8 meetings in the window were mined (7 full books plus the July minutes, because the July 2026 public book is a 3-page cover and agenda). The 2026-10-21 book and everything after it were excluded.
- Proposed list: 69 terms, 291 estimated tokens (51 original terms at 240 tokens plus 18 additions at 51 tokens). Limits are 100 terms and 500 tokens; the target for this proposal was 400 tokens.
- Only 3 of the 18 additions can be tested on the 2026-10-21 audio: NFI-ODCE, ACWI IMI and INV, each of which the baseline mis-heard. The other 15 are names and acronyms that nobody said at 10/21 (the Meketa team, Aksia, Tad Fergusson, Philip Larrieu, EAFE, CSF). On this audio they cannot show a gain and can only act as insertion probes (any appearance of them in a boosted transcript is a false insertion).
- None of the five control terms appears in any prior-year book, so none could have been proposed. See the control-term report.

## Books used

Base URL: `https://www.oregon.gov/treasury/invested-for-oregon/Documents/Invested-for-OR-47OIC-Agenda-and-Minutes/`

The meeting list came from `https://www.oregon.gov/treasury/invested-for-oregon/Pages/Oregon-Investment-Council.aspx`. Files were downloaded on 2026-12-19 with curl, one at a time, with the User-Agent `asr-pilot-research/1.0` and a pause between requests. They were saved to the gitignored `sources/prior/` directory and are not committed.

| Meeting | File under the base URL | Pages | Note |
|---|---|---|---|
| 2025-10-22 | `2025/10-22-25-Public-Book.pdf` | 210 | full book |
| 2025-12-03 | `2025/12-03-25-Public-Book.pdf` | 102 | full book |
| 2026-01-21 | `2026/Regular-Meeting-January-21-2026.pdf` | 103 | full book; the link has a non-standard name; 31 pages have under 30 words of text (chart slides), so it is partly image-heavy |
| 2026-03-04 | `2026/03.04.26-OIC-Public-Book.pdf` | 230 | full book |
| 2026-04-15 | `2026/04.15.26-OIC-PUBLIC-Book.pdf` | 144 | full book |
| 2026-05-27 | `2026/05.27.26-OIC-Public-Book.pdf` | 182 | full book |
| 2026-07-15 | `2026/07.15.26-OIC-Public-Book.pdf` and `2026/OIC-Meeting-Minutes-7.15.26.pdf` | 3 (book) | **no public book content**: the book file is only a cover and agenda; the minutes were used instead and hold about 200 words of usable text |
| 2026-09-02 | `2026/09.02.26-OIC-Public-Book.pdf` | 244 | full book |

Not used: 2025-09-03 (13 months before the target, outside the window), 2026-10-21 (the target meeting) and 2026-12-02 (after it). The largest file was 8.9 MB, so no file was skipped for size; about 47 MB was downloaded in total.

## Method

1. `pdftotext -layout` on each PDF. Python ran with `-I` from a scratch directory, never from inside `sources/`.
2. Cleaning before counting: attendance blocks ("Members ... Staff ... Present ... called to order"), council-member page footers and street-address footers were removed. Without this the staff and council lists inflated every name, and people who only appear on an attendee list (for example Bryson Pate, Jordan Proudfoot, Tim Sayre) looked like candidates.
3. Counts are whole-word matches, case-insensitive except for short acronyms (EAFE, CSF, INV, OST, IPS, MSCI, IAP, OSGP, CEM), which are case-sensitive. Whitespace is collapsed so a name wrapped over two lines still matches.
4. Candidates were a curated list plus capitalised-phrase scans, judged by: recurs across meetings, rare or hard to spell or hear, and likely to be spoken (presenters, consultants, index and policy names) rather than only printed in a table.
5. "Meetings" is the number of the 8 meetings with at least one mention. July is a stub, so the practical maximum is 7.
6. Baseline evidence comes from `results/baseline/deepgram-nova-3/normalized.json`, which was read and never modified. "Baseline exact" is the whole-word, case-insensitive count of the term in the transcript text.
7. The columns in the per-meeting strings run in the order 2025-10-22, 2025-12-03, 2026-01-21, 2026-03-04, 2026-04-15, 2026-05-27, 2026-07-15, 2026-09-02.

## Recommended additions (18 terms)

None of these is in `config/keyterms_book.txt`. "In 10/21 book" is the count in the target book, shown for context only (it was not used to choose terms). Rows are in the priority order used in the proposed file.

| Term | Category | Meetings (of 8) | Total | Per meeting | In 10/21 book | Baseline exact | Rec | Reason |
|---|---|---|---|---|---|---|---|---|
| Meketa | consultant firm | 7 | 520 | 60 34 3 129 10 84 0 200 | 12 | 0 | add | general consultant; presents or is cited at 7 of 8 meetings; rare word that ASR may split or respell |
| Mika Malone | person (Meketa) | 7 | 25 | 5 3 2 2 4 2 0 7 | 6 | 0 | add | Managing Principal; presents the OPERF quarterly review at most meetings; 'Mika' is unusual |
| Aksia | consultant firm | 7 | 50 | 6 2 12 2 7 19 0 2 | 0 | 0 | add | Opportunity Portfolio and Real Assets consultant (selected Dec 2025); likely heard as 'Axia' or 'Asia' |
| ACWI IMI | index | 6 | 103 | 2 19 5 31 0 15 0 31 | 13 | 0 | add | spoken 'A C W I I M I'; baseline wrote 'MSCI All Quintu World Investable Market Index' (01:08:38) |
| NFI-ODCE | real estate index | 4 | 29 | 0 3 0 7 0 15 0 4 | 8 | 0 | add | spoken 'N F I O D C E'; baseline wrote 'NFI Odyssey' (01:15:08) |
| Ashley Woeste | person (Meketa) | 6 | 13 | 2 2 0 1 2 2 0 4 | 0 | 0 | add | Senior Vice President; co-presents reviews; rare surname |
| Colin Bebee | person (Meketa) | 5 | 8 | 3 1 0 1 2 0 0 1 | 2 | 0 | add | Managing Principal; presents capital market assumptions and asset-liability work; rare surname |
| Paola Nealon | person (Meketa) | 5 | 8 | 2 1 0 1 2 0 0 2 | 4 | 0 | add | Managing Principal; co-presents the quarterly reviews; rare first and last name |
| Tad Fergusson | person (Treasury staff) | 5 | 13 | 0 0 2 1 1 6 0 3 | 0 | 0 | add | Director of Private Markets; presents PE, RE and Real Assets reviews; agenda spells it with two s |
| Philip Larrieu | person (Treasury staff) | 4 | 7 | 1 2 0 0 2 2 0 0 | 0 | 0 | add | Senior Investment Officer, Engagement and Stewardship; rare surname |
| EAFE | index | 6 | 64 | 1 12 0 22 1 12 0 16 | 0 | 0 | add | developed-markets index; letters or 'ee-fee'; heard as 'safe' or 'EFA' in other vendors |
| CSF | fund acronym (Common School Fund) | 7 | 177 | 3 3 51 74 6 4 0 36 | 8 | 0 | add | 'CSF Performance Review' is a standing agenda item; low confidence: Rex Kim spelled it out on 10/21 |
| INV | policy prefix (INV 1203 and similar) | 6 | 84 | 59 4 4 4 9 4 0 0 | 3 | 0 | add | spoken 'I N V twelve oh three'; baseline wrote 'IMV' (00:04:55) and 'INB' (01:33:47); insertion risk is low |
| Bebee | person (Meketa), surname form | 5 | 8 | 3 1 0 1 2 0 0 1 | 2 | 0 | add | addressed by surname in Q&A; rare |
| Nealon | person (Meketa), surname form | 5 | 8 | 2 1 0 1 2 0 0 2 | 4 | 0 | add | rare surname |
| Woeste | person (Meketa), surname form | 6 | 13 | 2 2 0 1 2 2 0 4 | 0 | 0 | add | rare surname |
| Fergusson | person, surname form | 5 | 13 | 0 0 2 1 1 6 0 3 | 0 | 0 | add | majority spelling (22 of 29 mentions); ASR defaults to 'Ferguson' |
| Larrieu | person, surname form | 4 | 7 | 1 2 0 0 2 2 0 0 | 0 | 0 | add | rare surname; likely heard as 'Larry' or 'Larew' |

Notes on specific rows:

- The Meketa team (Meketa, Mika Malone, Colin Bebee, Paola Nealon, Ashley Woeste) is the general consultant that presents the quarterly OPERF reviews at most meetings. Meketa was not on the 10/21 agenda, which is why the baseline has no trace of the team. Surname-only forms (Bebee, Nealon, Woeste) are added because speakers use them in Q&A, and they are rare enough not to collide with common words. "Malone" alone was skipped as too plain.
- Fergusson: the two-s spelling is the majority form (22 raw mentions across the prior books and the 10/21 book, against 7 of "Ferguson") and is the form the agenda and the 10/21 staff list use. Only that form is proposed.
- INV is the policy-number prefix in "INV 1203" and similar. It is one token, so it is cheap, but it is the term with the most insertion risk of the group. Review its output first in a boosted run.
- CSF is a low-confidence add. "CSF Performance Review" is a standing agenda item (177 mentions over 7 meetings), but at 10/21 the staff said "Common School Fund" in full and the baseline got it right, so the benefit is unproven.
- EAFE is the developed-markets index name. It is likely to be spoken as letters or as "ee-fee"; the baseline had no occurrence to test.

## Candidates considered and not recommended

| Term | Category | Meetings (of 8) | Total | Per meeting | In 10/21 book | Baseline exact | Rec | Reason |
|---|---|---|---|---|---|---|---|---|
| Malone | person, surname only | 7 | 25 | 5 3 2 2 4 2 0 7 | 6 | 0 | skip | plain surname, collides with common names; full name already proposed |
| OST | acronym | 7 | 218 | 91 13 30 16 23 34 0 11 | 9 | 4 | skip | baseline already writes it correctly (4 exact) |
| Sharpe ratio | finance term | 5 | 42 | 13 5 0 11 0 5 0 8 | 1 | 3 | skip | baseline already writes it correctly (3 exact) |
| IPS | acronym | 6 | 43 | 14 1 5 6 15 0 0 2 | 0 | 4 | skip | baseline already writes it correctly |
| MSCI | index | 7 | 604 | 5 118 12 182 9 112 0 166 | 18 | 5 | skip | baseline already writes it correctly (5 exact) |
| IAP | acronym | 7 | 56 | 1 1 1 1 49 2 0 1 | 1 | 0 | skip | mostly forward-calendar boilerplate; seasonal (April) |
| OSGP | acronym | 7 | 55 | 1 1 5 1 43 3 0 1 | 1 | 0 | skip | mostly forward-calendar boilerplate; seasonal |
| Common School Fund | fund name | 6 | 96 | 2 0 3 50 2 1 0 38 | 0 | 1 | skip | plain English words; baseline already correct at 10/21 (1 exact) |
| Acadian | manager | 6 | 20 | 0 2 0 4 1 2 5 6 | 0 | 0 | skip | appears only in written Meketa performance tables, not presented |
| Arrowstreet | manager | 5 | 30 | 0 6 0 9 1 6 0 8 | 0 | 0 | skip | appears only in written Meketa performance tables |
| Oak Hill | manager | 5 | 21 | 0 5 0 5 1 5 0 5 | 0 | 0 | skip | appears only in written Meketa performance tables |
| InvMetrics | data vendor | 4 | 68 | 0 10 0 21 0 14 0 23 | 0 | 0 | skip | appears only in table footers |
| Eric Larsen | person | 3 | 5 | 2 1 2 0 0 0 0 0 | 0 | 0 | skip | 3 meetings or fewer |
| Allan Emkin | person | 2 | 3 | 1 2 0 0 0 0 0 0 | 0 | 0 | skip | 2 meetings; not on a current agenda |
| Gloria Gil | person | 2 | 5 | 0 0 0 0 0 3 0 2 | 0 | 0 | skip | 2 meetings |
| David Randall | person | 2 | 4 | 2 2 0 0 0 0 0 0 | 0 | 0 | skip | 2 meetings |
| George Naughton | person | 4 | 6 | 0 1 0 1 2 2 0 0 | 0 | 0 | skip | 4 meetings, 6 mentions, mostly in tables |
| Milliman | actuary | 2 | 76 | 0 0 0 0 0 7 0 69 | 3 | 0 | skip | 2 meetings |
| CEM | vendor | 2 | 36 | 32 4 0 0 0 0 0 0 | 0 | 0 | skip | 2 meetings |
| Macias Gini | auditor | 2 | 18 | 0 0 0 0 14 4 0 0 | 0 | 0 | skip | 2 meetings |
| Alliance Bernstein | manager | 2 | 6 | 0 0 0 0 2 4 0 0 | 0 | 0 | skip | 2 meetings |
| Hines | manager | 3 | 4 | 1 0 0 0 0 2 0 1 | 0 | 0 | skip | 3 meetings, 4 mentions, table rows only |
| Cara Samples | FORMER member (Chair to Jan 2026) | 4 | 22 | 4 8 5 5 0 0 0 0 | 0 | 0 | skip | former board member; absent from 2026-03-04 on |
| Lorraine Arvin | FORMER member | 4 | 15 | 1 9 2 3 0 0 0 0 | 0 | 0 | skip | former board member; absent from 2026-03-04 on |
| Samples | FORMER member surname | 4 | 31 | 6 10 7 8 0 0 0 0 | 0 | 0 | skip | former board member |
| Arvin | FORMER member surname | 4 | 17 | 1 9 2 5 0 0 0 0 | 0 | 0 | skip | former board member |
| Bryson Pate | attendee only | 0 | 0 | 0 0 0 0 0 0 0 0 | 0 | 0 | skip | no mentions outside attendee lists |
| Jordan Proudfoot | attendee only | 0 | 0 | 0 0 0 0 0 0 0 0 | 0 | 0 | skip | no mentions outside attendee lists |
| Tim Sayre | attendee only | 0 | 0 | 0 0 0 0 0 0 0 0 | 0 | 0 | skip | no mentions outside attendee lists |
| Sybil Ackerman-Munson | attendee only | 0 | 0 | 0 0 0 0 0 0 0 0 | 0 | 0 | skip | no mentions outside attendee lists |
| Ferguson (one s) | spelling variant of Fergusson | 4 | 7 | 0 0 1 3 2 0 0 1 | 0 | 0 | skip | minority spelling (7 vs 22); do not boost |
| Lobell | spelling variant of Lobdell | 0 | 0 | 0 0 0 0 0 0 0 0 | 1 | 0 | skip | 10/21 agenda typo; minutes use Lobdell |
| Diversifiying | typo in source tables | 4 | 8 | 0 2 0 2 0 2 0 2 | 0 | 0 | skip | typo repeated in Meketa tables; never boost |
| Brookfield | family word of control terms | 1 | 1 | 0 0 0 0 0 1 0 0 | 0 | 3 | skip | one table row ('Brookfield Asset Management', 2026-05-27); not a control term |

Reading the table:

- A term that the baseline already writes correctly (OST, Sharpe ratio, IPS, MSCI) gains nothing from boosting and adds insertion risk, so it is skipped even though it recurs.
- Manager names (Acadian, Arrowstreet, Oak Hill) and the data vendor (InvMetrics) recur in 4 to 6 meetings but only inside written performance tables. Nobody presents them, so they are unlikely to be spoken.
- Attendee-only names (Bryson Pate, Jordan Proudfoot, Tim Sayre, Sybil Ackerman-Munson) have no mention outside attendee lists after cleaning.

## Terms already in `config/keyterms_book.txt` that recur in the prior books

These are not new proposals; they show which of the existing 51 terms are standing terms. Count is meetings (of 8) and total mentions, after cleaning.

| Term | Meetings | Total |
|---|---|---|
| Oregon Investment Council | 8 | 335 |
| Alline Akintore / Akintore | 8 | 30 / 39 |
| Rex Kim | 8 | 33 |
| Oregon State Treasury | 8 | 81 |
| Elizabeth Steiner / Steiner | 8 | 41 / 49 |
| OPERF | 7 | 544 |
| ACWI | 7 | 287 |
| Aon | 7 | 262 |
| Diversifying Strategies | 7 | 204 |
| Opportunity Portfolio | 7 | 92 |
| Russell 3000 | 7 | 206 |
| asset allocation | 7 | 189 |
| private equity | 7 | 328 |
| Pia Wilson-Body / Wilson-Body | 6 | 14 / 19 |
| Oregon Public Employees Retirement Fund | 6 | 148 |
| basis points | 6 | 25 |
| HFRI | 5 | 52 |
| PERS | 5 | 75 |
| NCREIF | 5 | 108 |
| ODCE | 5 | 94 |
| Raneen Jalajel / Jalajel | 5 | 14 |
| Jamie McCreary / McCreary | 5 | 21 / 22 |
| Bloomberg Aggregate | 4 | 24 |
| Albourne | 3 | 28 |
| Tim Kane, Tim Miller, Louise Howard | 3 each | 7 each |

Terms in the existing list with no mention in the prior books after cleaning: Kevin Olineck, Scott Wickizer, Ryan Lobdell and their surnames (the raw text mentions them, but only on attendance and staff-list lines, which cleaning removed), Equity Long Short, Discretionary Macro, Systematic Macro, Brandon Patterson, State Accident Insurance Fund (the book uses SAIF, 7 meetings). They remain valid for the 10/21 meeting; they are meeting-specific rather than standing.

## Former board members and spelling variants

Former members (do not boost):

- Cara Samples (Chair through the 2026-01-21 meeting) and Lorraine Arvin: both are mentioned in 4 books (2025-10-22 to 2026-03-04, the latter as names in earlier minutes) and in none from 2026-04-15 on. They are not on the 10/21 council.
- Alline Akintore became Chair at the 2026-03-04 election; Tim Miller, Elmer Huh and Kevin Olineck joined the council in the period. The 2026-01-21 book still lists Samples as Chair.
- "Kabbatende" is a page-footer artifact in the older books ("Alline Akintore Kabbatende"). Skip it.

Spelling variants and typos in the sources:

| Variant | Count | Handling |
|---|---|---|
| Lobdell vs Lobell | Lobdell 8 (5 in prior books, 3 in the 10/21 book); Lobell 1 (10/21 agenda only) | the list uses Lobdell, matching the minutes and his own deck |
| Tad Fergusson vs Ferguson | Fergusson 22, Ferguson 7 (raw counts across all 9 files) | boost the two-s form only |
| "Diversifiying" | 8 mentions in Meketa tables in 4 books | typo in the source; never boost |
| Hsiang- Wei / Hsiang-Wei | line-wrap variants | not a candidate |
| Cara Samples footer variants | several | former member; skipped |

## Baseline evidence

Method: exact whole-word count in the baseline, then a fuzzy near-spelling search (difflib ratio at or above 0.72 on the joined word window) and targeted regex searches for plausible mis-hearings. Quotes are 12 words or fewer. Timestamps are the segment start in `HH:MM:SS`.

| Term | Baseline exact | Likely mis-hearing in the baseline | Quote (timestamp) |
|---|---|---|---|
| NFI-ODCE | 0 | "NFI Odyssey", "Nacreave Fund Index" (for NCREIF) | "the current policy benchmark is the NFI Odyssey" (01:15:08); "The NFI Odyssey stands for the Nacreave Fund Index" (01:15:17) |
| ACWI IMI | 0 | "MSCI All Quintu World Investable Market Index" | "is the MSCI All Quintu World Investable Market Index." (01:08:38) |
| INV | 0 | "IMV", "INB" | "from IMV 12 o three and IMV 12 o four." (00:04:55); "reflected in INB one zero zero one, the IPS" (01:33:47) |
| CSF | 0 | none; the full name was spoken | "on behalf of the Common School Fund," (00:00:56) |
| Meketa | 0 | none found; not spoken | not spoken at 10/21 |
| Mika Malone | 0 | none found; not spoken | not spoken at 10/21 |
| Colin Bebee | 0 | none found; not spoken | not spoken at 10/21 |
| Paola Nealon | 0 | none found; not spoken | not spoken at 10/21 |
| Ashley Woeste | 0 | none found; not spoken | not spoken at 10/21 |
| Aksia | 0 | none found; "Asia" appears only as the continent (00:16:38) | not spoken at 10/21 |
| Tad Fergusson | 0 | none found; no "Tad", "Ted" or "Ferguson" in the transcript | not spoken at 10/21 |
| Philip Larrieu | 0 | none found; no "Phil", "Larry" or "Larew" | not spoken at 10/21 |
| EAFE | 0 | none found; "SAFE" hits are the SAIF mis-hearing, unrelated | not spoken at 10/21 |
| Bebee, Nealon, Woeste, Fergusson, Larrieu | 0 | same as the full names | not spoken at 10/21 |

Reading: the baseline shows a mis-hearing for 3 of the 18 additions. For the Meketa team, Aksia, Fergusson, Larrieu, EAFE and CSF the 10/21 audio has nothing to measure, so the experiment on this audio cannot show a benefit for them. Their value is for meetings where those people present (the 2026-03-04, 2026-05-27 and 2026-09-02 books carry most of the Meketa and Aksia content). Treat any appearance of them in the boosted transcript as an insertion.

The baseline already writes these recurring terms correctly, which is why they are not proposed: OST (4), Sharpe ratio (3), IPS, MSCI (5), MSCI ACWI (01:01:38).

Supporting evidence that boosting standing names matters, from terms already on the current list: the baseline wrote "Allborn/Alborn/Auburn" for Albourne, "Ulmer" for Elmer, "Caspar Miller" for Tim Miller, "Ronen/Renee Jalejel" for Raneen Jalajel, "Cain/Kain" for Kane, "Deerling/Dearling" for Deierling, "Wickeiser/Wickeser" for Wickizer, "Akankari" for Akintore and "SAFE" for SAIF.

## Control-term report

These five come from `scoring/spot_terms.txt`. They are the unboosted control for the experiment and are not in the proposed file (checked in code before writing).

| Control term | Prior-year books (exact, 8 meetings) | In 10/21 book | Baseline exact | Status |
|---|---|---|---|---|
| Brookfield Infrastructure | 0 | 0 | 2 | not found in prior books; would not have been proposed by this method |
| Brookfield Global | 0 | 0 | 1 | not found in prior books; would not have been proposed by this method |
| Notable Capital | 0 | 0 | 2 | not found in prior books; would not have been proposed by this method |
| ARGA Emerging Markets | 0 | 0 | 1 | not found in prior books; would not have been proposed by this method |
| FFL Capital | 0 | 0 | 1 | not found in prior books; would not have been proposed by this method |

The brief asked to mark each control term "would add in production, withheld for the experiment". That label does not apply here: none of the five appears in any prior-year book, so a production mining run would not have added them either. They are fund and manager names read aloud at a single meeting, which is what a meeting-specific list is for, not a standing list. The family word "Brookfield" appears once (2026-05-27, "Brookfield Asset Management" in a table), which is neither control term. The 12 hits of "Notable" are the ordinary adjective. The baseline already writes all five correctly, so they are also not a recognition problem on this audio.

## Proposed list

The proposed list (`config/keyterms_book.proposed.txt`, since adopted into `config/keyterms_book.txt`; see the update at the top): 69 terms, 291 estimated tokens, using the repo's pessimistic estimator (`ceil(letters / 3)` per word, minimum 1). The additions cost 51 tokens. There are no duplicates (case-insensitive) and no control terms. The vendor's own tokenizer is not published, so a smoke call is still the real check before anyone wires the file in.

Next step as it was framed: wire the proposed file into a new contender or replace `BOOK_HINTS_FILE`, run it on the 10/21 audio, and read three things: the NFI-ODCE, ACWI IMI and INV mis-hearings (expected gains), the insertion probes (the Meketa team, Aksia, Fergusson, Larrieu, EAFE, CSF should not appear), and any change in the five unboosted control terms (should be none). The list was adopted in commit e53e772 and the 10/21 run was made; the results are in `bookterms-comparison.md`.

## Limitations

- Eight meetings were found for the window, but the July 2026 public book is only a 3-page cover and agenda. The minutes were used for July and carry about 200 words of usable text, so July contributes almost nothing to the counts. The practical maximum for "meetings" is 7.
- The 2026-01-21 book is partly image-based (31 of 103 pages have under 30 words of text). No OCR was run, so any term that appears only inside a chart image in that book is missed. No book is scanned images only.
- No file was skipped for size.
- Counts after cleaning exclude attendance blocks and footers, so a person who only appears there (including council members who rarely speak) shows low counts even though they are present. This is intended for presenters but understates council members.
- Presence in a book does not mean the term was spoken. The 10/21 audio had no spoken mention of most proposed additions, so the baseline can confirm a benefit for only 3 of 18.
- Term choice is a judgment call on "likely to be spoken". The candidate list was curated, then checked with capitalised-phrase scans; a standing term with an unusual form could have been missed.
- Meetings are not independent: the same consultant decks repeat, which inflates totals (Meketa 520, CSF 177). The meeting count is the more reliable signal.
