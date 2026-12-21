# ASR transcription report

## Status: six of six contenders ran; the ranking is provisional

All six planned speech-to-text services ran on the full recording: OpenAI whisper-1, OpenAI gpt-transcribe, OpenAI gpt-4o-transcribe-diarize, Deepgram Nova-3, Google Gemini 3.5 Flash and ElevenLabs Scribe v2. The last two are reached through OpenRouter. They were first refused with HTTP 402 (payment required) because the account balance was negative; after credit was added both ran, and the four earlier scores were not changed when they did. There is no ground truth, so the ranking below stays provisional: it says which draft looks like the best place for a human reviewer to start, not which service is accurate.

A seventh run, `deepgram-nova-3-book`, is Deepgram Nova-3 sent a 69-term key-term list built from prior board books. It is a variant of one contender, not a seventh contender, and it is not scored or ranked here; its comparison with the baseline run and a re-run of it are recorded in the repository history, not in the current tree.

The recording is the Oregon Investment Council regular meeting of 21 October 2026, 7,224 seconds (about two hours) of audio. There is no human-checked reference transcript, so no word error rate was measured. The comparison is a reviewer's reading of the six transcripts, checked against the published minutes and agenda for names. Nothing here is certified WCAG 2.1 AA (see Caveat).

## Terms used in this report

- **Diarize, diarization**: labelling who spoke. `gpt-4o-transcribe-diarize` is the OpenAI model that does it.
- **Chunk**: a slice of about 10 minutes cut from the recording so each request fits the 25 MB upload limit. Five of the six contenders were sent 12 chunks (the "Parts" column below); Deepgram took the whole file in one request.
- **Sound cue** ("cue"): a bracketed note of a non-speech sound, such as [gavel] or [applause]. The "Cues" column counts them.
- **Lighthouse and axe**: automated accessibility checkers, run here on each transcript web page.
- **SC 1.2.1 and G158**: the WCAG success criterion (1.2.1) and the WCAG technique (G158) about text alternatives for audio. G158 includes describing meaningful sounds, not only the words.

## Caveat

No output here can be certified as WCAG 2.1 AA compliant. SC 1.2.1 requires a text alternative that presents equivalent information, and without a verified reference an unreviewed machine transcript cannot promise that. The contenders are ranked as starting drafts for a human review pass, with an estimate of how much cleanup each appears to need.

## Run summary

| Contender | Parts | Mode | Audio min | Wall s | Est. cost USD | Reported cost USD | Fallback |
|---|---|---|---|---|---|---|---|
| OpenAI whisper-1 | 12 | chunks | 120.41 | 271.73 | 0.7224 | None | False |
| OpenAI gpt-transcribe | 12 | chunks | 120.41 | 122.45 | 0.5418 | None | False |
| OpenAI gpt-4o-transcribe-diarize | 12 | chunks | 120.41 | 2119.19 | 0.7224 | None | False |
| Deepgram Nova-3 | 1 | whole | 120.41 | 17.2 | 0.6743 | None | False |
| Google Gemini 3.5 Flash (via OpenRouter) | 12 | chunks | 120.41 | 318.65 | 2.3359 | 1.515 | False |
| ElevenLabs Scribe v2 (via OpenRouter) | 12 | chunks | 120.41 | 70.71 | 0.4455 | 0.5418 | False |

For the two OpenRouter contenders the reported cost is what OpenRouter billed; the estimate is the registry price per minute times the audio length and is wrong by a wide margin for Gemini (see Cost and time).

## Transcript statistics

| Contender | Words | Speakers | Cues | Segments | Notes |
|---|---|---|---|---|---|
| OpenAI whisper-1 | 17287 | 0 | 0 | 1171 | - |
| OpenAI gpt-transcribe | 17228 | 0 | 0 | 12 | For some or all parts the vendor returned no timestamps; those parts are shown as one block stamped with the part start time. |
| OpenAI gpt-4o-transcribe-diarize | 17463 | 6 | 0 | 1457 | Speaker labels restart in each audio chunk, so a label is not consistent across the whole recording. |
| Deepgram Nova-3 | 17860 | 17 | 0 | 1727 | - |
| Google Gemini 3.5 Flash (via OpenRouter) | 18253 | 31 | 12 | 233 | Speaker labels restart in each audio chunk, so a label is not consistent across the whole recording. |
| ElevenLabs Scribe v2 (via OpenRouter) | 18585 | 6 | 16 | 345 | Speaker labels restart in each audio chunk, so a label is not consistent across the whole recording. |

## Held-out spot-check terms (occurrences in transcript)

| Term | whisper-1 | gpt-transcribe | gpt-4o-transcribe-diarize | deepgram-nova-3 | gemini-3-5-flash | elevenlabs-scribe-v2 |
|---|---|---|---|---|---|---|
| Akintore | 0 | 1 | 0 | 0 | 0 | 0 |
| Olineck | 0 | 0 | 0 | 0 | 0 | 0 |
| Steiner | 2 | 2 | 2 | 2 | 2 | 3 |
| Kane | 1 | 4 | 3 | 1 | 4 | 4 |
| Lobdell | 3 | 3 | 3 | 2 | 3 | 3 |
| Wickizer | 0 | 0 | 2 | 0 | 0 | 1 |
| Howard | 1 | 1 | 1 | 1 | 1 | 1 |
| McCreary | 1 | 0 | 0 | 0 | 1 | 1 |
| Kennedy | 2 | 2 | 2 | 2 | 2 | 2 |
| Deierling | 0 | 0 | 0 | 0 | 0 | 0 |
| Jalajel | 0 | 1 | 0 | 0 | 1 | 0 |
| Patterson | 1 | 1 | 1 | 1 | 1 | 1 |
| Albourne | 0 | 4 | 0 | 0 | 4 | 1 |
| Aon | 6 | 6 | 6 | 5 | 6 | 6 |
| SAIF | 0 | 8 | 0 | 0 | 21 | 17 |
| Diversifying Strategies | 7 | 8 | 8 | 7 | 14 | 9 |
| Brookfield Infrastructure | 2 | 2 | 2 | 2 | 2 | 2 |
| Brookfield Global | 1 | 1 | 1 | 1 | 1 | 1 |
| Notable Capital | 2 | 2 | 2 | 2 | 2 | 2 |
| ARGA Emerging Markets | 1 | 1 | 1 | 1 | 1 | 1 |
| FFL Capital | 1 | 1 | 1 | 1 | 1 | 1 |

Presence counts only: the table does not say a name was used in the right place. Both new contenders show 17 of the 21 terms, the same as gpt-transcribe. Gemini misses Akintore, Olineck, Wickizer and Deierling; ElevenLabs misses Akintore, Olineck, Deierling and Jalajel. Gemini's counts for SAIF (21) and "Diversifying Strategies" (14) are the highest in the table. The Deepgram key-term variant (`deepgram-nova-3-book`) is left out of this table; its counts are recorded in the repository history (the key-term comparison), not in the current tree.

## Delivery audit (Lighthouse accessibility score, axe violations)

| Contender | Lighthouse | Failed Lighthouse audits | axe violations | axe rules | axe incomplete |
|---|---|---|---|---|---|
| OpenAI whisper-1 | 100 | - | 0 | - | 0 |
| OpenAI gpt-transcribe | 100 | - | 0 | - | 0 |
| OpenAI gpt-4o-transcribe-diarize | 100 | - | 0 | - | 0 |
| Deepgram Nova-3 | 100 | - | 0 | - | 0 |
| Google Gemini 3.5 Flash (via OpenRouter) | 100 | - | 0 | - | 0 |
| ElevenLabs Scribe v2 (via OpenRouter) | 100 | - | 0 | - | 0 |

All six pages score alike, so the audit does not separate the contenders. Gemini and ElevenLabs render 7 of the 8 agenda sections as headings ("6. Forward Calendar" is not found in either; whisper-1 is the same); Deepgram's page has all 8.

## Side-by-side excerpts

Excerpts are copied from each service's output unchanged, with one exception: gpt-transcribe marks speech that is cut off with a long dash, which is written here as `--`. Each window shows whatever segments start inside it, so a contender with long segments shows less: Gemini gives one start time per whole speaker turn (up to 237 s), so its second window starts at 01:00:18 and its third window is one segment that begins at 01:50:26. ElevenLabs has word-level timing and shows its sound cues, for example `[clears throat]` at 01:51:19. The Deepgram key-term variant appears only in the generated `results/full/REPORT.md`, which is local and untracked (`results/` is gitignored); it can be regenerated with `asr-transcription report`.

### Window starting 00:00:00 (120 seconds)

**OpenAI whisper-1**

```text
[00:00:00] Welcome to the October 21st OIC meeting. To get us started, did you all review
[00:00:10] the minutes from the last meeting? Yes. Any comments, questions? Motion to approve?
[00:00:20] Second. All in favor? Aye. All right, so the minutes of the last meeting, September 2nd,
[00:00:28] have been approved. Moving over to committee reports. Rex?
[00:00:34] Great. Starting with a $50 million investment to Notable Capital 10,
[00:00:40] $200 million to ARGA Emerging Markets Equity, $280 million to Brookfield Infrastructure Fund 6,
[00:00:49] $50 million to Brookfield Global Co-Invest, $75 million to FFL Capital Partners 6.
[00:00:56] That's all for OPERF, and on behalf of the Common School Fund, $10 million to Notable Capital 10,
[00:01:01] and $20 million to Brookfield Infrastructure Fund 6.
[00:01:05] Thank you, Rex. Okay, I'd like to invite Team Cain with the diversifying strategies to share the
[00:01:14] OPERF review. All right. Good morning, Chair Akinfore and council members.
[00:01:20] For the record, Tim Cain, Senior Investment Officer for the Diversifying Strategies Portfolio,
[00:01:32] or DSP, as you'll hear to us refer to it today. The next topic for discussion is the OPERF
[00:01:39] DSP Annual Review and Forward Plan, and I'm excited today to be joined by two new colleagues
[00:01:46] in presenting to you all. Ryan Lobdell, directly to my right, and Scott Wickiser,
[00:01:52] two down on my right. Both Ryan and Scott joined us in 2026, and this will be their first time
[00:01:57] presenting to the council today. We're also joined by two familiar faces from our Allborn
```

**OpenAI gpt-transcribe**

