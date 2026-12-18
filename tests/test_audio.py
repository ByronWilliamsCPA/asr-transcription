import hashlib
import json
import shutil
import subprocess

import pytest

from asr_pilot.audio import (
    Part,
    load_parts,
    parse_silencedetect,
    plan_cuts,
    prepare,
    probe_duration,
)

SILENCE_STDERR = """[silencedetect @ 0x1] silence_start: 10.5
[silencedetect @ 0x1] silence_end: 12.5 | silence_duration: 2
[silencedetect @ 0x1] silence_start: 99
"""


def test_parse_silencedetect_pairs_and_drops_unfinished():
    assert parse_silencedetect(SILENCE_STDERR) == [(10.5, 12.5)]


def test_plan_cuts_prefers_silence_near_target():
    silences = [(580.0, 600.0), (1205.0, 1225.0)]  # midpoints 590 and 1215
    assert plan_cuts(1500.0, silences, target=600.0, window=45.0) == [0.0, 590.0, 1215.0, 1500.0]


def test_plan_cuts_without_silence_uses_hard_cuts():
    assert plan_cuts(1500.0, [], target=600.0) == [0.0, 600.0, 1200.0, 1500.0]


def test_plan_cuts_short_audio_is_single_part():
    assert plan_cuts(300.0, [], target=600.0) == [0.0, 300.0]


def test_plan_cuts_ignores_silence_outside_window():
    assert plan_cuts(1500.0, [(100.0, 110.0)], target=600.0, window=45.0) == [0.0, 600.0, 1200.0, 1500.0]


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")
def test_prepare_end_to_end_on_a_synthetic_tone(tmp_path):
    source = tmp_path / "tone.mp3"
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=440:duration=25", str(source)],
        check=True,
    )
    audio_dir = tmp_path / "audio"
    info = prepare(source, audio_dir, target=10.0, smoke_seconds=5.0)
    assert 24.0 < info["duration"] < 26.0
    assert len(info["chunks"]) >= 2
    assert (audio_dir / "original.mp3").exists()
    assert not (audio_dir / "original.mp3").stat().st_mode & 0o222  # read-only
    whole = load_parts(audio_dir, "whole", smoke=False)
    assert len(whole) == 1 and whole[0].start == 0.0
    smoke = load_parts(audio_dir, "chunks", smoke=True)
    assert len(smoke) == 1 and smoke[0].end == 5.0
    chunks = load_parts(audio_dir, "chunks", smoke=False)
    assert chunks[0].start == 0.0 and abs(chunks[-1].end - info["duration"]) < 0.01
    assert all(isinstance(p, Part) and p.path.exists() for p in chunks)
    assert abs(probe_duration(chunks[0].path) - (chunks[0].end - chunks[0].start)) < 1.0
    recorded = json.loads((audio_dir / "prep.json").read_text())
    assert recorded["source_size"] == source.stat().st_size
    assert recorded["source_sha256"] == hashlib.sha256(source.read_bytes()).hexdigest()


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")
def test_prepare_refuses_a_stale_original_copy(tmp_path):
    source = tmp_path / "tone.mp3"
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=440:duration=12", str(source)],
        check=True,
    )
    audio_dir = tmp_path / "audio"
    audio_dir.mkdir()
    stale = audio_dir / "original.mp3"
    stale.write_bytes(b"not the same audio")
    with pytest.raises(ValueError, match="does not match the source"):
        prepare(source, audio_dir, target=10.0, smoke_seconds=5.0)
