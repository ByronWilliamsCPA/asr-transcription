from __future__ import annotations

import math
from pathlib import Path

import pytest

from asr_transcription.audio import Part
from asr_transcription.contenders import CONTENDERS
from asr_transcription.normalize import (
    ELEVENLABS_NO_WORDS_NOTE,
    SPEECH_GAP_BREAK_SECONDS,
    SPEECH_GAP_EPSILON,
    SPEECH_MAX_SEGMENT_SECONDS,
    VendorResponseError,
    extract_response_text,
    from_deepgram,
    from_elevenlabs_native,
    from_gemini_raw,
    from_gemini_text,
    from_openai_diarized,
    from_openai_json,
    from_openai_verbose,
    from_openrouter_stt,
    normalize,
    speaker_label,
)
from asr_transcription.schema import JSON, Segment


def part(index: int = 0, start: float = 0.0, end: float = 600.0) -> Part:
    return Part(index, start, end, Path("x.mp3"))


def test_speaker_label_variants() -> None:
    assert speaker_label(None) is None
    assert speaker_label(0) == "Speaker 1"
    assert speaker_label("speaker_1") == "Speaker 2"
    assert speaker_label("A") == "Speaker A"


def test_openai_verbose_offsets_segments() -> None:
    raw = {
        "segments": [
            {"start": 1.0, "end": 2.0, "text": " Hello. "},
            {"start": 2.0, "end": 3.0, "text": "  "},
        ]
    }
    assert from_openai_verbose(raw, part(start=600.0)) == [
        Segment(601.0, 602.0, None, "Hello.")
    ]


def test_openai_json_is_one_untimed_blob_per_part() -> None:
    segs = from_openai_json({"text": "All of it."}, part(start=600.0, end=1200.0))
    assert segs == [Segment(600.0, 1200.0, None, "All of it.", timed=False)]


def test_openai_diarized_keeps_speaker_letters() -> None:
    raw = {
        "segments": [
            {"speaker": "A", "start": 0.5, "end": 2.0, "text": "Good morning."}
        ]
    }
    assert from_openai_diarized(raw, part()) == [
        Segment(0.5, 2.0, "Speaker A", "Good morning.")
    ]


def test_deepgram_utterances_with_one_based_speakers() -> None:
    raw = {
        "results": {
            "utterances": [
                {"start": 1.0, "end": 3.5, "transcript": "Good morning.", "speaker": 0},
                {"start": 4.0, "end": 6.0, "transcript": "Thank you.", "speaker": 1},
            ]
        }
    }
    assert from_deepgram(raw, part(start=100.0)) == [
        Segment(101.0, 103.5, "Speaker 1", "Good morning."),
        Segment(104.0, 106.0, "Speaker 2", "Thank you."),
    ]


def test_deepgram_without_utterances_falls_back_to_transcript() -> None:
    raw = {"results": {"channels": [{"alternatives": [{"transcript": "Only text."}]}]}}
    assert from_deepgram(raw, part(end=60.0)) == [
        Segment(0.0, 60.0, None, "Only text.", timed=False)
    ]


def test_openrouter_stt_segments_and_audio_event_cues() -> None:
    # No speech words, so this is the fallback path: vendor segments plus the cue from words[].
    raw = {
        "segments": [
            {"start": 0.0, "end": 2.0, "text": "Hello there.", "speaker": "speaker_0"}
        ],
        "words": [
            {"word": "(applause)", "start": 2.1, "end": 2.9, "type": "audio_event"}
        ],
    }
    segs = from_openrouter_stt(raw, part())
    assert Segment(0.0, 2.0, "Speaker 1", "Hello there.") in segs
    assert Segment(2.1, 2.9, None, "applause", "cue") in segs


GEMINI_TEXT = """[00:05] Chair Smith: Good morning, I call this meeting to order.
[00:12] [gavel]
[00:15] Member Jones: Thank you, Chair.
and a continuation line.
"""


def test_gemini_text_parses_speakers_cues_and_continuations() -> None:
    segs = from_gemini_text(GEMINI_TEXT, part(start=600.0, end=900.0))
    assert segs[0] == Segment(
        605.0, 612.0, "Chair Smith", "Good morning, I call this meeting to order."
    )
    assert segs[1] == Segment(612.0, 615.0, None, "gavel", "cue")
    assert segs[2] == Segment(
        615.0, 900.0, "Member Jones", "Thank you, Chair. and a continuation line."
    )


def test_gemini_text_accepts_hour_timestamps() -> None:
    segs = from_gemini_text("[1:02:03] Speaker 1: Late remark.", part(end=7200.0))
    assert segs[0].start == 3723.0


def test_extract_response_text_joins_output_text_items() -> None:
    raw = {
        "output": [
            {
                "type": "message",
                "content": [
                    {"type": "output_text", "text": "line one"},
                    {"type": "output_text", "text": "line two"},
                ],
            }
        ]
    }
    assert extract_response_text(raw) == "line one\nline two"


def test_normalize_merges_parts_in_time_order_and_flags_unstable_speakers() -> None:
    c = CONTENDERS["gpt-4o-transcribe-diarize"]
    p0, p1 = part(0, 0.0, 600.0), part(1, 600.0, 1200.0)
    raw0 = {"segments": [{"speaker": "A", "start": 1.0, "end": 2.0, "text": "First."}]}
    raw1 = {"segments": [{"speaker": "A", "start": 1.0, "end": 2.0, "text": "Second."}]}
    t = normalize(c, [(p1, raw1), (p0, raw0)])
    assert [s.text for s in t.segments] == ["First.", "Second."]
    assert any("not consistent" in n for n in t.notes)


def test_normalize_single_part_has_no_speaker_warning() -> None:
    c = CONTENDERS["deepgram-nova-3"]
    raw = {
        "results": {
            "utterances": [
                {"start": 0.0, "end": 1.0, "transcript": "Hi.", "speaker": 0}
            ]
        }
    }
    assert normalize(c, [(part(), raw)]).notes == []


# --- Gemini text parsing: missing stamps, fences, cues, speaker labels; response and offset handling ---


def test_gemini_text_without_stamps_keeps_all_text_and_notes_it() -> None:
    notes: list[str] = []
    segs = from_gemini_text(
        "Chair: hello\nMember: hi", part(start=600.0, end=900.0), notes
    )
    assert segs == [
        Segment(600.0, 900.0, None, "Chair: hello\nMember: hi", timed=False)
    ]
    assert len(notes) == 1
    assert "timestamps" in notes[0] and "part 1" in notes[0].lower()


def test_gemini_text_without_stamps_works_without_notes_argument() -> None:
    segs = from_gemini_text("Chair: hello", part(end=60.0))
    assert segs == [Segment(0.0, 60.0, None, "Chair: hello", timed=False)]


def test_gemini_text_keeps_lines_before_first_stamp() -> None:
    notes: list[str] = []
    segs = from_gemini_text(
        "Here is the transcript:\n[00:05] Chair: Hello.",
        part(start=100.0, end=200.0),
        notes,
    )
    assert Segment(100.0, 105.0, None, "Here is the transcript:") in segs
    assert Segment(105.0, 200.0, "Chair", "Hello.") in segs
    assert any("before the first timestamp" in n for n in notes)


