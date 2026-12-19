from pathlib import Path

import pytest

from asr_pilot.audio import Part
from asr_pilot.contenders import CONTENDERS
from asr_pilot.normalize import (
    VendorResponseError,
    extract_response_text,
    from_deepgram,
    from_gemini_raw,
    from_gemini_text,
    from_openai_diarized,
    from_openai_json,
    from_openai_verbose,
    from_openrouter_stt,
    normalize,
    speaker_label,
)
from asr_pilot.schema import Segment


def part(index=0, start=0.0, end=600.0):
    return Part(index, start, end, Path("x.mp3"))


def test_speaker_label_variants():
    assert speaker_label(None) is None
    assert speaker_label(0) == "Speaker 1"
    assert speaker_label("speaker_1") == "Speaker 2"
    assert speaker_label("A") == "Speaker A"


def test_openai_verbose_offsets_segments():
    raw = {"segments": [{"start": 1.0, "end": 2.0, "text": " Hello. "}, {"start": 2.0, "end": 3.0, "text": "  "}]}
    assert from_openai_verbose(raw, part(start=600.0)) == [Segment(601.0, 602.0, None, "Hello.")]


def test_openai_json_is_one_untimed_blob_per_part():
    segs = from_openai_json({"text": "All of it."}, part(start=600.0, end=1200.0))
    assert segs == [Segment(600.0, 1200.0, None, "All of it.", timed=False)]


def test_openai_diarized_keeps_speaker_letters():
    raw = {"segments": [{"speaker": "A", "start": 0.5, "end": 2.0, "text": "Good morning."}]}
    assert from_openai_diarized(raw, part()) == [Segment(0.5, 2.0, "Speaker A", "Good morning.")]


def test_deepgram_utterances_with_one_based_speakers():
    raw = {"results": {"utterances": [
        {"start": 1.0, "end": 3.5, "transcript": "Good morning.", "speaker": 0},
        {"start": 4.0, "end": 6.0, "transcript": "Thank you.", "speaker": 1},
    ]}}
    assert from_deepgram(raw, part(start=100.0)) == [
        Segment(101.0, 103.5, "Speaker 1", "Good morning."),
        Segment(104.0, 106.0, "Speaker 2", "Thank you."),
    ]


def test_deepgram_without_utterances_falls_back_to_transcript():
    raw = {"results": {"channels": [{"alternatives": [{"transcript": "Only text."}]}]}}
    assert from_deepgram(raw, part(end=60.0)) == [Segment(0.0, 60.0, None, "Only text.", timed=False)]


def test_openrouter_stt_segments_and_audio_event_cues():
    raw = {
        "segments": [{"start": 0.0, "end": 2.0, "text": "Hello there.", "speaker": "speaker_0"}],
        "words": [{"word": "(applause)", "start": 2.1, "end": 2.9, "type": "audio_event"},
                  {"word": "Hello", "start": 0.0, "end": 0.4, "type": "word"}],
    }
    segs = from_openrouter_stt(raw, part())
    assert Segment(0.0, 2.0, "Speaker 1", "Hello there.") in segs
    assert Segment(2.1, 2.9, None, "applause", "cue") in segs


GEMINI_TEXT = """[00:05] Chair Smith: Good morning, I call this meeting to order.
[00:12] [gavel]
[00:15] Member Jones: Thank you, Chair.
and a continuation line.
"""


def test_gemini_text_parses_speakers_cues_and_continuations():
    segs = from_gemini_text(GEMINI_TEXT, part(start=600.0, end=900.0))
    assert segs[0] == Segment(605.0, 612.0, "Chair Smith", "Good morning, I call this meeting to order.")
    assert segs[1] == Segment(612.0, 615.0, None, "gavel", "cue")
    assert segs[2] == Segment(615.0, 900.0, "Member Jones", "Thank you, Chair. and a continuation line.")


def test_gemini_text_accepts_hour_timestamps():
    segs = from_gemini_text("[1:02:03] Speaker 1: Late remark.", part(end=7200.0))
    assert segs[0].start == 3723.0


def test_extract_response_text_joins_output_text_items():
    raw = {"output": [{"type": "message", "content": [
        {"type": "output_text", "text": "line one"}, {"type": "output_text", "text": "line two"}]}]}
    assert extract_response_text(raw) == "line one\nline two"


def test_normalize_merges_parts_in_time_order_and_flags_unstable_speakers():
    c = CONTENDERS["gpt-4o-transcribe-diarize"]
    p0, p1 = part(0, 0.0, 600.0), part(1, 600.0, 1200.0)
    raw0 = {"segments": [{"speaker": "A", "start": 1.0, "end": 2.0, "text": "First."}]}
    raw1 = {"segments": [{"speaker": "A", "start": 1.0, "end": 2.0, "text": "Second."}]}
    t = normalize(c, [(p1, raw1), (p0, raw0)])
    assert [s.text for s in t.segments] == ["First.", "Second."]
    assert any("not consistent" in n for n in t.notes)


