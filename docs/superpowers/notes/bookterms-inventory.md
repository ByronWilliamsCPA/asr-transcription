# Board book key-term inventory (OIC 2026-10-21)

Source: the public board book for the 2026-10-21 Oregon Investment Council meeting, `10.21.26-OIC-Public-Book.pdf` (66 PDF pages, kept in the gitignored `sources/` directory). The book is third-party data and was read as data only.

## How the counts were made

- Text came from `pdftotext -layout` (poppler). No new dependency was added.
- Page numbers are **PDF page numbers** (page 1 is the cover), not the printed slide numbers.
- Count is the number of whole-word, case-insensitive exact matches of the term as written in the first column, after collapsing all whitespace (so a phrase wrapped over two lines still matches). It was recounted for every row on 2026-12-19 from `pdftotext -layout` output; an earlier version of this table used a case-sensitive count and was wrong for a few rows. A full-name row counts the full name only; the surname row, where there is one, has its own count, which is higher because it also catches 'Chair Akintore', signatures and similar. Counts include the six-name footer that the September 2 minutes repeat on pages 5 to 8, which inflates the six council members' counts by four each.
- A count of 0 means no exact match. Where a variant spelling exists, the reason column gives it and its count (for example the book writes 'bps' and 'Equity Long / Short').
- Overlapping terms are counted separately (Diversifying Strategies also matches inside Diversifying Strategies Portfolio).
- Rank is spoken-likelihood (1 to 3) times difficulty (1 to 3), highest first. Surname-only forms rank half a point below the full name. Ties break on count. The rank column is the order in `config/keyterms_book.txt`, fixed when the list was curated; the recount changed a few counts afterwards, so a tie-break may no longer follow the count column exactly.
- Token estimate: each word counts ceil(letters / 3), at least 1. This is deliberately pessimistic for common words. The vendor's own tokenizer is not published, so the smoke call is the real check.

## What was and was not in scope

The book holds the agenda (pp2-3), the September 2 minutes (pp5-8), three presentation decks (Tab 3 Diversifying Strategies pp11-29, Tab 4 Aon benchmarking pp32-49, Tab 5 SAIF pp51-61) and the forward calendar (p64). Tab 2 (committee reports, p9) is only a divider page, so the fund names that Rex Kim reads aloud on October 21 are **not** in the book. The September fund names (Doug Fir, Kirkoswald, GTCR and so on) were left out because they were read at the previous meeting.

Name conflict: the agenda page (p2) prints one presenter as `Ryan Lobell`; the September minutes (p5) and his own deck (pp11, 14) print `Lobdell`. The list uses `Lobdell`.

## Final list: 57 terms, estimated 269 tokens (limits: 100 terms, 500 tokens)