def test_gemini_text_strips_code_fences() -> None:
    fenced = "```text\n[00:05] Chair: Hello.\n[00:09] Member: Hi.\n```\n"
    segs = from_gemini_text(fenced, part(end=60.0))
    assert [s.text for s in segs] == ["Hello.", "Hi."]
    assert segs[-1] == Segment(9.0, 60.0, "Member", "Hi.")


def test_gemini_text_fence_only_wrapping_unstamped_text_still_falls_back() -> None:
    notes: list[str] = []
    segs = from_gemini_text("```\nplain words\n```", part(end=60.0), notes)
    assert segs == [Segment(0.0, 60.0, None, "plain words", timed=False)]
    assert notes


@pytest.mark.parametrize(
    ("stamp", "seconds"),
    [
        ("[75:10]", 4510.0),
        ("[120:30]", 7230.0),
        ("[1:02:03]", 3723.0),
        ("[00:05 - 00:09]", 5.0),
        ("[00:05 \u2013 00:09]", 5.0),
        ("[01:00:05 - 01:00:09]", 3605.0),
    ],
)
def test_gemini_text_accepts_wide_minutes_hours_and_ranges(
    stamp: str, seconds: float
) -> None:
    segs = from_gemini_text(f"{stamp} Chair: Hello.", part(end=9000.0))
    assert segs == [Segment(seconds, 9000.0, "Chair", "Hello.")]


def test_gemini_text_empty_entry_makes_no_segment() -> None:
    segs = from_gemini_text("[00:05]\n[00:10] Chair: Hello.", part(end=60.0))
    assert segs == [Segment(10.0, 60.0, "Chair", "Hello.")]


def test_gemini_text_empty_entry_does_not_shorten_previous_segment() -> None:
    segs = from_gemini_text(
        "[00:05] Chair: Hello.\n[00:08]\n[00:12] Member: Hi.", part(end=60.0)
    )
    assert segs[0] == Segment(5.0, 12.0, "Chair", "Hello.")


def test_gemini_text_two_cues_on_one_line_become_two_clean_cues() -> None:
    segs = from_gemini_text(
        "[00:05] [applause] [laughter]\n[00:09] Chair: Order.", part(end=60.0)
    )
    assert segs[0] == Segment(5.0, 9.0, None, "applause", "cue")
    assert segs[1] == Segment(5.0, 9.0, None, "laughter", "cue")
    assert segs[2].text == "Order."


def test_gemini_text_speaker_label_with_text_on_next_line() -> None:
    segs = from_gemini_text(
        "[00:05] Chair:\nGood morning.\n[00:09] Member: Hi.", part(end=60.0)
    )
    assert segs[0] == Segment(5.0, 9.0, "Chair", "Good morning.")


def test_gemini_text_clock_time_in_body_is_not_a_speaker() -> None:
    segs = from_gemini_text("[00:05] We adjourn at 10:30 sharp.", part(end=60.0))
    assert segs == [Segment(5.0, 60.0, None, "We adjourn at 10:30 sharp.")]


def test_gemini_raw_passes_notes_through() -> None:
    notes: list[str] = []
    raw = {"output": [{"content": [{"type": "output_text", "text": "no stamps here"}]}]}
    assert from_gemini_raw(raw, part(end=60.0), notes) == [
        Segment(0.0, 60.0, None, "no stamps here", timed=False)
    ]
    assert notes


def test_normalize_gemini_offsets_later_part_and_notes_unparsed_part() -> None:
    c = CONTENDERS["gemini-3-5-flash"]
    p0, p1, p2 = part(0, 0.0, 600.0), part(1, 600.0, 1200.0), part(2, 1200.0, 1500.0)

    def raw(text: str) -> JSON:
        return {"output": [{"content": [{"type": "output_text", "text": text}]}]}

    t = normalize(
        c,
        [
            (p2, raw("unstamped words")),
            (p1, raw("[00:05] Chair Smith: Second.\n[01:40] [gavel]")),
            (p0, raw("[00:05] Chair Smith: First.")),
        ],
    )
    assert [(s.start, s.text) for s in t.segments] == [
        (5.0, "First."),
        (605.0, "Second."),
        (700.0, "gavel"),
        (1200.0, "unstamped words"),
    ]
    assert t.segments[1].end == 700.0
    assert t.segments[2].end == 1200.0
    assert any("Part 3" in n and "timestamps" in n for n in t.notes)
    assert not any("Part 1" in n or "Part 2" in n for n in t.notes)


def test_extract_response_text_error_body_raises_with_vendor_text_only_in_detail() -> (
    None
):
    with pytest.raises(VendorResponseError) as caught:
        extract_response_text({"error": {"message": "quota exceeded", "code": 429}})
    assert (
        caught.value.detail == "quota exceeded"
    )  # kept for debugging, never in str(exc)
    assert "quota exceeded" not in str(caught.value)


def test_extract_response_text_incomplete_status_raises_naming_status() -> None:
    raw = {
        "status": "incomplete",
        "incomplete_details": {"reason": "max_output_tokens"},
        "output": [{"type": "reasoning", "content": []}],
    }
    with pytest.raises(ValueError, match=r"incomplete.*max_output_tokens"):
        extract_response_text(raw)


def test_extract_response_text_missing_output_raises() -> None:
    with pytest.raises(ValueError, match="output"):
        extract_response_text({"status": "completed"})


def test_extract_response_text_skips_non_dict_content_items() -> None:
    raw = {
        "status": "completed",
        "output": [
            {
                "content": [
                    "stray string",
                    None,
                    {"type": "output_text", "text": "kept"},
                ]
            },
            "also stray",
        ],
    }
    assert extract_response_text(raw) == "kept"


def test_extract_response_text_accepts_top_level_output_text() -> None:
    assert (
        extract_response_text({"status": "completed", "output_text": "whole reply"})
        == "whole reply"
    )


def test_extract_response_text_completed_status_is_accepted() -> None:
    raw = {
        "status": "completed",
        "output": [{"content": [{"type": "output_text", "text": "ok"}]}],
    }
    assert extract_response_text(raw) == "ok"


def test_openai_diarized_applies_nonzero_part_offset_once() -> None:
    raw = {
        "segments": [
            {"speaker": "A", "start": 0.5, "end": 2.0, "text": "Good morning."}
        ]
    }
    assert from_openai_diarized(raw, part(1, 600.0, 1200.0)) == [
        Segment(600.5, 602.0, "Speaker A", "Good morning.")
    ]


def test_openrouter_stt_applies_nonzero_part_offset_to_segments_and_cues() -> None:
    raw = {
        "segments": [
            {"start": 1.0, "end": 2.0, "text": "Hello there.", "speaker": "speaker_0"}
        ],
        "words": [
            {"word": "(applause)", "start": 2.1, "end": 2.9, "type": "audio_event"}
        ],
    }
    segs = from_openrouter_stt(raw, part(1, 600.0, 1200.0))
    assert Segment(601.0, 602.0, "Speaker 1", "Hello there.") in segs
    assert Segment(602.1, 602.9, None, "applause", "cue") in segs


# --- Gemini text parsing: colon lines, label shape and empty replies ---


def test_gemini_text_unlabeled_sentence_ending_in_colon_stays_text() -> None:
    notes: list[str] = []
    segs = from_gemini_text(
        "[00:05] The motion reads as follows:\n[00:09] Member: Aye.",
        part(end=60.0),
        notes,
    )
    assert segs == [
        Segment(5.0, 9.0, None, "The motion reads as follows:"),
        Segment(9.0, 60.0, "Member", "Aye."),
    ]
    assert notes == []