```text
[00:00:00] Welcome to the October 21st OIC meeting. To get us started, did you all review the minutes from the last meeting? Yes. Any comments, questions? Motion to approve. Second. All in favor? Aye. Right. So the minutes of the last meeting, September 2nd, have been approved. Moving over to committee reports. Rex. Hey, starting with a $50 million investment to Notable Capital 10, $200 million to Arga Emerging Markets Equity, $280 million to Brookfield Infrastructure Fund 6, $50 million to Brookfield Global Co-Invest, $75 million to FFL Capital Partners 6. That's all for OPERF, and on behalf of the Common School Fund, $10 million to Notable Capital 10 and $20 million to Brookfield Infrastructure Fund 6. Thanks, Rex. Okay. I'd like to invite Tim Kane with the Diversifying Strategies to share the OPERF review. All right. Good morning, Chair Akimpari and Council members. For the record, is Mike on? Can you hear me? Okay. Okay, great. All right. For the record, Tim Kane, Senior Investment Officer for the Diversifying Strategies portfolio, or DSP, as you'll hear us refer to it today. The next topic for discussion is the OPERF DSP annual review and forward plan, and I'm excited today to be joined by two new colleagues in presenting to you all, Ryan Lobdell directly to my right and Scott Wickeiser, two down on my right. Both Ryan and Scott joined us in 2026, and this will be their first time presenting to the Council today. We're also joined by two familiar faces from our Albourne consulting team, Steve Kennedy and Justin Deerling. So thank you for making the trip. For today's presentation, we have a lot of great content and updates to share. We hope you'll find them informative. We've also planned our remarks to allow plenty of time for discussion and Q&A at the end, but we'd very much welcome questions and direction along the way. So, with that, diving right into it. On page two, we have the agenda of the presentation mapped to the OIC investment beliefs. Orange shading signifies where the beliefs are featured prominently in our presentation. Asset allocation, capital market inefficiencies, and diversification beliefs are all featured prominently in today's presentation and serve to guide our portfolio construction and manager selection for this asset class. Turning next to the key takeaways from today's presentation. To quickly summarize, DSP continues to deliver on its objective of generating attractive and differentiated performance for OPERF. It does so with minimal sensitivity to other asset classes and with modest volatility and consistency. DSP has evolved and grown over its history. The most recent evolution toward an absolute return orientation for this portfolio began in late 2021, and that build-out and evolution has materially increased the diversification of this portfolio and the consistency of its return stream. Finally, there's a plan in place for continued portfolio enhancements and growth towards our strategic target for this asset class of 7.5%, and importantly now a built-out team, as you can see, to do that work. So touching on the team a bit, you see the structure here. The team buildout is arguably, in my opinion, one of the most exciting and important developments to report to the council today versus when I presented last year. As mentioned, Ryan and Scott joined this year, and their additions greatly enhanced the collective experience, network, and overall bandwidth of our team. Both Ryan and Scott bring over 15 years of diversified, strategies-focused investment experience, and both have really hit the ground running and made an immediate impact on this portfolio. You'll notice here we have one open role remaining for an investment analyst. We hope to fill that role soon. So this next slide, we attempted to kind of summarize the investment policy statement and the guidelines as they relate to DSP from IMB 1203 and IMB 1204. These investment objectives and guidelines serve as guardrails for risk management portfolio construction, ensuring the portfolio is properly diversified and is generating a return stream that is within expectations. We'll be touching on each of these elements in the remainder of the presentation, but to briefly summarize off the bat, DSP has a 7.5% target allocation. Its objective is to provide a diversified and differentiated return stream with low sensitivity to other asset classes, thereby enhancing OPERF's risk-adjusted returns. It seeks to achieve this return profile with consistency and modest volatility, thereby serving as a risk mitigator for OPERF as well. To deliver on this objective, DSP targets alpha-focused returns and is diversified across strategies, managers, asset classes, and geographies, to name a few of the dimensions of diversification. Liquidity is managed prudently, and much care is spent ensuring proper strategy, asset, and liability alignment. We do have a modest illiquidity budget, as you can see, which we use selectively and opportunistically to enhance returns and moderate risk. And so, with that, I'll next turn it over to Ryan Lobdell to take us through the strategies within DSP and the history and evolution of the portfolio. Ryan. Thanks, Tim. For the record, Ryan Lobdell, Investment Officer with Diversifying Strategies. So, the next few slides will review the focus of DSP, its strategy universe, how the portfolio has changed over time, and look at current portfolio diversification. So, first here, as Tim mentioned, the objective for diversifying strategies is to identify strategies and managers that produce alpha-oriented returns, which are uncorrelated to traditional assets and the rest of the OPERF asset classes. Here we show an example framework for understanding investment return components, highlighting alpha at the top as the focus of DSP. Alpha can be thought of, or referred to, as manager skill, and in a more formulaic sense, alpha is the excess returns that a manager produces above a benchmark that's not the result of taking additional market or style risk, such as value or momentum. At a very high level, attributes that allow investment managers to produce alpha can be thought of as either market timing or security selection skill, where market timing skill would be the ability to allocate to or away from an asset class or strategy. In anticipation of new or continuing market moves, and security selection skill being the ability to correctly identify over- or undervalued securities before the market comes to the same view. On slide seven, we highlight the four broad categories which DSP seeks to produce alpha: relative value, directional, equity long short, and event driven, each with an example trade and summary which I'll briefly highlight. First, on the top left, relative value strategies seek to profit from the mispricing of related securities across global market indices and/or individual securities. Thus, skill in this category is primarily the result of security selection. Next, directional strategies on the top right, the focus is generating returns through market timing skills, whereby they successfully anticipate market moves primarily across global market indices. On the bottom left, equity long short strategies, similar to relative value, exhibit their skill through security selection by taking long positions in undervalued securities and short positions in overvalued securities. And lastly, event driven strategies seek to profit from temporary mispricings in securities of companies undergoing significant corporate actions such as mergers or restructurings. Across DSP, managers either focus on one of these categories or invest across multiple of them. On slide eight, we see how the DSP has diversified across these categories over time, with notes on major milestones or evolutions for the portfolio. First, an allocation to DSP was first approved in 2011 as a subcomponent of the alternatives portfolio, which included both DSP and real assets. Since then, the DSP has increased. The target to the DSP has increased three times and most recently reaffirmed in September of this year at 7.5%. While the initial allocation and build-out was focused on risk premia, the portfolio began to undergo major changes in late 2021, which included both DSP and real assets being broken out into distinct allocations, the start of evolving the portfolio to an absolute return orientation and related changes to objectives, guidelines, and benchmark for the portfolio to match.
```

**OpenAI gpt-4o-transcribe-diarize**

```text
[00:00:00] Speaker A: Welcome to the October 21st OIC meeting.
[00:00:05] Speaker A: To get us started,
[00:00:07] Speaker A: did you all review the minutes from the last meeting?
[00:00:12] Speaker B: Yes.
[00:00:13] Speaker A: Any comments,
[00:00:14] Speaker A: questions,
[00:00:15] Speaker A: motion to approve?
[00:00:20] Speaker B: Second.
[00:00:21] Speaker A: All in favor?
[00:00:23] Speaker B: Aye.
[00:00:23] Speaker A: All right, so the minutes of the last meeting,
[00:00:26] Speaker A: September 2nd.
[00:00:27] Speaker A: of being approved.
[00:00:29] Speaker A: Moving over to committee reports.
[00:00:34] Speaker C: Starting with a $50 million investment to notable capital 10,
[00:00:39] Speaker C: $200 million to Arga Emerging Markets Equity,
[00:00:43] Speaker C: $280 million to Brookfield Infrastructure Fund 6,
[00:00:48] Speaker C: $50 million to Brookfield Global Co-Invest.
[00:00:52] Speaker C: $75 million to FFL Capital Partners 6.
[00:00:55] Speaker C: That's all for OPERF and on behalf of the Common School Fund,
[00:00:59] Speaker C: $10 million to Notable Capital 10 and $20 million to Brookfield Infrastructure Fund 6.
[00:01:05] Speaker A: Correct.
[00:01:07] Speaker A: Okay.
[00:01:08] Speaker A: I'd like to invite Team Kane with the diversifying strategies to share the OPERF review.
[00:01:17] Speaker D: All right. Good morning, Chair Acklin-Ferry and council members.
[00:01:19] Speaker D: For the record,
[00:01:22] Speaker D: is my account?
[00:01:22] Speaker D: Can you hear me okay?
[00:01:23] Speaker D: Okay, great.
[00:01:25] Speaker D: All right. For the record,
[00:01:27] Speaker D: Tim King,
[00:01:28] Speaker D: senior investment officer for the Diversifying Strategies Portfolio, or DSP, as you'll hear to us refer to it today.
[00:01:36] Speaker D: The next topic for discussion is the OPRF.
[00:01:39] Speaker D: ESP annual review and forward plan.
[00:01:42] Speaker D: And I'm excited today to be joined by two new colleagues in presenting to you all.
[00:01:48] Speaker D: Ryan Lobdell directly to my right and Scott Wickizer two down on my right.
[00:01:53] Speaker D: Both Ryan and Scott joined us in 2026 and this will be their first time presenting to the council today.
[00:01:59] Speaker D: We're also joined by two familiar faces from our all-born consulting team,
```

**Deepgram Nova-3**

```text
[00:00:00] Speaker 1: Welcome to the October
[00:00:02] Speaker 1: 21
[00:00:04] Speaker 1: OIC meeting.
[00:00:06] Speaker 1: To get us started,
[00:00:08] Speaker 1: did you all review
[00:00:10] Speaker 1: the minutes from the last meeting?
[00:00:12] Speaker 1: Yes.
[00:00:13] Speaker 1: Any comments, questions?
[00:00:17] Speaker 1: Motion to approve?
[00:00:20] Speaker 1: Second.
[00:00:21] Speaker 1: All in favor? Aye. Right. So the minutes of the last meeting, September 2,
[00:00:28] Speaker 1: have been approved.
[00:00:30] Speaker 1: Moving over to committee reports.
[00:00:33] Speaker 1: Rex?
[00:00:34] Speaker 2: Hey.
[00:00:35] Speaker 2: Starting with a $50,000,000
[00:00:37] Speaker 2: investment to Notable Capital Ten,
[00:00:40] Speaker 2: 200,000,000
[00:00:41] Speaker 2: to ARGA Emerging Markets Equity,
[00:00:44] Speaker 2: 280,000,000
[00:00:46] Speaker 2: to Brookfield Infrastructure Fund six,
[00:00:49] Speaker 2: 50,000,000 to Brookfield Global Co Invest,
[00:00:52] Speaker 2: 75,000,000
[00:00:53] Speaker 2: to FFL Capital Partner six.
[00:00:56] Speaker 2: That's all for OPERF. And on behalf of the Common School Fund, 10,000,000 to Notable Capital ten,
[00:01:01] Speaker 2: and 20,000,000 to Brookfield Infrastructure Fund six.
[00:01:05] Speaker 2: Rex?
[00:01:08] Speaker 1: K.
[00:01:09] Speaker 1: I'd like to invite team Kane with the diversifying strategies to share the
[00:01:14] Speaker 1: OPERF review.
[00:01:17] Speaker 3: Alright. Good morning, chair Akankari and council members. For the rec
[00:01:22] Speaker 3: is mic on? Can you hear me okay? Okay. Great.
[00:01:26] Speaker 3: Alright. For for the record, Tim Kain, senior investment officer for the Diversifying Strategies Portfolio or DSP,
[00:01:33] Speaker 3: as you'll hear to us refer to it today.
[00:01:36] Speaker 3: The next topic for discussion is the OPERF
[00:01:39] Speaker 3: DSP annual review and forward plan.
[00:01:42] Speaker 3: And I'm excited today to be joined by two new colleagues in presenting,
[00:01:47] Speaker 3: to you all, Ryan Lobdell,
[00:01:50] Speaker 3: directly to my right, and Scott Wickeiser,
[00:01:52] Speaker 3: two down on my right. Both Ryan and Scott joined us in 2026, and this will be their first time presenting to the council today.
[00:01:59] Speaker 3: We're also joined by two familiar faces from our Alborn consulting team, Steve Kennedy and Justin Deerling.
```

**Google Gemini 3.5 Flash (via OpenRouter)**

```text
[00:00:00] Chair Accuardi: Welcome to the October 21st OIC meeting.
[00:00:06] Chair Accuardi: To get us started, did you all review the minutes from the last meeting?
[00:00:12] Speaker 2: Yes.
[00:00:13] Chair Accuardi: Any comments, questions? Motion to approve?
[00:00:19] Speaker 3: Second.
[00:00:22] Chair Accuardi: All in favor?
[00:00:23] Speaker 2: Aye.
[00:00:24] Chair Accuardi: All right, so the minutes of the last meeting, September 2nd, have been approved.
[00:00:31] Chair Accuardi: Moving over to committee reports. Rex.
[00:00:35] Rex: All right. Um, starting with a $50 million investment to Notable Capital 10, 200 million to Arga Emerging Markets Equity, 280 million to Brookfield Infrastructure Fund VI, 50 million to Brookfield Global Co-Invest, 75 million to FFL Capital Partners VI. That's all for OPERF. And on behalf of the Common School Fund, 10 million to Notable Capital 10 and 20 million to Brookfield Infrastructure Fund VI.
[00:01:06] Chair Accuardi: Thank you, Rex.
[00:01:09] Chair Accuardi: Okay, I'd like to invite Tim Kane with the diversifying strategies to share the OPERF review.
[00:01:17] Tim Kane: All right. Good morning, Chair Accuardi and Council members. Uh, for the rec-
[00:01:21] Tim Kane: Is this mic on? Can you hear me okay? Okay, great.
[00:01:26] Tim Kane: All right, for the- for the record, Tim Kane, Senior Investment Officer for the Diversifying Strategies portfolio, or DSP, as you'll hear us refer to it today. The next topic for discussion is the OPERF DSP annual review and forward plan. And I'm excited today to be joined by two new colleagues in presenting, uh, to you all: Ryan Lobdell, directly to my right, and Scott Wickeiser, two down on my right. Both Ryan and Scott joined us in 2022, and this will be their first time presenting to the Council today. We're also joined by two familiar faces from our Albourne consulting team, Steve Kennedy and Justin Dierling. So, thank you for making the trip.
```

**ElevenLabs Scribe v2 (via OpenRouter)**