| Rank | Term | Count | First page | Role | Why | Spot-term overlap |
|---|---|---|---|---|---|---|
| 1 | HFRI | 14 | 15 | DSP benchmark index | acronym, may be spoken as a word; pronunciation not verified | - |
| 2 | Alline Akintore | 10 | 1 | OIC Chair | council; rare surname and first name | Akintore |
| 3 | Pia Wilson-Body | 7 | 5 | OIC Vice-Chair | council; hyphenated rare surname | - |
| 4 | Elmer Huh | 7 | 5 | OIC member | full name only: 'Huh' alone is also an interjection | - |
| 5 | Kevin Olineck | 6 | 5 | PERS Director, OIC member | council; rare surname | Olineck |
| 6 | SAMURAI | 5 | 35 | benchmark criteria (Tab 4) | acronym acronym, may be spoken as a word; pronunciation not verified | - |
| 7 | Scott Wickizer | 4 | 2 | Tab 3 presenter | rare surname | Wickizer |
| 8 | Albourne | 3 | 2 | consultant firm | rare proper noun | Albourne |
| 9 | Ryan Lobdell | 3 | 5 | Tab 3 presenter | rare surname; agenda page misspells it 'Lobell' | Lobdell |
| 10 | Justin Deierling | 1 | 2 | Tab 3 presenter (Albourne) | rare surname | Deierling |
| 11 | Raneen Jalajel | 1 | 2 | Tab 4 presenter (Aon) | rare first and last name | Jalajel |
| 12 | Akintore | 12 | 1 | OIC Chair, surname form | addressed as 'Chair Akintore'; rarest council surname | Akintore |
| 13 | Wilson-Body | 9 | 5 | OIC Vice-Chair, surname form | addressed as 'Member Wilson-Body' in motions and votes | - |
| 14 | Olineck | 6 | 5 | PERS Director, surname form | addressed as 'Member Olineck' | Olineck |
| 15 | Wickizer | 4 | 2 | Tab 3 presenter, surname form | rare surname | Wickizer |
| 16 | Lobdell | 3 | 5 | Tab 3 presenter, surname form | rare surname | Lobdell |
| 17 | Deierling | 1 | 2 | Tab 3 presenter, surname form | rare surname | Deierling |
| 18 | Jalajel | 1 | 2 | Tab 4 presenter, surname form | rare surname | Jalajel |
| 19 | Diversifying Strategies | 37 | 2 | Tab 3 program | program name; in the held-out spot terms | Diversifying Strategies |
| 20 | Aon | 32 | 2 | consultant firm | short, often misheard as 'Eon' or 'Aeon' | Aon |
| 21 | OPERF | 31 | 2 | baseline keyterms.txt | kept; 31 mentions in the book | - |
| 22 | SAIF | 26 | 3 | Tab 5 topic | acronym, may be spoken as a word; pronunciation not verified ('safe'); in the held-out spot terms | SAIF |
| 23 | PERS | 17 | 5 | retirement system | acronym, may be spoken as a word; pronunciation not verified ('purrs'), often mis-transcribed | - |
| 24 | ACWI | 16 | 21 | MSCI index (Tabs 4, 5) | acronym, may be spoken as a word; pronunciation not verified | - |
| 25 | ODCE | 15 | 37 | real estate index (Tabs 4, 5) | acronym, may be spoken as a word; pronunciation not verified | - |
| 26 | Elizabeth Steiner | 10 | 1 | State Treasurer | council; surname has spelling variants | Steiner |
| 27 | Equity Long Short | 0 | none | DSP strategy | no exact match: the book writes 'Equity Long / Short' (2 matches, first p17) and 'Equity Long/Short' (4, first p15); spoken form assumed to be three words | - |
| 28 | NCREIF | 8 | 37 | real estate index (Tabs 4, 5) | acronym, may be spoken as a word; pronunciation not verified | - |
| 29 | Rex Kim | 4 | 1 | Chief Investment Officer, Tab 2 | full name only: 'Kim' alone is shared by several people | - |
| 30 | Tim Kane | 4 | 2 | Tab 3 presenter | surname homophone of Cain | Kane |
| 31 | Burgiss | 2 | 37 | benchmark data provider (Tab 4) | rare proper noun | - |
| 32 | Jamie McCreary | 3 | 3 | Tab 5 presenter (SAIF) | Mc- surname with spelling variants | McCreary |
| 33 | Steiner | 11 | 1 | State Treasurer, surname form | addressed as 'Treasurer Steiner' | Steiner |
| 34 | McCreary | 3 | 3 | Tab 5 presenter, surname form | spelling variants | McCreary |
| 35 | Diversifying Strategies Portfolio | 20 | 11 | Tab 3 program | full program name | Diversifying Strategies |
| 36 | Alternative Risk Premia | 5 | 16 | DSP strategy | program vocabulary | - |
| 37 | Super Strategies | 2 | 17 | DSP term | program vocabulary | - |
| 38 | Opportunity Portfolio | 1 | 39 | OPERF portfolio (Tab 4) | OPERF-specific term | - |
| 39 | Relative Value | 22 | 15 | DSP strategy | program vocabulary | - |
| 40 | Event Driven | 14 | 15 | DSP strategy | program vocabulary | - |
| 41 | Oregon Investment Council | 13 | 1 | baseline keyterms.txt | kept so this list is a superset of the baseline | - |
| 42 | Tim Miller | 7 | 5 | OIC member | council; common surname, low difficulty | - |
| 43 | Absolute Return | 9 | 13 | DSP strategy | program vocabulary | - |
| 44 | Forward Calendar | 3 | 3 | Tab 6 | agenda item name | - |
| 45 | Louise Howard | 3 | 3 | Tab 5 presenter (SAIF) | common surname, low difficulty | Howard |
| 46 | Brandon Patterson | 1 | 2 | Tab 4 presenter (Aon) | common surname, low difficulty | Patterson |
| 47 | Stephen Kennedy | 1 | 2 | Tab 3 presenter (Albourne) | common surname, low difficulty | Kennedy |
| 48 | basis points | 0 | none | baseline keyterms.txt | kept for comparability; no exact match ('basis point' also 0): the book only writes 'bps' (12 matches, first p38), which is spoken as 'basis points' | - |
| 49 | Russell 3000 | 11 | 38 | private equity benchmark (Tab 4) | number form varies ('3,000', 'three thousand') | - |
| 50 | asset allocation | 11 | 7 | baseline keyterms.txt | kept | - |
| 51 | private equity | 11 | 35 | baseline keyterms.txt | kept | - |
| 52 | Discretionary Macro | 7 | 19 | DSP strategy | program vocabulary | - |
| 53 | Bloomberg Aggregate | 4 | 21 | fixed income benchmark (Tabs 4, 5) | index name | - |
| 54 | Oregon State Treasury | 2 | 2 | baseline keyterms.txt | kept | - |
| 55 | State Accident Insurance Fund | 2 | 51 | Tab 5 topic | spelled-out name of SAIF | - |
| 56 | Systematic Macro | 2 | 19 | DSP strategy | program vocabulary | - |
| 57 | Oregon Public Employees Retirement Fund | 0 | none | baseline keyterms.txt | kept for comparability even though the book never prints it (no shorter form such as 'Oregon Public Employees Retirement' matches either) | - |

## Excluded candidates, highest count first