def test_gemini_text_unlabeled_colon_line_with_continuation_keeps_words_out_of_speaker() -> (
    None
):
    segs = from_gemini_text(
        "[00:05] The motion reads as follows:\nApprove the budget.", part(end=60.0)
    )
    assert segs == [
        Segment(5.0, 60.0, None, "The motion reads as follows: Approve the budget.")
    ]


def test_gemini_text_comma_before_colon_is_not_a_speaker() -> None:
    segs = from_gemini_text("[00:05] Okay, here is the thing: we vote.", part(end=60.0))
    assert segs == [Segment(5.0, 60.0, None, "Okay, here is the thing: we vote.")]


@pytest.mark.parametrize(
    "label", ["lower case words", "Chair Smith", "Speaker 1", "Mayor Pro Tem Jones"]
)
def test_gemini_text_label_shape_rule(label: str) -> None:
    segs = from_gemini_text(f"[00:05] {label}: Hello.", part(end=60.0))
    expect_speaker = label[0].isupper() or label[0].isdigit()
    assert segs == [
        Segment(
            5.0,
            60.0,
            label if expect_speaker else None,
            "Hello." if expect_speaker else f"{label}: Hello.",
        )
    ]


def test_gemini_text_five_word_label_is_text() -> None:
    segs = from_gemini_text(
        "[00:05] Chair Of The Finance Committee: Hello.", part(end=60.0)
    )
    assert segs == [Segment(5.0, 60.0, None, "Chair Of The Finance Committee: Hello.")]


def test_gemini_text_label_only_line_followed_by_stamp_adds_a_note() -> None:
    notes: list[str] = []
    segs = from_gemini_text(
        "[00:05] Chair:\n[00:09] Member: Aye.", part(1, 600.0, 900.0), notes
    )
    assert segs == [Segment(609.0, 900.0, "Member", "Aye.")]
    assert len(notes) == 1
    assert notes[0].startswith("Part 2:") and "Chair" in notes[0]


def test_gemini_text_label_only_line_without_notes_list_still_works() -> None:
    assert from_gemini_text("[00:05] Chair:\n[00:09] Member: Aye.", part(end=60.0)) == [
        Segment(9.0, 60.0, "Member", "Aye.")
    ]


@pytest.mark.parametrize("text", ["", "   \n\n", "[00:05]\n[00:09]", "```\n```"])
def test_gemini_text_empty_reply_adds_no_text_note(text: str) -> None:
    notes: list[str] = []
    assert from_gemini_text(text, part(2, 0.0, 60.0), notes) == []
    assert notes == ["Part 3: no transcript text returned."]


def test_gemini_text_empty_reply_without_notes_list_returns_empty() -> None:
    assert from_gemini_text("", part()) == []


# --- vendors that return no timing ---


def test_normalize_gpt_transcribe_notes_that_the_vendor_returned_no_timestamps() -> (
    None
):
    from asr_transcription.normalize import NO_TIMESTAMPS_NOTE

    c = CONTENDERS["gpt-transcribe"]
    raws = [
        (
            part(0, 0.0, 600.0),
            {"text": "First chunk.", "languages": ["en"], "usage": {}},
        ),
        (
            part(1, 600.0, 1200.0),
            {"text": "Second chunk.", "languages": ["en"], "usage": {}},
        ),
    ]
    t = normalize(c, raws)
    assert [s.start for s in t.segments] == [0.0, 600.0]
    assert t.notes == [NO_TIMESTAMPS_NOTE]  # once per transcript, not once per part
    assert NO_TIMESTAMPS_NOTE == (
        "For some or all parts the vendor returned no timestamps; those parts are shown as one block "
        "stamped with the part start time."
    )
    assert "\u2014" not in NO_TIMESTAMPS_NOTE


def test_normalize_timed_vendor_gets_no_timestamp_note() -> None:
    c = CONTENDERS["whisper-1"]
    raw = {"segments": [{"start": 1.0, "end": 2.0, "text": "Hello."}]}
    assert normalize(c, [(part(), raw)]).notes == []


def test_normalize_empty_gpt_transcribe_body_adds_no_note() -> None:
    assert (
        normalize(CONTENDERS["gpt-transcribe"], [(part(), {"text": "  "})]).notes == []
    )


def test_normalize_whisper_without_segments_also_notes_missing_timestamps() -> None:
    from asr_transcription.normalize import NO_TIMESTAMPS_NOTE

    t = normalize(CONTENDERS["whisper-1"], [(part(), {"text": "Only text."})])
    assert t.notes == [NO_TIMESTAMPS_NOTE]


def test_whisper_segments_are_timed_and_untimed_fallback_blocks_are_not() -> None:
    from asr_transcription.normalize import from_openai_verbose

    timed = from_openai_verbose(
        {"segments": [{"start": 1.0, "end": 2.0, "text": "Hi."}]}, part()
    )
    assert [s.timed for s in timed] == [True]
    blob = from_openai_verbose(
        {"text": "No timing here."}, part(start=600.0, end=1200.0)
    )
    assert [s.timed for s in blob] == [False]


def test_elevenlabs_explicit_null_speaker_falls_back_to_speaker_label() -> None:
    raw = {
        "segments": [
            {
                "start": 0.0,
                "end": 1.0,
                "speaker": None,
                "speaker_label": "speaker_1",
                "text": "hi",
            }
        ]
    }
    assert from_openrouter_stt(raw, part())[0].speaker == "Speaker 2"


# --- ElevenLabs Scribe v2 via OpenRouter: segments are built from words[] ------------------------
# Shaped like the real smoke response: a regular word has no "type" key, only an audio_event word does;
# speaker is a zero-based int, speaker_label is "speaker_<n>", and segments[] is one entry for the whole
# clip whose text repeats the sound cue.


def _w(text: str, start: float, end: float, speaker: int, **extra: object) -> JSON:
    return {
        "word": text,
        "start": start,
        "end": end,
        "speaker": speaker,
        "confidence": 1,
        "speaker_label": f"speaker_{speaker}",
        **extra,
    }


def scribe_raw() -> JSON:
    return {
        "text": "Hello there. [clears throat] Welcome all. Yes. Thanks. Okay next. Back again.",
        "segments": [
            {
                "id": 0,
                "start": 0,
                "end": 8.9,
                "text": "Hello there. [clears throat] Welcome all. Yes. Thanks. Okay next. Back again.",
            }
        ],
        "words": [
            _w("Hello", 0.0, 0.4, 0),
            _w("there.", 0.5, 0.9, 0),
            _w("[clears throat]", 1.0, 1.6, 0, type="audio_event"),
            _w("Welcome", 1.7, 2.1, 0),
            _w("all.", 2.2, 2.6, 0),
            _w("Yes.", 3.0, 3.3, 1),  # speaker change
            _w("Thanks.", 3.4, 3.8, 1),
            _w("Okay", 7.0, 7.3, 1),  # same speaker after a 3.2 s silence
            _w("next.", 7.4, 7.8, 1),
            _w("Back", 8.0, 8.3, 0),
            _w("again.", 8.4, 8.9, 0),
        ],
    }