```text
[00:00:00] Speaker 1: Welcome to the October 21st OIC meeting. To get us started, did you all review the minutes from the last meeting? Yes. Any comments, questions?
[00:00:17] Speaker 1: Motion to approve.
[00:00:20] Speaker 1: Second. All in favor? Aye. Great. So the minutes of the last meeting, September 2nd, have been approved. Moving over to committee reports.
[00:00:32] [clears throat]
[00:00:33] Speaker 1: Rex?
[00:00:34] [clears throat]
[00:00:34] Speaker 2: Hey. Um, starting with a fifty million dollar investment to Notable Capital 10, two hundred million to ARGA Emerging Markets Equity, two hundred and eighty million to Brookfield Infrastructure Fund VI, fifty million to Brookfield Global Co-Invest, seventy-five million to FFL Capital Partners VI. That's all for OPERS. And on behalf of the Common School Fund, ten million to Notable Capital Ten and twenty million to Brookfield Infrastructure Fund VI.
[00:01:04] Speaker 1: Thanks, Rex. Okay. I'd like to invite Tim Kane with the diversifying strategies to share the OPERS review.
[00:01:17] Speaker 3: All right. Good morning, Chair Akhimiri and council members. Uh, for the rec... Is mic on? Can you hear me okay? Okay, great. All right. For, for the record, uh, Tim Kane, Senior Investment Officer for the Diversifying Strategies portfolio or DSP, as you'll hear to us refer to it today. The next topic for discussion is the OPERS DSP annual review and forward plan. And I'm excited today to be joined by two new colleagues in presenting, uh, to you all. Ryan Lobdell, directly to my right, and Scott Wickizer, two down on my right. Both Ryan and Scott joined us in twenty twenty-six, and this will be their first time presenting to the council today. We're also joined by two familiar faces from our Alboran consulting team, Steve Kennedy and Justin Deerling. So thank you for making the trip. Uh, for today's presentation, we have a lot of great content and updates to share. Uh, we hope you'll find them informative. We've also planned our remarks to allow
```

### Window starting 01:00:00 (120 seconds)

**OpenAI whisper-1**

```text
[01:00:01] been talking about a lot, at least during my tenure on OIC, has been what's the right premium,
[01:00:08] right? We talk a lot about the issue of the Russell 3000 plus three, right, that seems aggressive.
[01:00:18] and pretty hard to meet and is higher than many of our peers do, for example. So I will freely
[01:00:26] admit I came back from vacation Saturday night. I have not read the entire presentation today
[01:00:31] for today. So are you going to talk a little bit about how you think about picking a premium?
[01:00:39] Yeah, and we can just touch on it here shortly, but we do have a slide on private equity.
[01:00:43] Great. I'm happy to wait. I just want to put the question on the table because it is something I've
[01:00:49] thought about a fair amount. Yeah, we do look at past performance. We also look at our capital
[01:00:55] market assumptions, right? And so as part of the asset liability study, we had an expected return
[01:01:00] for private equity and expected return for public equity. And so we look at a mosaic of factors to
[01:01:06] determine what the right premium is. We also look at institutional practices as well, which range,
[01:01:12] tend to range from 2% to 3%. But it also has to translate back to, well, what were our assumptions
[01:01:18] in the liability study and how does that compare to actual performance? And ultimately, it results
[01:01:25] in that sort of analysis. The other factor we'll talk about on private equity is not only the
[01:01:30] premium, it's the reference point, right? Right now, you all use Russell 3000. If it's an opportunity
[01:01:37] cost, should we consider the MSCI ACWI? Because ultimately, you're invested in the global equity
[01:01:43] portfolio. And so there's going to be a number of factors we'll be discussing for the December
[01:01:49] meeting on that as well. That's a great question. All right. And so on the next page here,
[01:01:59] here we take, we apply the SAMURAI framework to OPERF's benchmarks. And on the left, you could
```

**OpenAI gpt-transcribe**

```text
[01:00:18] And pretty hard to meet, and is higher than many of our peers do, for example. So I will freely admit I came back from vacation Saturday night. I have not read the entire presentation for today. So are you going to talk a little bit about how you think about picking a premium? Yeah, and we can just touch on it here shortly, but we do have a slide on private equity. Okay, great. I'm happy to wait. I just want to put the question on the table because it is something I've thought about a fair amount. Yeah, we do look at past performance. We also look at our capital market assumptions, right? And so as part of the asset liability study, we had an expected return for private equity and expected return for public equity. And so we look at a mosaic of factors to determine what the right premium is. We also look at institutional practices as well, which tend to range from two to three percent. But it also has to translate back to, well, what were our assumptions in the liability study, and how does that compare to actual performance, and ultimately results in that sort of analysis. The other factor we'll talk about in private equity is not only the current premium, it's the reference point, right? Right now you all use Russell 3000. If it's an opportunity cost, should we consider the MSCI ACWI? Because ultimately you're invested in the global equity portfolio. And so there's going to be a number of factors we'll be discussing through for the December meeting on that as well. That's a great question. All right. And so on the next page here, here we apply the Samurai framework to OPERF's benchmarks. And on the left, you can see public equity and fixed income are all shaded in green, as the characteristics you would expect to have from traditional market indices. As we move to the right into private markets and into diversifiers, you see fewer of those green shaded boxes, and that's expected given what we discussed around private markets. I'm not going to focus on any given box here, but I did want to highlight that the quality of the benchmark is not determined by how many characteristics here are shaded green, but what matters most is if the benchmark aligns with the ultimate objective of your asset class while understanding the limitations that the benchmark has. So if we turn to the next page, here we bring it all together where we show OPERF's benchmark framework. And the top table here, we're highlighting three benchmarks that helps the OIC assess performance across different lenses. The first one being the reference portfolio, which is a traditional stock-bond portfolio, and that's really asking the big picture question that by moving beyond traditional stocks and bonds, have we been able to add value through diversifiers, through active management? The second benchmark is the policy benchmark, which reflects the council's approved asset allocation, and it measures how the portfolio has done relative to the policy index. But within the policy benchmark, it's built by asset class benchmarks, and those asset class benchmarks are there for us to measure: is the asset class performing in line with what's intended? Is it delivering what's intended in its role? And then the third one is peer universes, and that just goes a level deeper where we're assessing how did portfolio construction, did overall implementation add value. Now, the bottom table brings up another important factor, which is around time horizon. Now, you have some benchmarks that are good benchmarks to assess both short-term and long-term performance. But there are some benchmarks here on this list that may not be as useful over the short term to assess, such as the opportunity cost benchmark as well for private equity, as well as the real assets benchmark, where additional secondary benchmarks are useful to complement that long-term assessment. So these are all appropriate over the long term to assess the role of the asset class. But to help assess the short-term performance or short- to mid-term, medium-term performance, secondary benchmarks may be helpful, like peer universes, for example. So again, it's just a good understanding to assess what are the strengths and limitations. Any questions on that before we jump into each asset class? Just stating the obvious here, following your comments, if you looked at where the Xs are, these are asset classes that are also supposed to play a role as a long-term play in the portfolio. And so a fair amount of the discussion around benchmarks, at least in my own opinion, this is not an OIC-mandated opinion, but I've found to be difficult because really what matters to beneficiaries is absolute returns. And so we understand the role of benchmarks, and we understand what we're trying to attribute and justify in terms of skill and fees and so forth. But at the end of the day, it is absolute, and over the long run, very few short-term benchmarks are going to be helpful in understanding the risk premium or the risk inherent in a private equity strategy or real assets, for that matter. More of a statement, not a question. I think those points are great. And, you know, one question we've had over the last couple of years, or thinking about, you know, private equity has underperformed public equity, and a lot of institutional clients are asking, you know, how should we assess the success of this asset class, right? And again, it really speaks to a number of factors. One is really on an absolute return, like you just highlighted. You think about, well, what was our capital market assumption? What did we expect from private equity? And majority of institutional portfolios generated, you know, above 12, you know, strong double-digit performance historically over the long term. And so it's meeting that absolute return. That's what we expect. We didn't expect public equity to return 20%, right? And so it's really taking a step back and saying, did it perform in line with what we would expect? Then you move on to, well, how did it do relative to public equities over the long term to really justify taking that illiquidity? And then you compare, well, how did we do relative to implementation, and how did that compare to peer universe? So it really, you need to use multiple benchmarks to help complete the picture of the assessment. Great. Well, I will hand it off to Brandon to go over this. Thank you, Renee. So for the next section, we'll present the benchmark approach for each of the underlying asset classes to just better understand the thought process behind why the benchmark was used. First, beginning with the public markets and public equity. The current policy benchmark is the MSCI All Country World Investable Market Index. This is the broadest measure of public equities that covers approximately 99% of the investable stock market, with about 8,000 constituents across U.S., international developed, and emerging markets. You see the table on the right, as Renine alluded to in the beginning, Aon conducted a study of investment policy statements for 50 largest public funds in the U.S., and these are the results of this study. And you see in the top right table that the most commonly used benchmark for public funds that have public global equity exposure is the MSCI All Country World Investable Market Index. And then you can see the table on the left where we look at the properties of the benchmark, and consistent with a public market index, all of those underlying properties of the benchmark are valid. Hence, we believe this is the most appropriate measure for public equities. Next, staying in public markets, we have the fixed income asset class. The current policy benchmark is the Bloomberg Aggregate Bond Index. This is the broadest measure of the U.S. investment grade fixed income market, which includes U.S. Treasuries, investment grade credit, and agency mortgage-backed securities. You see the pie chart on the top that other, of about 1%, includes asset-backed securities. And similar to that of public equity, the Bloomberg Aggregate Bond Index is the most commonly used benchmark for public funds that have U.S. investment grade fixed income exposure. And again, similar to public equity, when we look at the table on the left, given it is a public market and easier to The benchmark public markets, you see that the Bloomberg Aggregate Bond Index, all of the underlying properties of that benchmark are valid. Now we'll get to what we consider more challenging benchmarking approaches with the alternatives and private markets. We start with private equity, and as Renine noted,
```

**OpenAI gpt-4o-transcribe-diarize**

```text
[01:00:05] Speaker E: has been what's the right premium,
[01:00:08] Speaker E: right?
[01:00:08] Speaker E: We talk a lot about the issue of the Russell 3000 plus three,
[01:00:13] Speaker E: right,
[01:00:14] Speaker E: that seems aggressive.
[01:00:18] Speaker A: and pretty hard to meet and is higher than many of our peers do,
[01:00:23] Speaker A: for example.
[01:00:24] Speaker A: So I will freely admit I came back from vacation Saturday night.
[01:00:28] Speaker A: I have not read the entire presentation today for today.
[01:00:35] Speaker A: Are you going to talk a little bit about how you think about picking a premium?
[01:00:39] Speaker B: Yeah, and we can just touch on it here shortly, but we do have a slide on our equity
[01:00:43] Speaker A: great.
[01:00:43] Speaker B: work.
[01:00:44] Speaker A: I'm happy to wait.
[01:00:45] Speaker A: I just want to put the question on the table because it is something I've thought about a fair amount.
[01:00:51] Speaker B: Yeah, we do look at past performance. We also look at our capital market assumptions,
[01:00:56] Speaker B: right?
[01:00:56] Speaker B: And so as part of the asset liability study,
[01:00:58] Speaker B: we had an expected return for private equity and expected return for public.
[01:01:02] Speaker B: public equity.
[01:01:02] Speaker B: And so we look at a mosaic of factors to determine what the right premium is. We also look at institutional practices as well, which range, tend to range from two to three percent.
[01:01:14] Speaker B: But it also has to translate back to, well, what were our assumptions in the liability study and how does that compare to actual performance and ultimately result in that sort of analysis.
[01:01:27] Speaker B: The other factor we'll talk about in private equity is not only the pure premium,
[01:01:31] Speaker B: it's the reference point,
[01:01:32] Speaker B: right?
[01:01:33] Speaker B: Right now, you all use Russell 3000.
[01:01:35] Speaker B: If it's an opportunity cost,
[01:01:37] Speaker B: should we consider the MSCI ACWI? Because ultimately you're invested in the global equity portfolio.
[01:01:43] Speaker B: And so there's going to be a number of factors we'll be discussing for the December meeting on that as well.
[01:01:51] Speaker B: That's a great question.
[01:01:54] Speaker B: All right.
[01:01:56] Speaker B: And so on the next page here,
[01:01:59] Speaker B: here we take, we apply the samurai framework to OPRF's benchmarks.
```