| Term | Count | First page | Included | Reason |
|---|---|---|---|---|
| Investment | 91 | 1 | no | Generic English word. |
| Jun-/Dec-/Mar-/Sep- chart axis labels | 68 | 43 | no | Chart axis labels (dates); counted as Mon-YY labels (Jun, Dec, Mar, Sep followed by -nn). |
| DSP | 52 | 11 | no | Spoken as letters (D-S-P); ASR already writes it as an acronym and it is not a rare word. |
| October | 34 | 1 | no | Date word. |
| Annual Review | 23 | 3 | no | Generic English phrase, nothing for ASR to get wrong. |
| Directional | 22 | 15 | no | Ordinary English word. |
| Fixed Income | 21 | 16 | no | Common finance phrase that every vendor transcribes correctly. |
| OIC | 17 | 2 | no | Spoken as letters; not hard to transcribe; the full name is already in keyterms.txt. |
| Public Equity | 17 | 16 | no | Common finance phrase that every vendor transcribes correctly. |
| Real Estate | 15 | 35 | no | Common phrase. |
| Investment Policy Statements | 14 | 41 | no | Ordinary words that Aon says; judged not worth a slot. The list is under budget, so this is a ranking choice, not a limit. |
| Aon Investments USA Inc | 12 | 32 | no | Disclaimer boilerplate on every Aon slide; not spoken. |
| Managing Principal | 12 | 7 | no | Job title, from the September minutes; generic. |
| Meketa | 12 | 7 | no | Appears only in the September 2 minutes (pp7-8); Meketa is not on the October 21 agenda. |
| Policy Benchmark | 12 | 7 | no | Common phrase. |
| Total Fund | 12 | 34 | no | Common phrase. |
| CPI | 11 | 34 | no | Spoken as letters or as consumer price index; easy. |
| Regular Meeting | 11 | 4 | no | Generic phrase. |
| OST | 9 | 6 | no | Spoken as letters (O-S-T). |
| Real Assets | 9 | 39 | no | Common phrase. |
| CSF | 8 | 6 | no | Spoken as letters (C-S-F). |
| Private and Confidential | 8 | 33 | no | Slide footer boilerplate; not spoken. |
| Huh | 7 | 5 | no | Alone it is also an interjection; the full name 'Elmer Huh' is used instead. |
| Private Credit | 7 | 47 | no | Ordinary words; not worth a slot. |
| CFA | 6 | 11 | no | Spoken as letters; appears as a credential after names. |
| Trustee | 6 | 7 | no | September PERS Board trustees; generic word. |
| Kim | 5 | 1 | no | Several people share it; 'Rex Kim' is used instead. |
| Strategic Asset Allocation | 4 | 7 | no | Ordinary words, mostly from the September minutes; not worth a slot. |
| AUM | 3 | 28 | no | Spoken as letters. |
| CAIA | 3 | 11 | no | Spoken as letters; appears as a credential after names. |
| Jeffrey Bailey | 3 | 35 | no | Cited only in a footnote about the SAMURAI criteria; unlikely to be spoken. |
| Milliman | 3 | 7 | no | September 2 joint session only; not on the October 21 agenda. |
| GTCR | 2 | 6 | no | September committee report fund; not on the October 21 agenda. |
| Kirkoswald | 2 | 6 | no | September committee report fund; October's report is not in the book. |
| Alpine Investors | 1 | 6 | no | September committee report fund; not on the October 21 agenda. |
| Doug Fir Fund | 1 | 6 | no | September committee report fund; not on the October 21 agenda. |
| Kaplan-Schoar | 1 | 37 | no | Footnote only (p37); not likely to be spoken. |
| Lobell | 1 | 2 | no | Agenda spelling (PDF p2, once) conflicts with the minutes and the presenter's own deck (Lobdell, 3 mentions on pp5, 11, 14); boosting both would pull toward a likely misspelling. |
| Taurus Mining Finance | 1 | 6 | no | September committee report fund; not on the October 21 agenda. |
| IRR | 0 | none | no | Spoken as letters; the book never writes it. |

Generic capitalized phrases, month names, chart axis labels, bare numbers and figures were also rejected on sight and are not itemized. The candidate pool came from a capitalized-phrase scan of the whole text, then hand curation.

## Overlap with the held-out spot terms (scoring/spot_terms.txt)

`scoring/spot_terms.txt` says none of its terms appear in `config/keyterms.txt`. That is still true for the baseline run. It is **not** true for this variant: 16 of the 21 spot terms are boosted here (Akintore, Albourne, Aon, Deierling, Diversifying Strategies, Howard, Jalajel, Kane, Kennedy, Lobdell, McCreary, Olineck, Patterson, SAIF, Steiner, Wickizer). Only 5 are untouched: Brookfield Infrastructure, Brookfield Global, Notable Capital, ARGA Emerging Markets, FFL Capital. Those five come from the October 21 minutes' committee report, which the book does not contain.

So the Names score of `deepgram-nova-3-book` is not directly comparable to the other four contenders: it is partly in-sample. Read it as 'effect of boosting names from the agenda', and use the five unboosted terms as the control for whether boosting helped or hurt terms it did not name.