def test_scribe_words_group_by_speaker_break_on_gap_and_emit_the_cue_once() -> None:
    assert from_openrouter_stt(scribe_raw(), part()) == [
        Segment(0.0, 0.9, "Speaker 1", "Hello there."),
        Segment(1.0, 1.6, None, "clears throat", "cue"),
        Segment(1.7, 2.6, "Speaker 1", "Welcome all."),
        Segment(3.0, 3.8, "Speaker 2", "Yes. Thanks."),
        Segment(7.0, 7.8, "Speaker 2", "Okay next."),
        Segment(8.0, 8.9, "Speaker 1", "Back again."),
    ]


def test_scribe_cue_is_not_duplicated_in_speech_text_and_has_no_double_spaces() -> None:
    segs = from_openrouter_stt(scribe_raw(), part())
    assert [s.text for s in segs if s.kind == "cue"] == ["clears throat"]
    speech = [s.text for s in segs if s.kind == "speech"]
    assert all("[" not in t and "clears" not in t and "  " not in t for t in speech)
    assert not any(s.end - s.start > SPEECH_MAX_SEGMENT_SECONDS for s in segs)


def test_scribe_gap_constant_is_what_breaks_a_same_speaker_run() -> None:
    raw = {
        "words": [
            _w("one", 0.0, 0.5, 0),
            _w("two", 0.5 + SPEECH_GAP_BREAK_SECONDS - 0.01, 3.0, 0),
            _w("three", 3.0 + SPEECH_GAP_BREAK_SECONDS, 6.0, 0),
        ]
    }
    assert [s.text for s in from_openrouter_stt(raw, part())] == ["one two", "three"]


def test_scribe_long_same_speaker_run_breaks_before_the_length_limit() -> None:
    # 200 words of 0.5 s each with 0.5 s between them: 200 s of one speaker, no long silence.
    raw = {"words": [_w(f"w{i}", i * 1.0, i * 1.0 + 0.5, 2) for i in range(200)]}
    segs = from_openrouter_stt(raw, part())
    assert len(segs) > 1
    assert all(
        s.end - s.start <= SPEECH_MAX_SEGMENT_SECONDS and s.speaker == "Speaker 3"
        for s in segs
    )
    assert " ".join(s.text for s in segs) == " ".join(f"w{i}" for i in range(200))


def test_scribe_speaker_ids_are_zero_based_like_deepgram_and_label_is_the_fallback() -> (
    None
):
    raw = {
        "words": [
            _w("a", 0.0, 0.2, 0),
            {
                "word": "b",
                "start": 0.3,
                "end": 0.5,
                "speaker": None,
                "speaker_label": "speaker_3",
            },
        ]
    }
    assert [(s.speaker, s.text) for s in from_openrouter_stt(raw, part())] == [
        ("Speaker 1", "a"),
        ("Speaker 4", "b"),
    ]


def test_scribe_strips_bracketed_tokens_and_treats_an_untyped_bracketed_word_as_a_cue() -> (
    None
):
    raw = {
        "words": [
            _w("Right[laughs]", 0.0, 0.4, 0),
            _w("[pause]", 0.5, 0.8, 0),
            _w("so", 0.9, 1.1, 0),
        ]
    }
    assert from_openrouter_stt(raw, part()) == [
        Segment(0.0, 0.4, "Speaker 1", "Right"),
        Segment(0.5, 0.8, None, "pause", "cue"),
        Segment(0.9, 1.1, "Speaker 1", "so"),
    ]


def test_scribe_words_get_the_part_offset_once() -> None:
    segs = from_openrouter_stt(scribe_raw(), part(1, 600.0, 1200.0))
    assert segs[0] == Segment(600.0, 600.9, "Speaker 1", "Hello there.")
    assert segs[1] == Segment(601.0, 601.6, None, "clears throat", "cue")


def test_scribe_without_words_falls_back_to_segments_and_notes_it_once() -> None:
    notes: list[str] = []
    for raw in (
        {
            "segments": [
                {"start": 0.0, "end": 2.0, "text": "Hello there.", "speaker": 0}
            ]
        },
        {
            "segments": [
                {"start": 0.0, "end": 2.0, "text": "Hello there.", "speaker": 0}
            ],
            "words": [],
        },
    ):
        assert from_openrouter_stt(raw, part(), notes) == [
            Segment(0.0, 2.0, "Speaker 1", "Hello there.")
        ]
    assert notes == [ELEVENLABS_NO_WORDS_NOTE]


def test_scribe_fallback_without_a_notes_list_still_parses() -> None:
    assert from_openrouter_stt({"text": "Only text."}, part(end=60.0)) == [
        Segment(0.0, 60.0, None, "Only text.", timed=False)
    ]


def test_scribe_normalize_passes_notes_through() -> None:
    t = normalize(
        CONTENDERS["elevenlabs-scribe-v2"],
        [(part(), {"segments": [{"start": 0, "end": 1, "text": "Hi."}]})],
    )
    assert ELEVENLABS_NO_WORDS_NOTE in t.notes


# --- ElevenLabs parser hardening: cue-only responses, malformed words, ordering, speakers -----------


def _cue_word(
    start: float = 1.0, end: float = 1.6, text: str = "[clears throat]"
) -> JSON:
    return {"word": text, "start": start, "end": end, "type": "audio_event"}


def test_scribe_cue_only_words_emit_the_cue_once_and_do_not_duplicate_it_from_segments() -> (
    None
):
    notes: list[str] = []
    raw = {
        "segments": [{"start": 0.0, "end": 3.0, "text": "[clears throat]"}],
        "words": [_cue_word()],
    }
    assert from_openrouter_stt(raw, part(), notes) == [
        Segment(1.0, 1.6, None, "clears throat", "cue")
    ]
    assert notes == []


def test_scribe_cue_only_words_keep_the_speech_text_of_the_vendor_segment_without_the_cue() -> (
    None
):
    notes: list[str] = []
    raw = {
        "segments": [
            {"start": 0.0, "end": 3.0, "text": "Hello  [clears throat] there."}
        ],
        "words": [_cue_word()],
    }
    segs = from_openrouter_stt(raw, part(), notes)
    assert Segment(0.0, 3.0, None, "Hello there.") in segs
    assert [s.text for s in segs if s.kind == "cue"] == ["clears throat"]
    assert len(segs) == 2
    assert ELEVENLABS_NO_WORDS_NOTE not in notes


def test_scribe_cue_only_fallback_emits_an_untyped_bracketed_word_once() -> None:
    raw = {
        "segments": [{"start": 0.0, "end": 3.0, "text": "[pause]"}],
        "words": [{"word": "[pause]", "start": 1.0, "end": 1.5}],
    }
    assert from_openrouter_stt(raw, part()) == [Segment(1.0, 1.5, None, "pause", "cue")]


def test_scribe_silent_part_yields_nothing_and_no_note() -> None:
    notes: list[str] = []
    for raw in (
        {"text": "", "segments": [], "words": []},
        {"text": "", "segments": [{"start": 0, "end": 5, "text": "  "}], "words": []},
        {},
    ):
        assert from_openrouter_stt(raw, part(), notes) == []
    assert notes == []