**Deepgram Nova-3**

```text
[01:00:06] Speaker 4: has been what's the right premium? Right? We talk a lot about
[01:00:11] Speaker 4: the the issue of the Russell 3,000 plus three,
[01:00:14] Speaker 4: right, that that
[01:00:16] Speaker 4: seems aggressive
[01:00:18] Speaker 4: and pretty hard to meet and is higher than many of our peers
[01:00:23] Speaker 4: do, for example. So
[01:00:26] Speaker 4: I will freely admit, I came back from vacation Saturday night. I have not read the entire presentation today... For today.
[01:00:33] Speaker 4: So
[01:00:34] Speaker 4: are
[01:00:35] Speaker 4: you gonna talk a little bit about how you think about picking a premium?
[01:00:39] Speaker 11: Yeah. And we can just touch on it here shortly, but we do have a slide on private equity where I'm happy to I'm happy to wait. I just wanna put the question on the table because it is something I've thought about a fair amount. Yeah. We do look at past performance. We also look at our capital market assumptions. Right? And so as part of the asset liability study,
[01:00:58] Speaker 11: we had an expected return for private equity and expected return for public equity.
[01:01:03] Speaker 11: And so
[01:01:04] Speaker 11: we look at a mosaic of factors to determine what the right premium is. We also look at institutional practices as well, which ranged... Tend to range from two to 3%.
[01:01:14] Speaker 11: But it also has to translate back to, well, what were our assumptions in the liability study, and how does that compare to actual performance?
[01:01:22] Speaker 11: And,
[01:01:23] Speaker 11: ultimately, results in that sort of analysis.
[01:01:27] Speaker 11: The other factor we'll talk about in private equity is not only the pure premium, is it the... It's the reference point. Right? Right now, you all use Russell 3,000.
[01:01:36] Speaker 11: If it's an opportunity cost,
[01:01:38] Speaker 11: what... Should we consider the MSCI ACWI? Because, ultimately, you're invested in the global equity portfolio. And so there's gonna be a number of factors we'll be discussing
[01:01:47] Speaker 11: through... For the December meeting on on that as well.
[01:01:51] Speaker 11: That's a great question.
[01:01:55] Speaker 11: Alright.
[01:01:57] Speaker 11: And so on the next page here,
```

**Google Gemini 3.5 Flash (via OpenRouter)**

```text
[01:00:18] Speaker 1: And pretty hard to meet, and is higher than many of our peers do, for example. So, I- I will freely admit I came back from vacation Saturday night. I have not read the entire presentation today for today. Um, so are you going to talk a little bit about how you think about picking a premium?
[01:00:38] Reneen: Yeah, and we can just touch on it here shortly, but we do have a slide on private equity where we can-
[01:00:45] Speaker 1: Okay, great. I'm happy to- I'm happy to wait, I just want to put the question on the table, because it is something I've thought about a fair amount.
[01:00:51] Reneen: Yeah. Uh, we do look at past performance. We also look at our capital market assumptions, right? And so as part of the asset liability study, we had an expected return for private equity and expected return for public equity. And so, we look at a mosaic of factors to determine what the right premium is. We also look at institutional practices as well, which range- tend to range from 2% to 3%. Uh, but also it has to translate back to well what were our assumptions in the liability study, and how does that compare to actual performance, uh, and uh, ultimately results in that sort of analysis. The other factor we'll talk about in private equity is not only the premium, is the- it's the reference point, right? Right now, you all use Russell 3000. If it's an opportunity cost, should we consider the MSCI ACWI because ultimately, you're invested in the global equity portfolio. And so there's going to be a number of factors we'll be discussing through- for the December meeting on- on that as well. But that's a great question.
[01:01:55] Reneen: All right. And so on the next page here, here we take uh, we apply the SAMRI framework to OPERF's benchmarks. And on the left, you can see public equity and fixed income are all shaded in green uh, as the- as the characteristics you would expect to have from traditional market indices. As we move to the right into private market- markets and into diversifiers, you see fewer of those green-shaded boxes. And that's expected given what we discussed ar- around private markets. I'm not going to focus on any given box here, but I did want to highlight that the quality of the benchmark is not determined by how many uh, characteris- characteristics here are shaded green, but what matters most is what is if the benchmark aligns with the ultimate objective of your asset class while understanding the limitations that the benchmark has. So if we turn to the next page, here we bring it all together where we show OPERF's benchmark framework. Um, and the top table here we're highlighting three benchmarks that helps the OIC assess performance across different lenses. The first one being the reference portfolio, which is a traditional stock-bond portfolio, and that's really asking the big-picture question that by moving beyond traditional stocks and bonds, are we- have we been able to add value through diversifiers, through active management? The second benchmark is the policy benchmark, which- which reflects the Council's approved asset allocation and it measures how the portfolio is done relative to the policy index. But within the policy benchmark we- we- it's built by asset class benchmarks. And that- those asset class benchmarks are there for us to measure, is the asset class performing in line with what's intended? Are they- is it delivering what's intended in its role? And then uh, the third one is peer universes, and that just goes a- a level deeper where we're assessing how uh, did portfolio construction, did overall implementation add value? Now, the bottom table brings up another important factor, which is around time horizon. Now, you have some benchmarks that are good benchmarks to assess both short-term and long-term performance. But there are some benchmarks here on this list that may not be as useful over the short term to assess, such as the opportunity cost benchmark, as well for private equity as well as the real assets benchmark um, where additional secondary benchmarks are useful to complement that long-term assessment. So these are all appropriate over the long term to assess the role of the asset class. But to help assess the short-term performance, or short-to-medium-term performance, uh, secondary benchmarks may be helpful, like peer universes, for example. So again, it's just a good rep- understanding to assess um, what are the strengths and limitations. Any questions on that before we jump into each asset class?
```

**ElevenLabs Scribe v2 (via OpenRouter)**

```text
[01:00:00] Speaker 6: And one of the questions that we've been talking about a lot, at least during my tenure on OIC, has been, what's the right premium, right? We talk a lot about the, the issue of the Russell 3000 plus three, right? That, that seems aggressive
[01:00:18] Speaker 1: And pretty hard to meet, and is higher than many of our peers do, for example. So I, I will freely admit, I came back from vacation Saturday night. I have not read the entire presentation today, for today. Um, so i- are you gonna talk a little bit about how you think about picking a premium?
[01:00:39] Speaker 2: Yeah, and we can just touch on it here shortly, but we do have a slide on private equity we can tackle-
[01:00:43] Speaker 1: Okay, great. I'm happy to, I'm happy to wait. I just wanna put the question on the table because it is something I've thought about a fair amount.
[01:00:51] Speaker 2: Yeah. Uh, we do look at past performance. We also look at our capital market assumptions, right? And so as part of the asset liability study, we had an expected return for private equity and expected return for public equity. And so we look at a mosaic of factors to determine what the right premium is. We also look at institutional practices as well, which range t- tend to range from 2 to 3%. Uh, but it also has to translate back to, well, what were our assumptions in the liability study and how does that compare to actual performance? Uh, and, uh, ultimately it results in that sort of analysis. The other factor we'll talk about on private equity is not only the pu- premium, is it, the, it's the reference point, right? Right now you all use Russell 3000. If it's an opportunity cost, what, should we consider the MSCI ACWI, because ultimately you're invested in the global equity portfolio. And so there's gonna be a number of factors we'll be discussing through Dec- for the December meeting on, on that as well.
[01:01:51] Speaker 2: That's a great question.
[01:01:55] Speaker 2: All right. And so on the next page here,
```

### Window starting 01:50:00 (120 seconds)

**OpenAI whisper-1**

```text
[01:50:04] And I just think it's important to be really clear about that, and I see a bunch of people nodding about that.
[01:50:12] So I just want to put that on the record to say let's be clear about what we're actually saying here.
[01:50:19] We're making the best choice we can in this context.
[01:50:25] I'm technically deficient here, and I want to affirm that, but also affirm the presentation that our partners at AON had done.
[01:50:33] And I think they made it very clear that in the overall scheme of things that no benchmark is perfect.
[01:50:42] That's why in several responses to comments and questions from the council,
[01:50:49] they said that is why we are proposing and suggest and recommend a secondary benchmark, which is attributed.
[01:50:58] I think one of the things that gets lost in all this, again, is that benchmarks should be aligned not only with the asset class and whatever you're measuring in that performance,
[01:51:11] but also what does the team find useful in helping them understand how they're tracking.
[01:51:20] We do have recommendations like the real assets where it may not be perfect, and you could argue that you can take a weighted of publicly traded infrastructure.
[01:51:33] This is an example. I'm not saying we're doing this and or should do this.
[01:51:38] I'm just making another point that if you took real assets and did a weighted index of publicly traded infrastructure and commodities,
[01:51:48] commodity ETFs, 30 percent, 70 percent, as it is allocated currently in the portfolio in that real asset category, that will be useful internally for their assessment.
```

**OpenAI gpt-transcribe**

```text
[01:50:24] I'm technically deficient here, and I want to affirm that, but also affirm the presentation that our partners at Aon had done. And I think they made it very clear that in the overall scheme of things, that no benchmark is perfect. That's why, in several responses to comments and questions from the council, they said that is why we are proposing and suggest and recommend a secondary benchmark, which is attributed. I think one of the things that gets lost in all this, again, is that benchmarks should be aligned not only with the asset class and whatever you're measuring in that performance, but also what does the team find useful in helping them understand how they're tracking. We do have recommendations like the real assets, where it may not be perfect, and you could argue that you can take a weighted of publicly traded infrastructure. This is an example. I'm not saying we're doing this and/or should do this. I'm just making another point that if you took real assets and did a weighted index of publicly traded infrastructure and commodities, commodity ETFs, 30%, 70%, as it is allocated currently in the portfolio in that real asset category, that will be useful internally for their assessment. However, the recommendation of CPI plus whatever premium is also useful because when we go publicly. To compare ourselves with other systems, that's the benchmark that's commonly used. And whether it's right or wrong or appropriate, it still is a useful purpose for apples-to-apples comparison with our peers. And so the broader point in all this is that while the benchmarks are not perfect, they serve different purposes in different contexts. And one of them should be, one, what is useful internally for the OST staff, and then, two, what is useful for comparing in terms of absolute performance with our peers in other state systems, and then in terms of what is going to be commonly used for just overall relative performance. And so there's different things, and I would just say that hopefully in my rambling that I've affirmed both what you've said and what Brendan and Renina have said. Yeah, thank you, Madam Chair. So on this forward-looking calendar, should it say something about benchmarks and our policy book, or I'm not seeing that here in our December. I think that will be baked into the-- Is that in the operations review? I see an operations review. I see fixed income. I see OPERF performance. Not in there. Thank you. I want to say thank you for those comments. And again, I think it was Tim's slide that said investment management is part art, part science. And, you know, just a reminder, we are a policy-setting council. We are working, like you said, Treasurer, with the best that we have. And so-- I appreciate that we are wrestling with these questions, and if we sat back and we were comfortable and lax about what we're doing, that would actually be a terrible thing. So I think let's keep feeling that pressure and continue to push ourselves as a council and stay accountable to our beneficiaries. All right, and moving on to the last section of the meeting, which is public comments. We have two public comments today. We have Mike Powers and Steve Demarest. If there's anyone else who wanted to speak but you didn't write, let me know. Please come up to the podium. So just a TS up, this portion of the agenda provides public members in attendance the opportunity to address the council. Comments made or topics raised during the public comment period may be added to a future agenda at the discretion of the council. No discussion or action can be taken on non-agenda items at this meeting. This is not an opportunity for open dialogue between attending public members and the council. We have allotted both of you three minutes, so please be mindful of this time, and I will stop you at the three-minute mark. You'll hear the alarm. Please introduce yourselves and the organization you're with before you get going. Calling for transparency in OPERF investments and for a transition from carbon-intensive investments to clean energy assets. OPERF's private equity portfolio is a barrier to realizing those policies. While investments with private equity asset managers are public information, the details of funds invested in are not. Ideally, PERS members and beneficiaries should be able to identify, evaluate, and discuss the risks of their investments because of the conditions of private equity investments, they cannot fully do so. Therefore, there is a heightened imperative that the OIC and investment staff, on acting on behalf of beneficiaries, demand clear and complete information before investing in private equity funds. This imperative is made all the more acute by the private equity stakeholder projects report showing that many firms do not fully disclose their fossil fuel exposure, emissions, or plans for moving toward cleaner energy. While the PESP report cannot identify which funds include OPERF investments, the report found that most of the private equity funds studied, including those managing OPERF investments, have made limited progress on climate goals, transition planning, and transparency. PERS members and beneficiaries are relying upon OIC to set high standards for the firms it invests with and reduce investments in firms that fail to meet those standards. Many of the firms in the report own pipelines, oil and gas infrastructure, and fossil fuel power plants. OIC must consider whether these investments are prepared for the future economy. Oregon workers deserve investments that are positioned for long-term growth, not industries facing growing risk and uncertainty. I thank the OIC members for their service and Treasury's investment staff for their hard work, and thank you for the opportunity to comment. Those are my prepared remarks. I'm going to use my available time to make some off-the-cuff remarks regarding benchmarks, if I may. I encourage OIC to preserve benchmarks to reflect the purpose of the asset class and not to drift into benchmarks that are simply convenient for the class. That's all. Thank you. Chair Akintore, Treasurer Steiner, and members of the Oregon Investment Council, my name is Mike Powers, and I'm an advocate with our union, SEIU Local 503. Thank you for the opportunity to provide public comment. We thank the OIC and the Treasury for your hard work on behalf of our members. I know that we agree that the Oregon Public Employee Benefit Fund, OPERF, investments should help provide strong, lasting returns for retirees without adding avoidable financial risks. This is why the 2026 Private Equity Climate Risk Scorecard deserves your serious consideration. It studied 20 private equity firms that manage $7.3 trillion. Critically, the report found that the typical oil and gas fund returned only 2% more than investors put in. After inflation, investors lost money on average. OPERF has investments in 11 of the 20 firms studied. These findings raise serious questions about whether these investments offer the lasting value our retirees need and whether they should be included in the OPERF portfolio. Climate change already brings higher costs from fires, floods, storms, insurance, damage to roads and other infrastructure. These costs impact our communities, the economy, and OPERF investment returns. While private equity firms have large fossil fuel holdings, they often share very little information about them. The scorecard gives us a clear picture of these investments and their possible impacts. We ask the Council and investment staff to review whether private equity investments in fossil fuels serve OPERF and its members. The Council should set clear climate and transition standards for investment managers, expect them to make real progress, and reduce investments with managers that fall short. Workers and retirees deserve a pension fund that plans for climate risks and protects their retirement security. Thank you for your consideration. Thank you both for your remarks, and with that, that concludes our October 21st meeting. So thank you all, and have a great rest of your week.
```

