from pathlib import Path

from asr_pilot.audio import Part
from asr_pilot.contenders import CONTENDERS
from asr_pilot.normalize import (
    extract_response_text,
    from_deepgram,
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
    assert segs == [Segment(600.0, 1200.0, None, "All of it.")]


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
    assert from_deepgram(raw, part(end=60.0)) == [Segment(0.0, 60.0, None, "Only text.")]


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