def test_scribe_no_words_note_needs_segment_text_and_no_usable_words() -> None:
    notes: list[str] = []
    raw = {
        "segments": [{"start": 0.0, "end": 2.0, "text": "Hello."}],
        "words": [_cue_word()],
    }
    from_openrouter_stt(raw, part(), notes)
    assert notes == []
    from_openrouter_stt(
        {"segments": [{"start": 0.0, "end": 2.0, "text": "Hello."}]}, part(), notes
    )
    assert notes == [ELEVENLABS_NO_WORDS_NOTE]


def test_scribe_malformed_words_are_skipped_with_one_visible_note_per_part() -> None:
    notes: list[str] = []
    raw = {
        "words": [
            _w("ok", 0.0, 0.3, 0),
            {"word": "nostart", "end": 0.5, "speaker": 0},
            {"word": "noend", "start": 0.5, "speaker": 0},
            {"word": "none", "start": None, "end": 0.7, "speaker": 0},
            {"word": "str", "start": "0.8", "end": 0.9, "speaker": 0},
            {"word": "[laugh]", "end": 1.0, "type": "audio_event"},
            _w("fine", 1.0, 1.3, 0),
        ]
    }
    assert from_openrouter_stt(raw, part(), notes) == [
        Segment(0.0, 1.3, "Speaker 1", "ok fine")
    ]
    assert notes == ["ElevenLabs: skipped 5 words with missing timestamps"]


def test_scribe_each_part_gets_its_own_skip_note() -> None:
    notes: list[str] = []
    raw = {"words": [_w("ok", 0.0, 0.3, 0), {"word": "bad", "speaker": 0}]}
    from_openrouter_stt(raw, part(0), notes)
    from_openrouter_stt(raw, part(1, 600.0, 1200.0), notes)
    assert notes == ["ElevenLabs: skipped 1 words with missing timestamps"] * 2


def test_scribe_word_without_usable_text_is_skipped_not_rendered_as_none() -> None:
    notes: list[str] = []
    raw = {
        "words": [
            _w("a", 0.0, 0.2, 0),
            _w(None, 0.3, 0.4, 0),
            _w(7, 0.5, 0.6, 0),
            _w("b", 0.7, 0.9, 0),
        ]
    }
    assert from_openrouter_stt(raw, part(), notes) == [
        Segment(0.0, 0.9, "Speaker 1", "a b")
    ]
    assert len(notes) == 1 and "skipped 2 words" in notes[0]


def test_scribe_malformed_words_do_not_crash_without_a_notes_list() -> None:
    raw = {
        "words": [
            _w("ok", 0.0, 0.3, 0),
            {"word": "bad"},
            {"word": "x", "start": float("nan"), "end": 1.0},
        ]
    }
    assert from_openrouter_stt(raw, part()) == [Segment(0.0, 0.3, "Speaker 1", "ok")]


def test_scribe_malformed_words_leave_the_segment_fallback_working() -> None:
    notes: list[str] = []
    raw = {
        "segments": [{"start": 0.0, "end": 2.0, "text": "Hello."}],
        "words": [{"word": "x"}],
    }
    assert from_openrouter_stt(raw, part(), notes) == [
        Segment(0.0, 2.0, None, "Hello.")
    ]
    assert "ElevenLabs: skipped 1 words with missing timestamps" in notes


def test_scribe_gap_test_tolerates_float_noise_just_under_the_limit() -> None:
    end = 0.5
    start = math.nextafter(
        end + SPEECH_GAP_BREAK_SECONDS, 0.0
    )  # a gap of 1.9999999999999996
    assert start - end < SPEECH_GAP_BREAK_SECONDS
    assert SPEECH_GAP_EPSILON > 0
    raw = {"words": [_w("one", 0.0, end, 0), _w("two", start, start + 0.5, 0)]}
    assert [s.text for s in from_openrouter_stt(raw, part())] == ["one", "two"]


def test_scribe_gap_just_inside_the_tolerance_still_joins_the_run() -> None:
    raw = {
        "words": [
            _w("one", 0.0, 0.5, 0),
            _w("two", 0.5 + SPEECH_GAP_BREAK_SECONDS - 10 * SPEECH_GAP_EPSILON, 3.0, 0),
        ]
    }
    assert [s.text for s in from_openrouter_stt(raw, part())] == ["one two"]


def test_scribe_out_of_order_words_are_sorted_so_no_segment_ends_before_it_starts() -> (
    None
):
    raw = {
        "words": [
            _w("three", 1.0, 1.3, 0),
            _w("one", 0.0, 0.3, 0),
            _w("two", 0.5, 0.8, 0),
            _cue_word(0.9, 0.95),
        ]
    }
    segs = from_openrouter_stt(raw, part())
    assert segs == [
        Segment(0.0, 0.8, "Speaker 1", "one two"),
        Segment(0.9, 0.95, None, "clears throat", "cue"),
        Segment(1.0, 1.3, "Speaker 1", "three"),
    ]
    assert all(s.end >= s.start for s in segs)


def test_scribe_sort_is_stable_for_equal_start_times() -> None:
    raw = {"words": [_w("a", 0.0, 0.2, 0), _w("b", 0.0, 0.2, 0), _w("c", 0.0, 0.2, 0)]}
    assert [s.text for s in from_openrouter_stt(raw, part())] == ["a b c"]


def test_scribe_nested_brackets_are_stripped_completely() -> None:
    raw = {
        "words": [
            _w("hi", 0.0, 0.2, 0),
            _w("x[a [b]]y", 0.3, 0.5, 0),
            _w("[a [b]]", 0.6, 0.8, 0),
            _w("there", 0.9, 1.1, 0),
        ]
    }
    segs = from_openrouter_stt(raw, part())
    assert [s.text for s in segs] == ["hi x y there"]
    assert all("[" not in s.text and "]" not in s.text for s in segs)


def test_scribe_nested_brackets_in_fallback_segment_text_without_a_matching_cue_are_kept_verbatim() -> (
    None
):
    # Changed from "stripped completely": bracket text is now removed from fallback text only when a cue word
    # with the same text is emitted for it, and no cue word here matches "a" or "b".
    raw = {
        "segments": [{"start": 0.0, "end": 2.0, "text": "Hello [a [b]] there."}],
        "words": [_cue_word()],
    }
    assert Segment(0.0, 2.0, None, "Hello [a [b]] there.") in from_openrouter_stt(
        raw, part()
    )


def test_scribe_word_without_speaker_in_the_middle_of_a_run_does_not_split_it() -> None:
    raw = {
        "words": [
            _w("one", 0.0, 0.2, 0),
            {"word": "two", "start": 0.3, "end": 0.5},
            _w("three", 0.6, 0.8, 0),
        ]
    }
    assert from_openrouter_stt(raw, part()) == [
        Segment(0.0, 0.8, "Speaker 1", "one two three")
    ]


def test_scribe_leading_word_without_speaker_adopts_the_run_speaker() -> None:
    raw = {"words": [{"word": "one", "start": 0.0, "end": 0.2}, _w("two", 0.3, 0.5, 2)]}
    assert from_openrouter_stt(raw, part()) == [
        Segment(0.0, 0.5, "Speaker 3", "one two")
    ]


def test_scribe_int_speaker_and_label_only_speaker_are_the_same_speaker() -> None:
    raw = {
        "words": [
            {"word": "one", "start": 0.0, "end": 0.2, "speaker": 0},
            {"word": "two", "start": 0.3, "end": 0.5, "speaker_label": "speaker_0"},
            {
                "word": "three",
                "start": 0.6,
                "end": 0.8,
                "speaker": 0,
                "speaker_label": "speaker_0",
            },
        ]
    }
    assert from_openrouter_stt(raw, part()) == [
        Segment(0.0, 0.8, "Speaker 1", "one two three")
    ]