**OpenAI gpt-4o-transcribe-diarize**

```text
[01:50:06] Speaker A: I just think it's important to be really clear about that. And I see a bunch of people nodding about that.
[01:50:12] Speaker A: So I just want to put that on the record to say, let's be clear about what we're actually saying here.
[01:50:19] Speaker A: We're making the best choice we can in this context.
[01:50:25] Speaker A: I'm technically deficient here,
[01:50:26] Speaker A: and I want to affirm that but also affirm the presentation that our partners at Aon had done.
[01:50:33] Speaker A: And I think they made it very clear that in the overall scheme of things that no benchmark is perfect.
[01:50:42] Speaker A: That's why in several responses to comments and questions from the council,
[01:50:48] Speaker A: they said that is why we are proposing.
[01:50:51] Speaker A: and suggest and recommend a secondary benchmark,
[01:50:55] Speaker A: which is attributed,
[01:50:57] Speaker A: I think one of the things that gets lost in all this, again,
[01:51:00] Speaker A: is that benchmarks should be aligned not only with the asset class and whatever you're measuring in that performance,
[01:51:11] Speaker A: but also what does the team find useful in helping them understand how they're tracking.
[01:51:18] Speaker A: Um,
[01:51:19] Speaker A: we do have recommendations like the real assets,
[01:51:24] Speaker A: uh,
[01:51:25] Speaker A: where it may not be perfect and you could argue that you can take a weighted of publicly traded infrastructure.
[01:51:33] Speaker A: This is an example. I'm not saying we're doing this and,
[01:51:37] Speaker A: or should do this.
[01:51:38] Speaker A: I'm just making another point that if you took real assets and did a weighted.
[01:51:44] Speaker A: index of publicly traded infrastructure and commodities,
[01:51:48] Speaker A: commodity ETFs, 30% to 70% as it is allocated currently in the portfolio in that real asset category.
[01:51:56] Speaker A: That will be useful internally for their assessment.
```

**Deepgram Nova-3**

```text
[01:50:04] Speaker 4: And
[01:50:06] Speaker 4: I just think it's important to be really clear about that, and I see a bunch of people nodding
[01:50:12] Speaker 4: about that. So I just wanna put that on the record to say,
[01:50:16] Speaker 4: let's be clear about what we're actually saying here. We're making the best choice we can in this context.
[01:50:24] Speaker 10: I'm
[01:50:25] Speaker 10: technically deficient here.
[01:50:27] Speaker 10: And I wanna affirm that, but also affirm the presentation that our partners at Aon
[01:50:33] Speaker 10: had done. And
[01:50:35] Speaker 10: I think they made it very clear that
[01:50:38] Speaker 10: in in the overall scheme of things that no benchmark is perfect. That's why. And in several
[01:50:45] Speaker 10: responses
[01:50:45] Speaker 10: to comments and questions from the the council,
[01:50:49] Speaker 10: they said that is why we are proposing and suggest and recommend
[01:50:54] Speaker 10: a secondary benchmark,
[01:50:56] Speaker 10: which is is attributed.
[01:50:58] Speaker 10: I think one of the things that gets lost in all this, again, is that
[01:51:03] Speaker 10: benchmarks
[01:51:05] Speaker 10: should be
[01:51:06] Speaker 10: aligned not only with the asset class and and whatever you're measuring in that performance,
[01:51:12] Speaker 10: but also
[01:51:13] Speaker 10: what does the team
[01:51:14] Speaker 10: find useful in helping them understand how they're tracking.
[01:51:20] Speaker 10: We do have
[01:51:22] Speaker 10: recommendations like the real assets,
[01:51:25] Speaker 10: where it may not be perfect,
[01:51:28] Speaker 10: and you could argue that you can take
[01:51:31] Speaker 10: a weighted of publicly traded infrastructure.
[01:51:34] Speaker 10: This is an example. I'm not saying we're doing this and or should do this. I'm just making another point that if you took real assets and did a weighted
[01:51:44] Speaker 10: index of publicly traded infrastructure and commodities,
[01:51:48] Speaker 10: commodity ETFs,
[01:51:50] Speaker 10: 30%, 70% as it is allocated currently in the portfolio in that real asset category,
[01:51:57] Speaker 10: that will be useful
[01:51:59] Speaker 10: internally
```

**Google Gemini 3.5 Flash (via OpenRouter)**

```text
[01:50:26] Treasurer Read: I'm technically deficient here. Um, and I want to affirm that but also affirm the presentation that our partners at Aon had done and, um, I think they made it very clear that in, in the overall scheme of things, that no benchmark is perfect. That's why, in several responses to comments and questions from the, the council, they said that is why we are proposing and suggest and recommend a secondary benchmark, uh, which is, is a tribute. I think one of the things that gets lost in all this, again, is that, um, benchmarks should be aligned not only with the asset class and, and whatever you're measuring in that performance, but also, what is the team finding useful in helping them understand how they're tracking. Um, we do have recommendations like the real assets, uh, where it may not be perfect, and you could argue that you can take a weighted of publicly traded infrastructure. This is an example, I'm not saying we're doing this, and, or should do this. I'm just making another point. That if you took real assets and did a weighted index of publicly traded infrastructure and commodities, commodity ETFs, 30% 70% as it is allocated currently in the portfolio in that real asset category, that will be useful internally for their assessment. However, the recommendation of CPI plus whatever premium is also useful because when we go publicly to compare ourselves with other systems, that is that's the benchmark that's commonly used and whether it's right or wrong, or appropriate, it still is a useful purpose for apples-to-apples comparison with our peers. And so, the broader point in all this is that while benchmarks are not perfect, they serve different purposes in different contexts. And one of them should be, one, what is useful internally for, uh, the, the OST staff, and then, two, what is useful for comparison in terms of absolute performance with our peers in other state systems, and then in terms of what is commonly, what is going to be commonly used for just overall relative performance. And so there's different things. And I would just say that hopefully, in my rambling, that I've affirmed both what you've said and what our, what Brendon and, and, and Renine have said.
```

**ElevenLabs Scribe v2 (via OpenRouter)**

```text
[01:50:25] Speaker 1: I'm technically deficient here. Um, and I wanna affirm that, but also affirm the presentation that our partners at Aon had done, and, um, I think they made it very clear that in, in the overall scheme of things, that no benchmark is perfect. That's why in several responses to comments and questions from the, the council, they said that is why we are proposing and suggest and recommend a secondary benchmark, uh, which is, is attributed. The... I think one of the things that gets lost in all this, again, is that, um, benchmarks should be aligned not only with the asset class and, and whatever you're measuring in that performance, but also what does the team y- find useful in helping them understand how they're tracking. Um,
[01:51:19] [clears throat]
[01:51:20] Speaker 1: we do have recommendations like the real assets, uh, where it may not be perfect, and you could argue that you can take a, a weighted of publicly traded infrastructure. This is an example. I'm not saying we're doing this and-- or should do this. I'm just making another point that if you took real assets and did a weighted index of publicly traded infrastructure and commodities, commodity ETFs, thirty percent, seventy percent, as it is allocated currently in the portfolio in that re-real asset category, that will be useful internally for as- their assessment. However, the recommendation of CPI plus whatever premia is also useful because when we go publicly to compare ourselves with other systems, that is, that's the benchmark that's commonly used. And whether it's
```

## Reviewer scores (1 to 5, from scoring/rubric.md)

Scores come from reading the transcripts, not from the statistics tables. Each one is backed by examples below and, in more detail, in scoring notes recorded in the repository history. Times are hours:minutes:seconds into the recording. gpt-transcribe returned no timestamps, so its examples are located by matching text against the other contenders. "Right" and "wrong" for a name mean matching or differing from the published minutes and agenda; for ordinary words they mean agreeing or differing from the other transcripts. Nothing was checked against the audio.

| Contender | Completeness | Speakers | Names and jargon | Sound cues | Readability | Total (of 25) | Notes |
|---|---|---|---|---|---|---|---|
| OpenAI whisper-1 | 3 | 1 | 2 | 1 | 3 | 10 | One sentence looped three times at 01:33:22 to 01:33:48, in place of a passage the other contenders have; no speaker labels; many name and word differences from the minutes |
| OpenAI gpt-transcribe | 5 | 1 | 3 | 1 | 3 | 13 | Closest to the published minutes on names in the sampled passages of the four earlier contenders, but no timestamps or speakers: each 10-minute part is one paragraph of about 1,500 words |
| OpenAI gpt-4o-transcribe-diarize | 5 | 3 | 2 | 1 | 3 | 14 | Has turns and speaker letters, but letters restart every 10 minutes and swap within a part; Names score 2, the lowest, level with whisper-1 (it was sent no key terms); long unpunctuated stretches |
| Deepgram Nova-3 | 5 | 4 | 3 | 1 | 4 | 17 | Speaker numbers that hold for the whole meeting; keeps false starts and writes some numbers as words; no sound cues |
| Google Gemini 3.5 Flash | 5 | 3 | 3 | 3 | 3 | 17 | Real names and 12 sound cues, but names are inconsistent or invented ("Chair Accuardi", "Treasurer Read", "Ryan Kane"), start times are per speaker turn only (11 turns run over two minutes with no stamp inside), and two year errors; 7 of the 12 cues are silences the prompt asked for. Readability 3 is borderline: an independent reviewer scored it 4, which would make the total 18; second place between Deepgram (17) and Gemini (17, or 18 at Readability 4) is a toss-up either way, and ElevenLabs stays first at 19 (see the Recommendation) |
| ElevenLabs Scribe v2 | 5 | 3 | 3 | 4 | 4 | 19 | Word-level timestamps, short turns and 16 sound cues, but speaker labels restart in every chunk (the first speaker of each chunk is always "Speaker 1") and "OPERS" for OPERF six times |