def test_normalize_single_part_has_no_speaker_warning():
    c = CONTENDERS["deepgram-nova-3"]
    raw = {"results": {"utterances": [{"start": 0.0, "end": 1.0, "transcript": "Hi.", "speaker": 0}]}}
    assert normalize(c, [(part(), raw)]).notes == []


# --- Task 4 review fixes -------------------------------------------------


def test_gemini_text_without_stamps_keeps_all_text_and_notes_it():
    notes: list[str] = []
    segs = from_gemini_text("Chair: hello\nMember: hi", part(start=600.0, end=900.0), notes)
    assert segs == [Segment(600.0, 900.0, None, "Chair: hello\nMember: hi", timed=False)]
    assert len(notes) == 1
    assert "timestamps" in notes[0] and "part 1" in notes[0].lower()


def test_gemini_text_without_stamps_works_without_notes_argument():
    segs = from_gemini_text("Chair: hello", part(end=60.0))
    assert segs == [Segment(0.0, 60.0, None, "Chair: hello", timed=False)]


def test_gemini_text_keeps_lines_before_first_stamp():
    notes: list[str] = []
    segs = from_gemini_text(
        "Here is the transcript:\n[00:05] Chair: Hello.", part(start=100.0, end=200.0), notes
    )
    assert Segment(100.0, 105.0, None, "Here is the transcript:") in segs
    assert Segment(105.0, 200.0, "Chair", "Hello.") in segs
    assert any("before the first timestamp" in n for n in notes)


def test_gemini_text_strips_code_fences():
    fenced = "```text\n[00:05] Chair: Hello.\n[00:09] Member: Hi.\n```\n"
    segs = from_gemini_text(fenced, part(end=60.0))
    assert [s.text for s in segs] == ["Hello.", "Hi."]
    assert segs[-1] == Segment(9.0, 60.0, "Member", "Hi.")


def test_gemini_text_fence_only_wrapping_unstamped_text_still_falls_back():
    notes: list[str] = []
    segs = from_gemini_text("```\nplain words\n```", part(end=60.0), notes)
    assert segs == [Segment(0.0, 60.0, None, "plain words", timed=False)]
    assert notes


@pytest.mark.parametrize(
    ("stamp", "seconds"),
    [("[75:10]", 4510.0), ("[120:30]", 7230.0), ("[1:02:03]", 3723.0), ("[00:05 - 00:09]", 5.0),
     ("[00:05 \u2013 00:09]", 5.0), ("[01:00:05 - 01:00:09]", 3605.0)],
)
def test_gemini_text_accepts_wide_minutes_hours_and_ranges(stamp, seconds):
    segs = from_gemini_text(f"{stamp} Chair: Hello.", part(end=9000.0))
    assert segs == [Segment(seconds, 9000.0, "Chair", "Hello.")]


def test_gemini_text_empty_entry_makes_no_segment():
    segs = from_gemini_text("[00:05]\n[00:10] Chair: Hello.", part(end=60.0))
    assert segs == [Segment(10.0, 60.0, "Chair", "Hello.")]


def test_gemini_text_empty_entry_does_not_shorten_previous_segment():
    segs = from_gemini_text("[00:05] Chair: Hello.\n[00:08]\n[00:12] Member: Hi.", part(end=60.0))
    assert segs[0] == Segment(5.0, 12.0, "Chair", "Hello.")


def test_gemini_text_two_cues_on_one_line_become_two_clean_cues():
    segs = from_gemini_text("[00:05] [applause] [laughter]\n[00:09] Chair: Order.", part(end=60.0))
    assert segs[0] == Segment(5.0, 9.0, None, "applause", "cue")
    assert segs[1] == Segment(5.0, 9.0, None, "laughter", "cue")
    assert segs[2].text == "Order."


def test_gemini_text_speaker_label_with_text_on_next_line():
    segs = from_gemini_text("[00:05] Chair:\nGood morning.\n[00:09] Member: Hi.", part(end=60.0))
    assert segs[0] == Segment(5.0, 9.0, "Chair", "Good morning.")


def test_gemini_text_clock_time_in_body_is_not_a_speaker():
    segs = from_gemini_text("[00:05] We adjourn at 10:30 sharp.", part(end=60.0))
    assert segs == [Segment(5.0, 60.0, None, "We adjourn at 10:30 sharp.")]