def test_scribe_a_real_speaker_change_still_splits_even_next_to_unlabelled_words() -> (
    None
):
    raw = {
        "words": [
            _w("one", 0.0, 0.2, 0),
            {"word": "two", "start": 0.3, "end": 0.5},
            _w("three", 0.6, 0.8, 1),
        ]
    }
    assert [(s.speaker, s.text) for s in from_openrouter_stt(raw, part())] == [
        ("Speaker 1", "one two"),
        ("Speaker 2", "three"),
    ]


# --- ElevenLabs fallback keeps vendor cue text unless a cue segment is emitted for it ------------------


def test_scribe_fallback_keeps_a_bracket_token_verbatim_when_no_cue_segment_is_emitted() -> (
    None
):
    raw = {
        "segments": [{"start": 0, "end": 3, "text": "hello [laughs] there"}],
        "words": [],
    }
    assert from_openrouter_stt(raw, part()) == [
        Segment(0.0, 3.0, None, "hello [laughs] there")
    ]


def test_scribe_fallback_keeps_a_cue_only_vendor_segment_verbatim() -> None:
    raw = {"segments": [{"start": 0, "end": 3, "text": "[laughs]"}], "words": []}
    assert from_openrouter_stt(raw, part()) == [Segment(0.0, 3.0, None, "[laughs]")]


def test_scribe_fallback_strips_only_the_tokens_that_have_a_matching_cue_word() -> None:
    raw = {
        "segments": [{"start": 0, "end": 3, "text": "one [laughs] two [sighs] three"}],
        "words": [_cue_word(1.0, 1.5, "[laughs]")],
    }
    assert from_openrouter_stt(raw, part()) == [
        Segment(0.0, 3.0, None, "one two [sighs] three"),
        Segment(1.0, 1.5, None, "laughs", "cue"),
    ]


def test_scribe_fallback_matches_an_untyped_whole_bracket_word_and_an_unbracketed_audio_event() -> (
    None
):
    raw = {
        "segments": [{"start": 0, "end": 3, "text": "a [pause] b [ laughs ] c"}],
        "words": [
            {"word": "[pause]", "start": 0.5, "end": 0.8},
            _cue_word(1.0, 1.5, "laughs"),
        ],
    }
    assert from_openrouter_stt(raw, part()) == [
        Segment(0.0, 3.0, None, "a b c"),
        Segment(0.5, 0.8, None, "pause", "cue"),
        Segment(1.0, 1.5, None, "laughs", "cue"),
    ]


def test_scribe_fallback_with_only_cue_words_emits_each_cue_once_and_no_note() -> None:
    notes: list[str] = []
    raw = {
        "segments": [{"start": 0, "end": 3, "text": "[clears throat] [laughs]"}],
        "words": [_cue_word(0.5, 1.0), _cue_word(1.5, 2.0, "[laughs]")],
    }
    assert from_openrouter_stt(raw, part(), notes) == [
        Segment(0.5, 1.0, None, "clears throat", "cue"),
        Segment(1.5, 2.0, None, "laughs", "cue"),
    ]
    assert notes == []


def test_scribe_fallback_strips_a_repeated_token_only_as_often_as_cue_words_exist() -> (
    None
):
    raw = {
        "segments": [{"start": 0, "end": 3, "text": "[laughs] hi [laughs]"}],
        "words": [_cue_word(1.0, 1.5, "[laughs]")],
    }
    segs = from_openrouter_stt(raw, part())
    assert [s.text for s in segs] == ["hi [laughs]", "laughs"]


def test_scribe_top_level_text_fallback_follows_the_same_rule() -> None:
    keep = from_openrouter_stt(
        {"text": "hello [laughs] there", "words": []}, part(end=60.0)
    )
    assert keep == [Segment(0.0, 60.0, None, "hello [laughs] there", timed=False)]
    strip = from_openrouter_stt(
        {"text": "hello [laughs] there", "words": [_cue_word(1.0, 1.5, "[laughs]")]},
        part(end=60.0),
    )
    assert strip == [
        Segment(0.0, 60.0, None, "hello there", timed=False),
        Segment(1.0, 1.5, None, "laughs", "cue"),
    ]


def test_scribe_no_words_note_is_skipped_when_every_word_was_skipped_as_malformed() -> (
    None
):
    notes: list[str] = []
    raw = {
        "segments": [{"start": 0.0, "end": 2.0, "text": "Hello."}],
        "words": [{"word": "x"}, {"start": 1}],
    }
    assert from_openrouter_stt(raw, part(), notes) == [
        Segment(0.0, 2.0, None, "Hello.")
    ]
    assert notes == ["ElevenLabs: skipped 2 words with missing timestamps"]


# Speaker rule for a run (the code comment in _scribe_word_segments documents it): a word with no speaker info
# continues the current run, and the run takes the first known speaker seen in it, so a speakerless word at the
# start of a part or right after a cue adopts the next known speaker. A run with no known speaker has None.


def test_scribe_speakerless_first_word_of_a_part_adopts_the_next_known_speaker() -> (
    None
):
    raw = {
        "words": [
            {"word": "one", "start": 0.0, "end": 0.2},
            {"word": "two", "start": 0.3, "end": 0.5},
            _w("three", 0.6, 0.8, 3),
        ]
    }
    assert from_openrouter_stt(raw, part()) == [
        Segment(0.0, 0.8, "Speaker 4", "one two three")
    ]


def test_scribe_speakerless_word_right_after_a_cue_starts_a_fresh_run_and_adopts_the_next_speaker() -> (
    None
):
    raw = {
        "words": [
            _w("one", 0.0, 0.2, 0),
            _cue_word(0.3, 0.5),
            {"word": "two", "start": 0.6, "end": 0.8},
            _w("three", 0.9, 1.1, 1),
        ]
    }
    assert from_openrouter_stt(raw, part()) == [
        Segment(0.0, 0.2, "Speaker 1", "one"),
        Segment(0.3, 0.5, None, "clears throat", "cue"),
        Segment(0.6, 1.1, "Speaker 2", "two three"),
    ]


def test_scribe_part_where_no_speaker_ever_appears_has_speaker_none() -> None:
    raw = {
        "words": [
            {"word": "one", "start": 0.0, "end": 0.2},
            {"word": "two", "start": 0.3, "end": 0.5},
        ]
    }
    assert from_openrouter_stt(raw, part()) == [Segment(0.0, 0.5, None, "one two")]


# --- ElevenLabs parser hardening --------------------------------------------------------------


def test_scribe_huge_integer_timestamps_are_malformed_not_an_overflow_error() -> None:
    notes: list[str] = []
    raw = {
        "words": [
            _w("ok", 0.0, 0.3, 0),
            _w("big", 10**400, 10**400 + 1, 0),
            _w("neg", -(10**400), 0.1, 0),
        ]
    }
    assert from_openrouter_stt(raw, part(), notes) == [
        Segment(0.0, 0.3, "Speaker 1", "ok")
    ]
    assert notes == ["ElevenLabs: skipped 2 words with missing timestamps"]