Four of the scores were re-read against the rubric anchors after a review (all four changed). Where an anchor's wording fits, it is quoted; where none does, the reason is given: gpt-transcribe Names 4 to 3 (names are often wrong: Wickizer, Deierling, McCreary and Olineck are missed, "Allborn" appears three times and SAIF is written "SAFE" 11 times against 8); diarize Speakers 2 to 3 (labels exist but swap and restart, which is the 3 anchor word for word); diarize Completeness 4 to 5 (alignment found no difference from gpt-transcribe, which scores 5, so the one-point gap could not be justified; its garbled phrases are wrong words, not missing or added passages); gpt-transcribe Readability 2 to 3 (the 3 anchor, "punctuated but poorly broken up", describes its 1,500-word paragraphs; see its note). The Gemini and ElevenLabs scores were set once, on the same rubric and with the same kind of evidence (passages in the three review windows, the chunk joins, the held-out terms, the cue lines and an automated alignment against Deepgram); an independent reviewer who scored the two new contenders from the rubric before seeing these scores agreed on 9 of the 10 cells and differed on one: Gemini Readability (4 against 3 here). Scores of 4 for ElevenLabs on Sound cues and Readability have no exact rubric anchor (the rubric names 1, 3 and 5); the reason for each is in its note. The order of places 4 and 5 (diarize and gpt-transcribe) is within the margin of scorer judgment; see the Recommendation.

Delivery (page structure, language, contrast, skip link, reflow) was scored by the automated audit and is not re-scored here: all six pages scored 100 in Lighthouse with no axe violations. Those tools cannot judge whether the words are right, who is speaking, or whether a 1,500-word paragraph is usable, which is why the scores above differ so much while the audit results are identical.

### Score notes

**OpenAI whisper-1**

- Completeness 3. At 01:33:22, 01:33:38 and 01:33:48 the same sentence ("The fund was formed under 656. It's operationally controlled by the safe corporation...") appears three times. The other five services have one copy followed by a different sentence about governance ("the Oregon Investment Council formulates policy... INB 1001... 1002"), which whisper-1 dropped. At 00:48:58 it has a phrase present only in whisper-1 and absent from the other five ("to make sure that we're not, you know, we're not, you know"); nothing was checked against the audio. At 00:01:20 it leaves out a microphone check ("is mic on? Can you hear me okay?") that the other five kept (diarize garbles it).
- Speakers 1. No labels. Speaker changes are invisible: at 00:41:05 "Thank you for the questions." is followed at 00:41:10 by a different person with nothing to mark the change.
- Names and jargon 2. The presenter Tim Kane is "Tim Cain" (00:01:20) and "Team Cain" (00:01:05); the chair, Akintore in the minutes, is "Akinfore" and "Aikentor"; the consultant Albourne is "Allborn" throughout; Wickizer is "Wickiser"; Jalajel is "Jalajul"; SAIF is "safe" or "SAFE". Ordinary words that change the meaning also differ from the other five services (and, for "SEIU", from the minutes): "capital marketing efficiencies" for "capital market inefficiencies" (00:02:39), "CPI plus agreement" for "CPI plus a premium" (01:20:26), "organs" for "Oregon's" (01:33:07), "SCIU" for "SEIU" (01:57:49). Matching the minutes: Lobdell, Kennedy, Steiner, McCreary, Patterson, Howard.
- Sound cues 1. None.
- Readability 3. Punctuated and lightly cleaned of false starts, with a timestamp every few seconds, but lines break mid-sentence (00:00:00 "did you all review" continues at 00:00:10 "the minutes from the last meeting?"), and there are 1,171 short lines with no grouping by speaker.

**OpenAI gpt-transcribe**

- Completeness 5. A word-by-word alignment against Deepgram and the other earlier contenders found no missing or added stretch of 10 or more words, no looped lines and no text over silence. Cut-off speech is marked with a dash (for example "can we go back to--" near 01:20:20). This was not checked against the audio.
- Speakers 1. No labels, and speaker changes run on inside one paragraph. Near 00:41:05 the presenter's "Thank you for the questions." runs straight into a council member's "Tim, Scott, Ryan, thank you for the presentation".
- Names and jargon 3. Closest to the published minutes in the sampled passages and in the spot-check table (17 of the 21 terms appear, against 13 to 14 for the other three earlier contenders; Gemini and ElevenLabs also show 17, so it is level with them, not ahead): of the four earlier contenders the only one with "Tim Kane" both times (Gemini and ElevenLabs also have it both times), "Diversifying Strategies" in Ryan Lobdell's introduction (whisper-1, diarize and Deepgram wrote "Diverse Bank Strategies"; Gemini also has "Diversifying Strategies" there and ElevenLabs "Diversified Strategies"), "Jalajel", "Akintore" (once; no other contender has that spelling), "Albourne" (four times, as in Gemini) and "SAIF" (eight times), plus "OPERF", "ORS 656", "SEIU" and "capital market inefficiencies". It is not consistent: the chair is also "Akimpari", Albourne is also "Allborn" (three times), SAIF is also "SAFE" (11 times), and Wickizer, Deierling and McCreary differ from the minutes ("Wickeiser", "Deerling", "McCrary"); Olineck appears in none of the four. Names are often wrong, which is the rubric's 3 anchor, and 4 has no anchor of its own: it would need most names right, and here about half carry an error. The scale cannot show that it is still ahead of the other three earlier contenders on names.
- Sound cues 1. None.
- Readability 3. The rubric's 3 anchor is "punctuated but poorly broken up", and that describes this output: sentences and capitals are clean, but the service returned no timestamps, so each of the 12 parts is a single paragraph of 1,294 to 1,619 words under a heading such as "Part starting at 01:30:28". It lacks what the 5 anchor asks for (clean turns and timestamps), which keeps it below 4, but the anchors give no reason for 2 on punctuated text, and the missing speaker turns are already scored under Speakers (1). It was first scored 2 for the missing timestamps and turns, and moved to 3 on re-reading. A reader still cannot tell who is speaking or find a moment in the meeting.

**OpenAI gpt-4o-transcribe-diarize**

- Completeness 5. No dropped passage was found by alignment, and the one repeated sentence ("Hence that liquidity premium of 50 basis points", 01:16:05) is also in Deepgram, so it is probably in the audio (not checked). The same alignment found no stretch of 10 or more words missing or added in gpt-transcribe either, so the two score alike. Several phrases are garbled in ways that change the sense: "September 2nd. of being approved" (00:00:26), "is my account?" for "is mic on?" (00:01:22), "The next topic for discussion is the OPRF. ESP annual review" (00:01:36), and a stray one-word turn "corporate" at 01:43:44. These are wrong words, not missing or added passages, so they are not counted against Completeness; the rubric has no separate score for ordinary-word errors.
- Speakers 3. Letters exist but are not reliable: labels that exist but swap or restart are word for word the rubric's 3 anchor (the 1 anchor is "no labels"). They restart in each 10-minute part (the chair is Speaker A at 00:00:00, Speaker E at 00:51:57 and Speaker C at 02:00:14). They change mid-sentence at part boundaries (Ryan Lobdell goes from Speaker D to Speaker A at 00:09:59; Justin from C to A at 00:30:24). They also swap inside a part: Speaker D is both Tim Kane and Ryan Lobdell in the first part (00:06:30), Speaker B is Tim Kane at 00:40:05 and a council member at 00:41:10, and Speaker B is the chair at 01:32:11 and Jamie McCreary at 01:32:33.
- Names and jargon 2. "Chair Acklin-Ferry" (00:01:17), "Tim King" (00:01:27), "Brian Lobdell" (00:06:30), "Renee Gelagio" for Jalajel (00:52:14), "Thanks, Sue" for Steve (00:30:38), "OIT to reserve benchmarks" for "OIC to preserve benchmarks" (01:57:29). It wrote "OPRF" 18 times and "OPERF" only twice. Of the four earlier contenders it is the only one with "Wickizer" matching the minutes (ElevenLabs also has "Scott Wickizer" at 00:01:17). It was sent no key terms: the documentation we read lists the keyword field for gpt-transcribe only, and whether a prompt field would be accepted for diarize was not tested (see Limits). That may explain part of its OPERF and name differences, so its Names score may be understated relative to the five that were given terms.
- Sound cues 1. None.
- Readability 3. Has timestamps and speaker turns, but punctuation drops out for long stretches: 61 runs of 30 or more words with no punctuation at all, about 2,800 words in total, against 4 to 15 runs in the others. Examples: "real assets um it seems like i guess i'd like..." (01:20:27) and "all right moving on to the next agenda item..." (00:51:57).

**Deepgram Nova-3**