def test_gemini_raw_passes_notes_through():
    notes: list[str] = []
    raw = {"output": [{"content": [{"type": "output_text", "text": "no stamps here"}]}]}
    assert from_gemini_raw(raw, part(end=60.0), notes) == [Segment(0.0, 60.0, None, "no stamps here", timed=False)]
    assert notes


def test_normalize_gemini_offsets_later_part_and_notes_unparsed_part():
    c = CONTENDERS["gemini-3-5-flash"]
    p0, p1, p2 = part(0, 0.0, 600.0), part(1, 600.0, 1200.0), part(2, 1200.0, 1500.0)

    def raw(text):
        return {"output": [{"content": [{"type": "output_text", "text": text}]}]}

    t = normalize(c, [
        (p2, raw("unstamped words")),
        (p1, raw("[00:05] Chair Smith: Second.\n[01:40] [gavel]")),
        (p0, raw("[00:05] Chair Smith: First.")),
    ])
    assert [(s.start, s.text) for s in t.segments] == [
        (5.0, "First."), (605.0, "Second."), (700.0, "gavel"), (1200.0, "unstamped words")]
    assert t.segments[1].end == 700.0
    assert t.segments[2].end == 1200.0
    assert any("Part 3" in n and "timestamps" in n for n in t.notes)
    assert not any("Part 1" in n or "Part 2" in n for n in t.notes)


def test_extract_response_text_error_body_raises_with_vendor_text_only_in_detail():
    with pytest.raises(VendorResponseError) as caught:
        extract_response_text({"error": {"message": "quota exceeded", "code": 429}})
    assert caught.value.detail == "quota exceeded"  # kept for debugging, never in str(exc)
    assert "quota exceeded" not in str(caught.value)


def test_extract_response_text_incomplete_status_raises_naming_status():
    raw = {"status": "incomplete", "incomplete_details": {"reason": "max_output_tokens"},
           "output": [{"type": "reasoning", "content": []}]}
    with pytest.raises(ValueError, match="incomplete.*max_output_tokens"):
        extract_response_text(raw)


def test_extract_response_text_missing_output_raises():
    with pytest.raises(ValueError, match="output"):
        extract_response_text({"status": "completed"})


def test_extract_response_text_skips_non_dict_content_items():
    raw = {"status": "completed", "output": [{"content": ["stray string", None,
           {"type": "output_text", "text": "kept"}]}, "also stray"]}
    assert extract_response_text(raw) == "kept"


def test_extract_response_text_accepts_top_level_output_text():
    assert extract_response_text({"status": "completed", "output_text": "whole reply"}) == "whole reply"


def test_extract_response_text_completed_status_is_accepted():
    raw = {"status": "completed", "output": [{"content": [{"type": "output_text", "text": "ok"}]}]}
    assert extract_response_text(raw) == "ok"


def test_openai_diarized_applies_nonzero_part_offset_once():
    raw = {"segments": [{"speaker": "A", "start": 0.5, "end": 2.0, "text": "Good morning."}]}
    assert from_openai_diarized(raw, part(1, 600.0, 1200.0)) == [
        Segment(600.5, 602.0, "Speaker A", "Good morning.")]


def test_openrouter_stt_applies_nonzero_part_offset_to_segments_and_cues():
    raw = {
        "segments": [{"start": 1.0, "end": 2.0, "text": "Hello there.", "speaker": "speaker_0"}],
        "words": [{"word": "(applause)", "start": 2.1, "end": 2.9, "type": "audio_event"}],
    }
    segs = from_openrouter_stt(raw, part(1, 600.0, 1200.0))
    assert Segment(601.0, 602.0, "Speaker 1", "Hello there.") in segs
    assert Segment(602.1, 602.9, None, "applause", "cue") in segs


# --- Task 4 re-review fixes ----------------------------------------------


def test_gemini_text_unlabeled_sentence_ending_in_colon_stays_text():
    notes: list[str] = []
    segs = from_gemini_text(
        "[00:05] The motion reads as follows:\n[00:09] Member: Aye.", part(end=60.0), notes
    )
    assert segs == [
        Segment(5.0, 9.0, None, "The motion reads as follows:"),
        Segment(9.0, 60.0, "Member", "Aye."),
    ]
    assert notes == []


def test_gemini_text_unlabeled_colon_line_with_continuation_keeps_words_out_of_speaker():
    segs = from_gemini_text("[00:05] The motion reads as follows:\nApprove the budget.", part(end=60.0))
    assert segs == [Segment(5.0, 60.0, None, "The motion reads as follows: Approve the budget.")]