def test_scribe_huge_integer_timestamps_in_fallback_segments_are_skipped_with_a_note() -> (
    None
):
    notes: list[str] = []
    raw = {
        "segments": [
            {"start": 0, "end": 10**400, "text": "bad"},
            {"start": 0, "end": 2, "text": "good"},
        ]
    }
    assert from_openrouter_stt(raw, part(), notes) == [Segment(0.0, 2.0, None, "good")]
    assert "ElevenLabs: skipped 1 segments with missing timestamps or text" in notes


def test_scribe_bool_speaker_is_no_speaker_info_and_falls_through_to_the_label() -> (
    None
):
    raw = {
        "words": [
            {"word": "one", "start": 0.0, "end": 0.2, "speaker": True},
            {
                "word": "two",
                "start": 3.0,
                "end": 3.2,
                "speaker": True,
                "speaker_label": "speaker_2",
            },
            {"word": "three", "start": 6.0, "end": 6.2, "speaker": False},
        ]
    }
    assert [(s.speaker, s.text) for s in from_openrouter_stt(raw, part())] == [
        (None, "one"),
        ("Speaker 3", "two"),
        (None, "three"),
    ]


def test_scribe_bool_speaker_on_a_fallback_segment_is_no_speaker() -> None:
    raw = {"segments": [{"start": 0, "end": 2, "text": "hi", "speaker": True}]}
    assert from_openrouter_stt(raw, part()) == [Segment(0.0, 2.0, None, "hi")]


def test_scribe_word_ending_before_it_starts_never_makes_a_segment_end_before_its_start() -> (
    None
):
    raw = {
        "words": [_w("one", 1.0, 0.5, 0), _cue_word(2.0, 1.5), _w("two", 3.0, 3.2, 0)]
    }
    segs = from_openrouter_stt(raw, part())
    assert segs == [
        Segment(1.0, 1.0, "Speaker 1", "one"),
        Segment(2.0, 2.0, None, "clears throat", "cue"),
        Segment(3.0, 3.2, "Speaker 1", "two"),
    ]
    assert all(s.end >= s.start for s in segs)


def test_scribe_fallback_segment_ending_before_it_starts_is_clamped() -> None:
    raw = {"segments": [{"start": 5, "end": 2, "text": "hi"}]}
    assert from_openrouter_stt(raw, part()) == [Segment(5.0, 5.0, None, "hi")]


def test_scribe_segments_none_is_treated_as_empty() -> None:
    notes: list[str] = []
    assert from_openrouter_stt(
        {"segments": None, "text": "Only text.", "words": []}, part(end=60.0), notes
    ) == [Segment(0.0, 60.0, None, "Only text.", timed=False)]
    assert from_openrouter_stt({"segments": None}, part(), notes) == []


@pytest.mark.parametrize(
    "bad",
    [
        {"end": 2, "text": "no start"},
        {"start": 0, "text": "no end"},
        {"start": 0, "end": 2, "text": 7},
        {"start": 0, "end": 2, "text": ["a"]},
        {"start": None, "end": 2, "text": "none start"},
        {"start": True, "end": 2, "text": "bool start"},
        "not a dict",
    ],
)
def test_scribe_bad_fallback_segment_is_skipped_with_a_note_and_never_raises(
    bad: object,
) -> None:
    notes: list[str] = []
    raw = {"segments": [bad, {"start": 1, "end": 2, "text": "good"}]}
    assert from_openrouter_stt(raw, part(), notes) == [Segment(1.0, 2.0, None, "good")]
    assert "ElevenLabs: skipped 1 segments with missing timestamps or text" in notes
    assert from_openrouter_stt(raw, part()) == [
        Segment(1.0, 2.0, None, "good")
    ]  # no notes list is safe


def test_scribe_empty_text_segment_with_bad_timestamps_is_silent() -> None:
    notes: list[str] = []
    assert (
        from_openrouter_stt(
            {"segments": [{"text": ""}, {"text": None}, {"text": "  "}]}, part(), notes
        )
        == []
    )
    assert notes == []


def test_scribe_top_level_text_still_strips_a_cue_when_the_vendor_segments_were_all_cue() -> (
    None
):
    raw = {
        "text": "[laughs]",
        "segments": [{"start": 0, "end": 3, "text": "[laughs]"}],
        "words": [_cue_word(1.0, 1.5, "[laughs]")],
    }
    assert from_openrouter_stt(raw, part(end=60.0)) == [
        Segment(1.0, 1.5, None, "laughs", "cue")
    ]


# --- ElevenLabs cue matching ignores case, internal whitespace and edge punctuation ----------------------


@pytest.mark.parametrize(
    "token",
    ["[Clears Throat]", "[clears throat.]", "[clears  throat]", "[ clears throat ]"],
)
def test_scribe_fallback_strips_a_token_that_differs_from_its_cue_only_cosmetically(
    token: str,
) -> None:
    raw = {
        "segments": [{"start": 0, "end": 3, "text": f"hi {token} there"}],
        "words": [_cue_word(1.0, 1.5, "clears throat")],
    }
    assert from_openrouter_stt(raw, part()) == [
        Segment(0.0, 3.0, None, "hi there"),
        Segment(1.0, 1.5, None, "clears throat", "cue"),
    ]


def test_scribe_fallback_emitted_cue_text_is_the_vendor_cue_word_not_the_matching_key() -> (
    None
):
    raw = {
        "segments": [{"start": 0, "end": 3, "text": "hi [clears throat] there"}],
        "words": [_cue_word(1.0, 1.5, "[Clears  Throat.]")],
    }
    assert from_openrouter_stt(raw, part()) == [
        Segment(0.0, 3.0, None, "hi there"),
        Segment(1.0, 1.5, None, "Clears  Throat.", "cue"),
    ]


def test_scribe_fallback_parenthesised_cue_word_still_matches_a_bracket_token() -> None:
    raw = {
        "segments": [{"start": 0, "end": 3, "text": "a [laughs] b"}],
        "words": [_cue_word(1.0, 1.5, "(laughs)")],
    }
    assert from_openrouter_stt(raw, part()) == [
        Segment(0.0, 3.0, None, "a b"),
        Segment(1.0, 1.5, None, "laughs", "cue"),
    ]


def test_scribe_fallback_keeps_a_token_that_differs_by_more_than_cosmetics() -> None:
    raw = {
        "segments": [{"start": 0, "end": 3, "text": "hi [coughs] there"}],
        "words": [_cue_word(1.0, 1.5, "clears throat")],
    }
    assert from_openrouter_stt(raw, part()) == [
        Segment(0.0, 3.0, None, "hi [coughs] there"),
        Segment(1.0, 1.5, None, "clears throat", "cue"),
    ]


def test_scribe_fallback_cosmetic_variants_still_consume_one_cue_each() -> None:
    raw = {
        "segments": [{"start": 0, "end": 3, "text": "[Laughs] a [laughs.] b [LAUGHS]"}],
        "words": [_cue_word(1.0, 1.5, "laughs"), _cue_word(2.0, 2.5, "[laughs]")],
    }
    segs = from_openrouter_stt(raw, part())
    assert [s.text for s in segs] == ["a b [LAUGHS]", "laughs", "laughs"]