- Completeness 5. Most words of the four earlier contenders (17,860; Gemini has 18,253 and ElevenLabs 18,585) because it keeps false starts and repeats ("I I think", "that that"). Alignment found no stretch of 10 or more words that another service has and Deepgram lacks (apart from whisper-1's looped sentence and extra phrase), no loops and no text over silence. One small slip: where the chair says "Thanks, Rex" (00:01:05 in the others), it has "Rex?".
- Speakers 4. The whole file went in one request, so its numbers hold for the whole meeting: Speaker 1 is the chair at 00:00:00 and again at 02:00:14, Speaker 3 is Tim Kane from 00:01:17 to 00:50:41, Jamie McCreary (Speaker 14) and Louise Howard (Speaker 15, 01:38:21) are kept apart, and council members keep their numbers across the meeting (Speaker 6 speaks at 00:14:49, 01:20:20 and 01:53:16). Faults: numbers, not names; short replies from members ("Yes", "Second", "Aye", 00:00:12 to 00:00:23) are folded into the chair's turn; and just before 01:32:36 the presenter's opening "Good morning," is given to the chair.
- Names and jargon 3. Common terms are right and consistent ("OPERF" 32 times, "ORS", "SEIU", "capital market inefficiencies"), and SAIF is consistently "SAFE" (20 times), which is easy to correct. Names are often wrong: "Akankari" and "Akintor" for Akintore, "Tim Kain" (near 00:01:27), "Wickeiser", "McCreery", "Deerling", "Alborn" and "Allborn", "Ronen" and "Raneen" and "Jalejel". It writes some numbers as words: "ORS six fifty six", "INB one zero zero one", "Local five zero three", "$7,300,000,000,000" for $7.3 trillion (01:58:31).
- Sound cues 1. None.
- Readability 4. Clean turns with a speaker number and timestamp, good punctuation, paragraphs of about 110 words. The kept false starts ("for for the record", "to to where the the greatest") and the spelled-out numbers need a tidy-up pass before publication.

**Google Gemini 3.5 Flash**

- Completeness 5. A word-by-word alignment against Deepgram found no stretch of 10 or more words missing or added; after setting aside fillers, one block of 4 words was missing and three blocks of 4 or more were added (15 words in all), and the matching ratio is 0.963. No repeated sentence of 7 or more words. It has the "liquidity premium of 50 basis points" sentence twice, as Deepgram does, and it has the SAIF governance passage at about 01:33:37 that whisper-1 replaced with a loop ("INV 1001" where the others write "INB"). The 233 segments run to 7224.372 s with 227 of 232 ends equal to the next start, so no stretch of the recording is left without text. Two zero-length segments ("Oh, sorry?" at 2562.7 s, "Right." at 4467.4 s) are short replies, not losses. Nothing was checked against the audio.
- Speakers 3. It is the only contender that tries real names (its prompt asked for them), and it does so in 11 of the 12 chunks: only chunk 8 is all "Speaker N", and some chunks carry only a first name or a role ("Tim" in chunks 4 and 9, "Chair" in chunks 10 and 11, "Reneen" and "Brandon" in chunk 7). Labels restart in every chunk and the names are inconsistent: Tim Kane is "Tim" (27 turns, 26 of them in Deepgram's Tim Kane speaker), "Tim Kane" (17) and "Ryan Kane" (13, a mix of Ryan Lobdell and Tim Kane); five more "Tim" turns in chunk 9 (01:20:27 to 01:24:05) are a council member, not Tim Kane (Deepgram numbers that speaker 6 and ElevenLabs "Speaker 1"), so the label "Tim" covers two people; Ryan Lobdell becomes "Ryan Kane" at 00:09:59 and Tim, still speaking, becomes "Ryan Kane" at 00:40:26; the chair, Akintore in the minutes, is "Chair Accuardi" (8) and "Chair Tokunaga" (2); the treasurer, Steiner in the minutes, is "Treasurer Read" (1). Right: Jamie McCreary, Louise Howard, Mike Powers, Steve Kennedy, Raneen Jalajel, Brandon Patterson, Treasurer Steiner and Rex. "Council Member Miller" (2), "Mr. Kim" (1) and "Steve Demarest" (1, at 01:55:25) were not checked. 31 distinct speech labels for a meeting with far fewer speakers. It does separate the short replies ("Yes", "Second", "Aye", 00:00:12 to 00:00:23) from the chair's turn, which Deepgram does not. Labels that exist but restart or swap are the rubric's 3 anchor; the wrong names are plausible-looking, which is a risk the anchor does not mention.
- Names and jargon 3. 17 of the 21 spot terms appear. Right: Steiner, Lobdell, Kane, McCreary, Jalajel, Aon, SAIF (21 times, never "SAFE") and the five control names. Albourne is right 4 times and "Alborn" 3 times. Missed or wrong: Akintore (chair becomes Accuardi or Tokunaga), Olineck, Wickizer ("Wickeiser" at 00:01:46), Deierling ("Dearling"). It was sent the seven-term list in its prompt. It also makes year errors that the other contenders do not: "joined us in 2022" at 00:01:52 (the others have 2026) and "2023 Private Equity Climate Risk Scorecard" at 01:58:24 (the others have 2026), and "is a tribute" for "is attributed" near 01:50. Names are often wrong, which is the 3 anchor; the rubric has no separate score for the year errors.
- Sound cues 3. It marked 12 cues: 7 "silence" (1 to 4 s, at 00:34:16, 00:37:51, 00:52:13, 01:05:17, 01:22:59, 01:26:45 and 01:32:21), 4 laughter (01:20:40, 01:27:50, 01:42:11, 01:45:43) and 1 cough (00:55:19). The seven silences are partly an artefact of the setup: its prompt asked for applause, laughter, gavel, silence and inaudible cues, so they are not like-for-like with contenders that were not asked, and silence is the least informative of the sounds in G158. No gavel, applause or alarm was marked. The four laughs each fall within 1.4 s of a laugh in the ElevenLabs transcript, which is independent evidence that something was there, not a check against the audio. It does not mark six laughs that ElevenLabs marks (00:41:49, 00:51:40, 00:52:18, 01:30:03, 01:38:06 and 01:53:56). "Partial" is the 3 anchor.
- Readability 3. Punctuation is clean, turns are labelled, and it separates short replies ("Yes", "Second", "Aye") that Deepgram and ElevenLabs fold into the chair's turn. The median paragraph is 53 words (Deepgram 110, ElevenLabs 25), so most of the page is well broken up. What holds it at 3 is its timing and a few very long blocks. Gemini gives one start time per speaker turn (each segment ends where the next begins), and 11 turns run longer than 120 s with no stamp inside them: the longest is 237 s and 596 words, and together the 11 cover about 1,970 s, roughly 27 percent of the recording. Inside those a moment can be located only to within a few minutes. Window 3 above is one such block, 169 s (about 2 min 49 s) under one timestamp; the 237 s turn is a different one, at 00:55:20. Judged the same way on the rendered pages, Deepgram has 4 gaps over 120 s (the longest 121 s) and ElevenLabs none, and across the whole page the median gap between stamps is 19 s for Gemini, 41 s for Deepgram and 8 s for ElevenLabs, so for most of the recording Gemini's timing is finer than Deepgram's; Gemini's page has 163 stamps, Deepgram's 136 and ElevenLabs's 263. It keeps about 489 "uh" and "um" fillers (Deepgram 0, ElevenLabs 523) and has 6 unpunctuated runs of 30 or more words (Deepgram 4, ElevenLabs 8). The rubric has no anchor that settles 3 against 4, so this cell is borderline: it is scored 3 here because of the 11 long blocks (all over two minutes, 4 of them over three), which neither Deepgram's nor ElevenLabs's page has at that length, not because its stamps are coarse everywhere. An independent reviewer scored it 4 (total 18); second place between Deepgram (17) and Gemini (17, or 18 at Readability 4) is a toss-up either way and ElevenLabs stays first at 19, so see the Recommendation for what that changes.

**ElevenLabs Scribe v2**

- Completeness 5. Alignment against Deepgram found no stretch of 10 or more words missing or added; after setting aside fillers there are no missing blocks of 4 or more words and four added blocks (20 words in all), matching ratio 0.968. No repeated sentence of 7 or more words; the "liquidity premium of 50 basis points" sentence is there twice, as in Deepgram, and the SAIF governance passage at about 01:33:37 is read correctly ("INB one zero zero one", "ORS six fifty-six"). 345 segments reach 7223.48 s. Only 22 of 344 segment ends equal the next start and the largest gap is 4.3 s, which is how word-timed segments look around pauses. Four zero-length segments are single-word replies ("Yeah", "Mm-hmm.", "Right", "Oh."). Nothing was checked against the audio.
- Speakers 3. Labels exist and, inside a chunk, they look accurate in the passages read: at 00:01:17 Tim Kane and Rex are kept apart, at 00:41:05 "Thank you for the questions." (Speaker 1) is followed at 00:41:10 by a council member (Speaker 2), and at 01:32:13 the chair (Speaker 3) is followed by Jamie McCreary (Speaker 4), where the diarize model swapped the two. But the labels restart in every chunk and the first speaker of each chunk is always "Speaker 1": Speaker 1 is the chair at 00:00:00 and a council member at 01:00:18, and Ryan Lobdell goes from Speaker 4 to Speaker 1 at 00:09:59. There are only 6 labels, and they are numbers, not names. Like Deepgram, it folds the short replies ("Yes ... Second ... Aye") into the chair's turn at 00:00:00. Labels that restart are the 3 anchor; Deepgram's whole-meeting numbers keep it at 4.
- Names and jargon 3. 17 of the 21 spot terms appear. Right: Steiner (3), Lobdell, Kane, Wickizer (1), McCreary, SAIF (17 times), Aon and the five control names. Missed or wrong: Akintore ("Chair Akhimiri" at 00:01:17, "Chair Acunto" at 01:57:49), Olineck, Deierling ("Deerling"), Jalajel ("Renice Jelajel", "Renee"), and Albourne is right once and "Alboran" (3), "Alborn" (2) and "Allborn" (1) otherwise. "OPERS" appears 6 times for OPERF (for example "That's all for OPERS" at 00:00:56 and "OPERS review" at 00:01:04) out of 32 mentions, although OPERF was in the key-term list it was sent; "SAFE" appears 3 times against SAIF 17; "Diversified Strategies" once (00:06:31); "NAREIT Fund Index" for NCREIF. It writes many numbers as words ("fifty million dollar", "twenty twenty-six", "Russell three thousand"; about 109 number words against about 18 in Gemini). Names are often wrong: the 3 anchor.
- Sound cues 4. It marked 16 cues: 10 laughter-type ("laughs" at 00:41:49, 00:51:40, 00:52:18, 01:20:41, 01:38:06; "chuckles" at 01:27:52, 01:30:03, 01:53:56; "laughing" at 01:42:11, 01:45:43), 5 "clears throat" (00:00:32, 00:00:34, 01:23:02, 01:24:07, 01:51:19) and 1 "inaudible" (00:14:28). No gavel, applause or alarm was marked, and the chair's "you'll hear the alarm" (about 01:55:14) has no cue. The rubric has no 4. It is above the 3 anchor ("partial") because it marks several kinds of sound, covers the meeting rather than one stretch, and Gemini's four laughs each fall within 1.4 s of one of its laughs; it is below the 5 anchor because it has none of the gavel, alarm or recess sounds that G158 would call meaningful, and "clears throat" is of doubtful value. None of this was checked against the audio.
- Readability 4. 265 paragraphs on the page (263 transcript turns and cues plus 2 draft-notice paragraphs; the median and the longest are the same without them), median 25 words, longest 400; no segment longer than 60 s, with word-level timing, so a reader can find a moment. Punctuation is good. It keeps about 523 "uh" and "um" fillers and stutters ("t- tend", "re-real"), has 8 unpunctuated runs of 30 or more words, and spells out numbers. The rubric has no 4 anchor; it is placed below 5 for the kept false starts and spelled-out numbers, the same reasons Deepgram gets 4, and above 3 because the turns are short and stamped, which is the opposite of "poorly broken up".

**Sound cues across the six.** Four of the six (whisper-1, gpt-transcribe, diarize, Deepgram) marked no sound cue: no gavel, applause, laughter, crosstalk or "[inaudible]". Gemini marked 12 and ElevenLabs 16 (see their notes). They share four laughs at the same times, and neither marked the gavel or the alarm. The four that marked none were not asked to; Gemini's prompt asked for cues explicitly, and ElevenLabs returns them as part of its own output. The chair announces a five-minute break (about 01:32:16) and a two-minute break (about 01:47:23), which are spoken and so appear in the text as words, and tells public commenters "you'll hear the alarm" (about 01:55:14). The alarm is a non-speech sound inferred from speech, not confirmed against the audio. The meeting has at least one audible non-speech event, so all six probably fall short of the G158 "describe meaningful sounds" element to some degree; not confirmed against the audio.

## Recommendation

### Provisional ranking of six contenders (no ground truth)

Score totals out of 25: ElevenLabs Scribe v2 19, Deepgram Nova-3 17, Gemini 3.5 Flash 17, gpt-4o-transcribe-diarize 14, gpt-transcribe 13, whisper-1 10.

This is one reviewer's reading of one meeting, with no ground truth and no check against the audio. It is a provisional order of starting drafts, not a measure of accuracy. The top three are separated from the bottom three by three points or more; the order inside each group is less certain, and second place is a toss-up (see Gemini below).

- **First: ElevenLabs Scribe v2 (19).** Highest total, and its lead over Deepgram is thin (2 points): it rests on Sound cues (4 against 1), where the score depends on laughter and throat-clearing cues that were not checked against the audio. If Sound cues were 3 it would total 18 and still lead Deepgram (17) and Gemini as scored here (17). Deepgram is better on Speakers (4 against 3) because its numbers hold for the whole meeting, while ElevenLabs's labels restart in every chunk. ElevenLabs is also the fastest and cheapest of the two OpenRouter services (71 s, 0.54 USD) and has word-level timestamps. Its main weakness is "OPERS" for OPERF six times.
- **Second: Deepgram Nova-3 (17).** The strongest on speakers and the most consistent on terms it was sent, with the whole meeting in one request and no chunk seams.
- **Third, tied on points with Deepgram: Gemini 3.5 Flash (17).** The same total as Deepgram, placed below it on reasoning the total does not show: its speaker names look plausible but are invented or inconsistent ("Chair Accuardi", "Treasurer Read", "Ryan Kane" for two different people), two years are wrong, its timing is per speaker turn only (11 turns run longer than two minutes with no timestamp inside), it costs about 2 to 3 times the others, and it took about 4.5 times as long as ElevenLabs. Its real names and its separation of short replies are its strengths. A reviewer who values real names more than whole-meeting speaker numbers could reasonably rank it second.
- **Second place is a toss-up between Deepgram Nova-3 and Gemini 3.5 Flash, and it turns on one borderline cell: Gemini's Readability.** This report scores it 3 (Gemini total 17, level with Deepgram's 17). An independent reviewer who scored the same pages from the rubric gave it 4 (Gemini total 18, one point ahead of Deepgram). The evidence supports either: Gemini's paragraphs are shorter than Deepgram's and it separates short replies, but 11 of its turns run over two minutes without a timestamp (see its Readability note). Totals under the two readings: ElevenLabs 19 and 19, Deepgram 17 and 17, Gemini 17 and 18. ElevenLabs stays first under both; if its Sound cues were also 3 it would total 18, which still leads Deepgram and Gemini as scored here (17) but would tie Gemini at 18 under the reviewer's reading. Deepgram is kept second here on the placing reasons above, not on the points.
- **Fourth: gpt-4o-transcribe-diarize (14)** and **fifth: gpt-transcribe (13).** Within the margin of scorer judgment: the one-point gap rests on one-point calls (gpt-transcribe's Names moved from 4 to 3 and its Readability from 2 to 3 on re-reading the anchors, and diarize's Names may be understated because it was sent no key terms), so no order is claimed. They lead on different criteria. gpt-transcribe leads on names (3 against 2); diarize leads on speakers (3 against 1). On Completeness, Sound cues and Readability they are level.
- **Sixth: OpenAI whisper-1 (10).** Lowest total, and it is placed last also because of a qualitative defect the total does not show: it is the only one that repeats a sentence three times in place of a passage the other five have (about 20 seconds of speech dropped).

Whichever draft is chosen, a person has to listen to the whole meeting to confirm who speaks. The diarize model was sent no key terms, so its Names score may be understated, which is one more reason not to put gpt-transcribe ahead of it on names.

### Main failure of each

- **ElevenLabs Scribe v2**: speaker labels restart in every chunk, and the first speaker of each chunk is always "Speaker 1", so a person has to map about twelve sets of numbers to names. It writes "OPERS" for OPERF six times (of 32) and spells Albourne four different ways.
- **Deepgram Nova-3**: names. Most proper names are misspelled, and it keeps every "I I" and "the the", so it needs a tidy-up pass. Its words otherwise match the other services closely, and nothing was found missing or added relative to them. It has no sound cues, and its speaker ids were not stable between two runs of the key-term variant (not the scored run; see Limits).
- **Gemini 3.5 Flash**: invented and inconsistent speaker names, and turn-level timing only. "Chair Accuardi" and "Chair Tokunaga" for the chair, "Treasurer Read" for the treasurer and "Ryan Kane" for two people make a label hard to trust without listening, and 11 turns of over two minutes (up to 237 s) have no timestamp inside them, so a moment in those can be found only to within a few minutes. It also has two wrong years (2022 for 2026, 2023 for 2026).
- **gpt-4o-transcribe-diarize**: unreliable speaker letters (they restart every ten minutes and swap within a part), a Names score of 2, the lowest of the six and level with whisper-1 (it was sent no key terms), and long stretches with no punctuation. It is also slow: about 35 minutes for a two-hour meeting.
- **gpt-transcribe**: no timestamps and no speakers. Each ten minutes of audio comes back as one block of about 1,500 words, so a person must split it into turns and name each speaker by listening.
- **whisper-1**: repeated and missing text. One sentence repeats three times at 01:33:22 to 01:33:48 in place of a governance passage that was dropped, and a short phrase at 00:48:58 is present only in whisper-1 and absent from the others. Errors of this kind are the hardest to catch, because the text reads smoothly. It has no speaker labels.

### Which needs the least human cleanup

A close call between **Deepgram Nova-3** and **ElevenLabs Scribe v2**, and it depends on what the reviewer has most of. No cleanup was timed, so this is a judgment, not a measurement.

For speaker work Deepgram is ahead: turns are split in the right places, timestamps are present, and the same person keeps the same number from start to finish, so the reviewer does one find-and-replace per speaker after confirming who each is. With ElevenLabs the reviewer has to map speakers once per chunk (about twelve mappings, with "Speaker 1" meaning a different person in different chunks) and then check the joins. For sound cues ElevenLabs is ahead: it has the laughs (six of them not in Gemini) and the one "inaudible" that no other contender marks, so the reviewer only has to confirm them and add the gavel and the alarm; with Deepgram every cue has to be found by listening. Both need names corrected against the minutes and false starts removed. Gemini asks for the most checking of who is speaking, because its labels are plausible and wrong, and diarize, gpt-transcribe and whisper-1 need the speaker structure created or repaired across the full two hours.

A practical approach for the next meeting: use Deepgram or ElevenLabs as the draft and read the other beside it when checking names and unclear words; in the sampled passages gpt-transcribe was the closest of the four earlier contenders to the published minutes on names (several of its names still differ from the minutes).

### Cost and time

Costs for the four earlier contenders are estimates from the published price per minute, not amounts the vendors reported. For Gemini and ElevenLabs the cost is the amount OpenRouter reported. Times are the time each service took to return the full transcript.

| Contender | Cost (USD) | Basis | Time to transcribe two hours |
|---|---|---|---|
| ElevenLabs Scribe v2 | 0.54 | reported | about 71 seconds (12 parts) |
| Deepgram Nova-3 | 0.67 | estimated | 17 seconds (whole file in one request) |
| OpenAI gpt-transcribe | 0.54 | estimated | about 2 minutes (12 parts) |
| OpenAI whisper-1 | 0.72 | estimated | about 4.5 minutes (12 parts) |
| OpenAI gpt-4o-transcribe-diarize | 0.72 | estimated | about 35 minutes (12 parts) |
| Gemini 3.5 Flash | 1.52 | reported | about 5.3 minutes (12 parts) |

All six together cost about 4.72 USD (four estimated, two reported). The registry prices for the two OpenRouter contenders were off: Gemini's estimate was 2.34 USD against 1.515 reported (about 0.0126 USD a minute, not the 0.0194 in the registry, which came from one 5-minute smoke run), and ElevenLabs's was 0.45 USD against 0.5418 reported (about 0.0045 USD a minute, not 0.0037). At these prices cost does not separate the services except Gemini, which is about two to three times the others; human review time does.

### Limits of this comparison

- **No reference transcript.** Nothing was compared against a human-checked transcript, so no error rate can be given and no service can be called accurate in an absolute sense. Where the services disagree, the reviewer used agreement between them and the published minutes; neither proves what was said. No passage was checked against the audio. Statements such as "closest to the published minutes" are comparisons within the sampled passages.
- **The ranking is provisional.** The order inside the top three and inside the bottom three is within the margin of scorer judgment. ElevenLabs's lead over Deepgram rests mostly on sound cues that were not checked against the audio. Second place between Deepgram (17) and Gemini (17 here, 18 on an independent reviewer's reading of its Readability) is a toss-up. Places 4 and 5 are a tie.
- **One meeting, one reviewer.** The scores reflect one two-hour recording and one person's reading of samples (the opening and closing three minutes, passages near 00:06, 00:10, 00:23, 00:30, 00:40, 00:49, 00:52, 01:16, 01:20, 01:32, 01:38 and 01:43, and an automated word alignment of the full texts). For Gemini and ElevenLabs the samples were the three review windows, the chunk joins, the held-out terms, the cue lines and an alignment against Deepgram, not a complete read of all six transcripts.
- **Gemini gives turn-level timing only and its speaker names are inconsistent.** It gives one start time per speaker turn (each segment ends where the next begins). Most turns are short (median 17 s), but 11 of its 221 speech turns run longer than two minutes (up to 237 s, about 27 percent of the recording in all) with no timestamp inside, so within those a moment can be found only to within a few minutes. The names it gives are real in some chunks and invented or mixed up in others. Both are properties of this model and prompt on this recording.
- **ElevenLabs speaker labels restart in each chunk.** The audio was sent in 12 parts, so "Speaker 1" in one part is not the same person in the next, and the first speaker of every chunk is "Speaker 1". Some of the problem comes from that setup rather than the model alone; the same is true of the diarize model.
- **Chunk-boundary effects.** The five chunked contenders split sentences at the joins (for example at 00:30:24, "this helps to show that" and then "the differentiated returns", and at 01:40:28), and speaker labels change there. Deepgram took the whole file in one request and has no joins.
- **Deepgram had an advantage.** It accepted the whole two-hour file in one request, so its timing and speaker numbers run without seams. The other five had to be sent in parts. This is a real practical advantage, but it is not a like-for-like comparison of the models.
- **Run-to-run variation is only partly measured.** Two calls on the same 5-minute ElevenLabs clip (`results/smoke/elevenlabs-scribe-v2.pre-fix/raw/part-000.json` and `results/smoke/elevenlabs-scribe-v2/raw/part-000.json`) returned texts of 4,115 and then 4,117 characters, so its text is not identical between calls. Both have 678 words; they differ in 8 places: 6 of punctuation or casing only, one where the second call has an extra "and" ("analyst, and we" for "analyst. We"), and one where it lacks "our". The request code was unchanged between the two calls (`src/asr_transcription/vendors.py` was last changed earlier the same day, and the ElevenLabs contender entry was not touched). Deepgram's text was identical in a full re-run of the key-term variant `deepgram-nova-3-book` (17,860 words, 0 differing words), but its speaker ids were not: 2,639 of 17,860 words (14.8 percent) carry a different id in the second run, labels 3 and 4 only, with identical turn boundaries (recorded in the repository history). That figure was measured on the key-term variant, not on the scored `deepgram-nova-3` run, and it is almost entirely a swap of the two labels: all 837 words labelled 4 in the first run are 3 in the second, and 1,802 of the 1,816 words labelled 3 became 4, so the groupings agree to within 14 words (a 6.6-second stretch from 00:04:29 that is label 3 in both runs). Each contender was run once on the full recording, so every score is from a single run; apart from that variant and one 5-minute ElevenLabs clip, nothing was repeated.
- **Gemini's setup was not like-for-like.** Its prompt asked for real speaker names and roles (with "Chair Smith" as the example label, which may have encouraged invented labels such as "Chair Accuardi", "Chair Tokunaga" and "Treasurer Read") and for sound cues (applause, laughter, gavel, silence and inaudible); the other contenders were not asked. That helps its Speakers and Sound cues scores and is also why seven of its twelve cues are silences. It and ElevenLabs were sent the same seven-term list as three of the earlier contenders (Gemini in its prompt, ElevenLabs as `keyterms`).
- **Key terms were not sent equally.** A list of seven terms (such as "OPERF") was sent to whisper-1 (as a prompt), gpt-transcribe (as a keyword list), Deepgram, Gemini and ElevenLabs. The diarize model was sent none: the documentation we read lists the keyword field for gpt-transcribe only, and whether a prompt field would be accepted for diarize was not tested. Its Names score may therefore be understated relative to the others. A longer 69-term list was tested on Deepgram only, as a variant that is not scored here.
- **gpt-transcribe has no timestamps.** Its passages could only be located by matching text, so its timing cannot be judged at all.
- **The rubric does not score ordinary-word errors.** Common words that differ from the other transcripts (for example "is my account?" for "is mic on?") lower a score only where they hit names or finance terms, so a transcript can have many of them and still score well on Completeness. Gemini's wrong years are an example.
- **The name counts show presence only.** The spot-check table counts whether a name appears with the expected spelling, not whether it was used in the right place. Differences of one or two terms are noise.
- **Sound cues were not checked against the audio.** That the two services mark the same four laughs is a coincidence of two independent outputs, not a confirmation that they were laughs.
- **Costs.** Four are estimated from the published price; two are reported by OpenRouter (see Cost and time).