def test_gemini_text_comma_before_colon_is_not_a_speaker():
    segs = from_gemini_text("[00:05] Okay, here is the thing: we vote.", part(end=60.0))
    assert segs == [Segment(5.0, 60.0, None, "Okay, here is the thing: we vote.")]


@pytest.mark.parametrize("label", ["lower case words", "Chair Smith", "Speaker 1", "Mayor Pro Tem Jones"])
def test_gemini_text_label_shape_rule(label):
    segs = from_gemini_text(f"[00:05] {label}: Hello.", part(end=60.0))
    expect_speaker = label[0].isupper() or label[0].isdigit()
    assert segs == [Segment(5.0, 60.0, label if expect_speaker else None,
                            "Hello." if expect_speaker else f"{label}: Hello.")]


def test_gemini_text_five_word_label_is_text():
    segs = from_gemini_text("[00:05] Chair Of The Finance Committee: Hello.", part(end=60.0))
    assert segs == [Segment(5.0, 60.0, None, "Chair Of The Finance Committee: Hello.")]


def test_gemini_text_label_only_line_followed_by_stamp_adds_a_note():
    notes: list[str] = []
    segs = from_gemini_text("[00:05] Chair:\n[00:09] Member: Aye.", part(1, 600.0, 900.0), notes)
    assert segs == [Segment(609.0, 900.0, "Member", "Aye.")]
    assert len(notes) == 1
    assert notes[0].startswith("Part 2:") and "Chair" in notes[0]


def test_gemini_text_label_only_line_without_notes_list_still_works():
    assert from_gemini_text("[00:05] Chair:\n[00:09] Member: Aye.", part(end=60.0)) == [
        Segment(9.0, 60.0, "Member", "Aye.")]


@pytest.mark.parametrize("text", ["", "   \n\n", "[00:05]\n[00:09]", "```\n```"])
def test_gemini_text_empty_reply_adds_no_text_note(text):
    notes: list[str] = []
    assert from_gemini_text(text, part(2, 0.0, 60.0), notes) == []
    assert notes == ["Part 3: no transcript text returned."]


def test_gemini_text_empty_reply_without_notes_list_returns_empty():
    assert from_gemini_text("", part()) == []


# --- Task 8 fix round 1: vendors that return no timing ---------------------


def test_normalize_gpt_transcribe_notes_that_the_vendor_returned_no_timestamps():
    from asr_pilot.normalize import NO_TIMESTAMPS_NOTE

    c = CONTENDERS["gpt-transcribe"]
    raws = [(part(0, 0.0, 600.0), {"text": "First chunk.", "languages": ["en"], "usage": {}}),
            (part(1, 600.0, 1200.0), {"text": "Second chunk.", "languages": ["en"], "usage": {}})]
    t = normalize(c, raws)
    assert [s.start for s in t.segments] == [0.0, 600.0]
    assert t.notes == [NO_TIMESTAMPS_NOTE]  # once per transcript, not once per part
    assert NO_TIMESTAMPS_NOTE == (
        "For some or all parts the vendor returned no timestamps; those parts are shown as one block "
        "stamped with the part start time."
    )
    assert "\u2014" not in NO_TIMESTAMPS_NOTE


def test_normalize_timed_vendor_gets_no_timestamp_note():
    c = CONTENDERS["whisper-1"]
    raw = {"segments": [{"start": 1.0, "end": 2.0, "text": "Hello."}]}
    assert normalize(c, [(part(), raw)]).notes == []


def test_normalize_empty_gpt_transcribe_body_adds_no_note():
    assert normalize(CONTENDERS["gpt-transcribe"], [(part(), {"text": "  "})]).notes == []


def test_normalize_whisper_without_segments_also_notes_missing_timestamps():
    from asr_pilot.normalize import NO_TIMESTAMPS_NOTE

    t = normalize(CONTENDERS["whisper-1"], [(part(), {"text": "Only text."})])
    assert t.notes == [NO_TIMESTAMPS_NOTE]


def test_whisper_segments_are_timed_and_untimed_fallback_blocks_are_not():
    from asr_pilot.normalize import from_openai_verbose

    timed = from_openai_verbose({"segments": [{"start": 1.0, "end": 2.0, "text": "Hi."}]}, part())
    assert [s.timed for s in timed] == [True]
    blob = from_openai_verbose({"text": "No timing here."}, part(start=600.0, end=1200.0))
    assert [s.timed for s in blob] == [False]


def test_elevenlabs_explicit_null_speaker_falls_back_to_speaker_label():
    raw = {"segments": [{"start": 0.0, "end": 1.0, "speaker": None, "speaker_label": "speaker_1", "text": "hi"}]}
    assert from_openrouter_stt(raw, part())[0].speaker == "Speaker 2"