def test_scribe_top_level_text_fallback_matches_cosmetic_variants_too() -> None:
    raw = {
        "text": "hi [Clears Throat.] there",
        "words": [_cue_word(1.0, 1.5, "clears throat")],
    }
    assert from_openrouter_stt(raw, part(end=60.0)) == [
        Segment(0.0, 60.0, None, "hi there", timed=False),
        Segment(1.0, 1.5, None, "clears throat", "cue"),
    ]


# A words[] list of only blank words carries no usable word data, so the no-words note applies.


def test_scribe_blank_only_words_list_gets_the_no_words_note() -> None:
    notes: list[str] = []
    raw = {
        "segments": [{"start": 0.0, "end": 2.0, "text": "Hello."}],
        "words": [{"word": " ", "start": 0, "end": 1}],
    }
    assert from_openrouter_stt(raw, part(), notes) == [
        Segment(0.0, 2.0, None, "Hello.")
    ]
    assert notes == [ELEVENLABS_NO_WORDS_NOTE]


def test_scribe_blank_only_words_list_for_a_silent_part_adds_no_note() -> None:
    notes: list[str] = []
    raw = {"segments": [], "text": "", "words": [{"word": " ", "start": 0, "end": 1}]}
    assert from_openrouter_stt(raw, part(), notes) == []
    assert notes == []


def test_scribe_blank_word_beside_a_malformed_word_adds_only_the_skip_note() -> None:
    notes: list[str] = []
    raw = {
        "segments": [{"start": 0.0, "end": 2.0, "text": "Hello."}],
        "words": [{"word": " ", "start": 0, "end": 1}, {"word": "x"}],
    }
    from_openrouter_stt(raw, part(), notes)
    assert notes == ["ElevenLabs: skipped 1 words with missing timestamps"]


def test_scribe_blank_word_beside_a_cue_word_adds_no_note() -> None:
    notes: list[str] = []
    raw = {
        "segments": [{"start": 0.0, "end": 2.0, "text": "Hello."}],
        "words": [{"word": " ", "start": 0, "end": 1}, _cue_word()],
    }
    from_openrouter_stt(raw, part(), notes)
    assert notes == []


# ---- native ElevenLabs Speech to Text ---------------------------------------------------------------


def _nw(
    text: str,
    start: float,
    end: float,
    speaker: str | None = "speaker_0",
    kind: str = "word",
    logprob: float = -0.1,
) -> JSON:
    w: JSON = {
        "text": text,
        "start": start,
        "end": end,
        "type": kind,
        "logprob": logprob,
    }
    if speaker is not None:
        w["speaker_id"] = speaker
    return w


def native_raw() -> JSON:
    return {
        "language_code": "eng",
        "language_probability": 0.99,
        "text": "Hello there. (applause) Yes.",
        "words": [
            _nw("Hello", 0.0, 0.4, logprob=0.0),
            _nw(" ", 0.4, 0.5, kind="spacing", logprob=0.0),
            _nw("there.", 0.5, 0.9, logprob=-0.6931471805599453),
            _nw("(applause)", 1.0, 1.6, speaker=None, kind="audio_event", logprob=-0.2),
            _nw("Yes.", 3.0, 3.4, speaker="speaker_1", logprob=-2.0),
        ],
    }


def test_native_elevenlabs_words_become_speaker_segments_with_mean_confidence_and_one_cue() -> (
    None
):
    segs = from_elevenlabs_native(native_raw(), part())
    assert [(s.start, s.end, s.speaker, s.text, s.kind) for s in segs] == [
        (0.0, 0.9, "Speaker 1", "Hello there.", "speech"),
        (1.0, 1.6, None, "applause", "cue"),
        (3.0, 3.4, "Speaker 2", "Yes.", "speech"),
    ]
    assert segs[0].confidence == pytest.approx(
        (1.0 + 0.5) / 2, abs=1e-4
    )  # exp(0) and exp(-ln 2)
    assert segs[1].confidence is None  # a cue is not a word
    assert segs[2].confidence == pytest.approx(math.exp(-2.0), abs=1e-4)


def test_native_elevenlabs_confidence_is_clipped_and_bad_logprobs_give_none() -> None:
    raw = {
        "words": [
            _nw("a", 0.0, 0.1, logprob=0.5),
            _nw("b", 3.0, 3.1, logprob="x"),
            _nw("c", 6.0, 6.1, logprob=float("-inf")),
            _nw("d", 9.0, 9.1, logprob=None),
        ]
    }
    segs = from_elevenlabs_native(raw, part())
    assert [s.confidence for s in segs] == [1.0, None, 0.0, None]


def test_native_elevenlabs_adds_no_unstable_labels_note_for_a_single_request() -> None:
    t = normalize(CONTENDERS["elevenlabs-scribe-v3-native"], [(part(), native_raw())])
    assert not any("restart" in n for n in t.notes)
    assert any(s.speaker == "Speaker 2" for s in t.segments)


def test_native_elevenlabs_speaker_names_become_one_sanitised_note_and_labels_stay_generic() -> (
    None
):
    raw = native_raw() | {
        "speaker_names": {"speaker_0": "Chair Smith\x07\n(2)", "speaker_1": "J. Lopez"}
    }
    notes: list[str] = []
    segs = from_elevenlabs_native(raw, part(), notes)
    assert [n for n in notes if "speaker names" in n] == [
        (
            "ElevenLabs inferred speaker names (a guess by the vendor, not checked, not used as labels): "
            "Speaker 1 = Chair Smith (2); Speaker 2 = J. Lopez"
        )
    ]  # labels as shown, one higher than the ids
    assert {s.speaker for s in segs if s.kind == "speech"} == {"Speaker 1", "Speaker 2"}


def test_native_elevenlabs_without_speech_words_keeps_the_top_level_text_and_the_cue() -> (
    None
):
    raw = {
        "text": "just a blob",
        "words": [_nw("(laughter)", 2.0, 3.0, speaker=None, kind="audio_event")],
    }
    notes: list[str] = []
    segs = from_elevenlabs_native(raw, part(), notes)
    assert [(s.kind, s.text, s.timed) for s in segs] == [
        ("speech", "just a blob", False),
        ("cue", "laughter", True),
    ]


def test_native_elevenlabs_skips_words_without_times_with_a_note_and_never_crashes() -> (
    None
):
    raw = {
        "words": [
            _nw("ok", 0.0, 0.2),
            {"text": "bad", "type": "word", "start": None, "end": None},
            "junk",
            {"type": "word"},
        ]
    }
    notes: list[str] = []
    segs = from_elevenlabs_native(raw, part(), notes)
    assert [s.text for s in segs] == ["ok"]
    assert notes == ["ElevenLabs: skipped 1 words with missing timestamps"]
    assert from_elevenlabs_native({}, part()) == []


def test_native_elevenlabs_both_contenders_use_the_same_parser() -> None:
    for cid in ("elevenlabs-scribe-v3-native", "elevenlabs-scribe-v2-native"):
        t = normalize(CONTENDERS[cid], [(part(), native_raw())])
        assert t.contender_id == cid and len(t.segments) == 3


def test_native_elevenlabs_in_several_parts_keeps_the_restart_note() -> None:
    p0, p1 = part(0, 0.0, 600.0), part(1, 600.0, 1200.0)
    t = normalize(
        CONTENDERS["elevenlabs-scribe-v3-native"],
        [(p0, native_raw()), (p1, native_raw())],
    )
    assert any("restart" in n for n in t.notes)