### Checks a person must still do before publishing any transcript as WCAG 2.1 AA

1. **Listen to the full recording against the draft** and correct dropped, invented or repeated text. This is the only way to catch errors like the whisper-1 loop.
2. **Identify every speaker** by name or role (for example "Chair Akintore", "Tim Kane, Senior Investment Officer", "Public comment: Mike Powers, SEIU Local 503"), including short replies such as "Second" and "Aye".
3. **Check and add sound cues** that matter for understanding, as WCAG technique G158 describes for audio-only content: for example [gavel], [laughter], [inaudible], [recess], [crosstalk]. Four of the six services marked none; Gemini and ElevenLabs marked some, none of which was checked against the audio, and neither marked a gavel or the alarm.
4. **Check names, organisations and figures** against the minutes and agenda: people's names, Albourne, Aon, SAIF (not "SAFE"; take care not to change the ordinary word "safe"), OPERF (not "OPERS"), fund names, years and dollar amounts and percentages.
5. **Tidy the text** without changing meaning: remove false starts if the house style allows, write numbers consistently, and fix punctuation.
6. **Check the reading order and structure**: headings that match the agenda, one speaker per paragraph, no paragraph so long it is hard to follow, and timestamps that match the audio.
7. **Check the page by hand** for what automated tools cannot judge: that it reads correctly with a screen reader, that it can be used with a keyboard alone, that it still reads well at 400 percent zoom and with increased text spacing, that heading text describes the content, and that the transcript is linked from wherever the audio is published.
8. **Remove or reword the "draft" notice** only after the review above is complete.

### Caveat

None of these transcripts can be certified as WCAG 2.1 AA compliant. Success criterion 1.2.1 asks for a text alternative that presents equivalent information to the audio, and that cannot be shown without a human-verified reference. The automated page checks passing (Lighthouse 100, no axe violations) shows that the page is built accessibly, not that the words are correct. The ranking says which draft is the best place for a human reviewer to start, not that any of them is ready to publish.
