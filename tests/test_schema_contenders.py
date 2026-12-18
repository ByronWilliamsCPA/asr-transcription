import json

from asr_pilot.config import load_agenda, load_hints, load_terms
from asr_pilot.contenders import CONTENDERS, KEY_FOR_VENDOR
from asr_pilot.schema import Segment, Transcript


def test_six_contenders_with_expected_ids():
    assert list(CONTENDERS) == [
        "whisper-1",
        "gpt-transcribe",
        "gpt-4o-transcribe-diarize",
        "deepgram-nova-3",
        "gemini-3-5-flash",
        "elevenlabs-scribe-v2",
    ]


def test_every_contender_has_a_key_and_valid_mode():
    for c in CONTENDERS.values():
        assert c.vendor in KEY_FOR_VENDOR
        assert c.mode in {"chunks", "whole"}
    assert CONTENDERS["deepgram-nova-3"].mode == "whole"


def test_transcript_round_trip():
    t = Transcript(
        "whisper-1",
        [Segment(0.0, 2.5, "Speaker 1", "Hello."), Segment(3.0, 4.0, None, "applause", "cue")],
        ["note"],
    )
    assert Transcript.from_dict(json.loads(json.dumps(t.to_dict()))) == t


def test_load_hints_skips_comments_blanks_and_unsafe(tmp_path):
    f = tmp_path / "k.txt"
    f.write_text("# c\nOPERF\n\nbad<term>\nprivate equity\n")
    assert load_hints(f) == ["OPERF", "private equity"]


def test_load_hints_caps_at_fifty(tmp_path):
    f = tmp_path / "k.txt"
    f.write_text("\n".join(f"term{i}" for i in range(80)))
    assert len(load_hints(f)) == 50


def test_load_agenda_sorted_and_missing_file_is_empty(tmp_path):
    assert load_agenda(tmp_path / "nope.json") == []
    f = tmp_path / "a.json"
    f.write_text(json.dumps([{"start": 600, "title": "B"}, {"start": 0, "title": "A"}]))
    assert [a["title"] for a in load_agenda(f)] == ["A", "B"]


def test_load_terms_missing_file_is_empty(tmp_path):
    assert load_terms(tmp_path / "nope.txt") == []
