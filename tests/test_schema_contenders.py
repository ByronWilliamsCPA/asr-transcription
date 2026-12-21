from __future__ import annotations

import json
from typing import TYPE_CHECKING

from asr_transcription.config import load_agenda, load_hints, load_terms
from asr_transcription.contenders import CONTENDERS, KEY_FOR_VENDOR
from asr_transcription.schema import Segment, Transcript

if TYPE_CHECKING:
    from pathlib import Path


def test_ten_contenders_with_expected_ids() -> None:
    assert list(CONTENDERS) == [
        "whisper-1",
        "gpt-transcribe",
        "gpt-4o-transcribe-diarize",
        "deepgram-nova-3",
        "gemini-3-5-flash",
        "elevenlabs-scribe-v2",
        "deepgram-nova-3-book",
        "elevenlabs-scribe-v3-native",
        "elevenlabs-scribe-v2-native",
        "elevenlabs-scribe-v3-native-defaults",
    ]


def test_every_contender_has_a_key_and_valid_mode() -> None:
    for c in CONTENDERS.values():
        assert c.vendor in KEY_FOR_VENDOR
        assert c.mode in {"chunks", "whole"}
    assert CONTENDERS["deepgram-nova-3"].mode == "whole"


def test_transcript_round_trip() -> None:
    t = Transcript(
        "whisper-1",
        [
            Segment(0.0, 2.5, "Speaker 1", "Hello."),
            Segment(3.0, 4.0, None, "applause", "cue"),
        ],
        ["note"],
    )
    assert Transcript.from_dict(json.loads(json.dumps(t.to_dict()))) == t


def test_segment_timed_flag_round_trips_and_defaults_to_timed() -> None:
    assert Segment(0.0, 1.0, None, "x").timed is True
    t = Transcript(
        "gpt-transcribe", [Segment(600.0, 1200.0, None, "blob", timed=False)]
    )
    assert Transcript.from_dict(json.loads(json.dumps(t.to_dict()))) == t
    old = {
        "contender_id": "x",
        "segments": [
            {"start": 0.0, "end": 1.0, "speaker": None, "text": "a", "kind": "speech"}
        ],
    }
    assert Transcript.from_dict(old).segments[0].timed is True


def test_load_hints_skips_comments_blanks_and_unsafe(tmp_path: Path) -> None:
    f = tmp_path / "k.txt"
    f.write_text("# c\nOPERF\n\nbad<term>\nprivate equity\n")
    assert load_hints(f) == ["OPERF", "private equity"]


def test_load_hints_caps_at_fifty(tmp_path: Path) -> None:
    f = tmp_path / "k.txt"
    f.write_text("\n".join(f"term{i}" for i in range(80)))
    assert len(load_hints(f)) == 50


def test_load_agenda_sorted_and_missing_file_is_empty(tmp_path: Path) -> None:
    assert load_agenda(tmp_path / "nope.json") == []
    f = tmp_path / "a.json"
    f.write_text(json.dumps([{"start": 600, "title": "B"}, {"start": 0, "title": "A"}]))
    assert [a["title"] for a in load_agenda(f)] == ["A", "B"]


def test_load_terms_missing_file_is_empty(tmp_path: Path) -> None:
    assert load_terms(tmp_path / "nope.txt") == []


def test_contender_prices_match_the_vendor_pages_checked_on_2026_12_17() -> None:
    # OpenAI pricing page: whisper-1 0.006, gpt-transcribe 0.0045, gpt-4o-transcribe-diarize 0.006 per minute.
    # Deepgram: Nova-3 0.0043 plus keyterm prompting 0.0013. OpenRouter listing: scribe-v2 0.0000611 per second.
    # Gemini is billed per token; its 0.0194 is an effective per-minute figure from the 2026-12-19 smoke run
    # (reported cost 0.097 USD for 300 s), not a vendor price. The reported cost stays the authoritative figure.
    from asr_transcription.contenders import CONTENDERS

    prices = {c.id: c.price_per_min for c in CONTENDERS.values()}
    assert (
        prices
        == {
            "whisper-1": 0.006,
            "gpt-transcribe": 0.0045,
            "gpt-4o-transcribe-diarize": 0.006,
            "deepgram-nova-3": 0.0056,
            "gemini-3-5-flash": 0.0194,
            "elevenlabs-scribe-v2": 0.0037,
            "deepgram-nova-3-book": 0.0056,  # same call as deepgram-nova-3, so the same estimate
            "elevenlabs-scribe-v3-native": 0.20
            / 60,  # list price 0.20 USD per hour; keyterms surcharge not included
            "elevenlabs-scribe-v2-native": 0.20 / 60,
            "elevenlabs-scribe-v3-native-defaults": 0.20 / 60,
        }
    )


def test_native_elevenlabs_contenders_are_whole_file_and_explicit_only() -> None:
    for cid, model in (
        ("elevenlabs-scribe-v3-native", "scribe_v3"),
        ("elevenlabs-scribe-v2-native", "scribe_v2"),
    ):
        c = CONTENDERS[cid]
        assert (c.vendor, c.api, c.model, c.mode) == (
            "elevenlabs",
            "elevenlabs_stt",
            model,
            "whole",
        )
        assert c.hints_file == "config/keyterms.txt" and c.explicit_only
    assert KEY_FOR_VENDOR["elevenlabs"] == "ELEVENLABS_API_KEY"
    assert [cid for cid, c in CONTENDERS.items() if c.explicit_only] == [
        "elevenlabs-scribe-v3-native",
        "elevenlabs-scribe-v2-native",
        "elevenlabs-scribe-v3-native-defaults",
    ]
    assert [cid for cid, c in CONTENDERS.items() if not c.tag_audio_events] == [
        "elevenlabs-scribe-v3-native-defaults"
    ]


def test_segment_confidence_is_left_out_of_the_dict_when_absent_and_round_trips_when_present() -> (
    None
):
    plain = Transcript("x", [Segment(0.0, 1.0, None, "a")])
    assert "confidence" not in plain.to_dict()["segments"][0]
    scored = Transcript("x", [Segment(0.0, 1.0, None, "a", confidence=0.93)])
    assert scored.to_dict()["segments"][0]["confidence"] == 0.93
    assert Transcript.from_dict(json.loads(json.dumps(scored.to_dict()))) == scored
