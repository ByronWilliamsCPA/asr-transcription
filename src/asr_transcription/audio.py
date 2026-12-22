"""Audio preparation: re-encode, find silences, cut chunks, load parts."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
from dataclasses import asdict, dataclass
from itertools import pairwise
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .schema import JSON


@dataclass(frozen=True)
class Part:
    """One piece of the working audio file: its position, time span and file."""

    index: int
    start: float
    end: float
    path: Path


_SILENCE_START = re.compile(r"silence_start:\s*(-?[\d.]+)")
_SILENCE_END = re.compile(r"silence_end:\s*(-?[\d.]+)")


def _run(cmd: list[str]) -> subprocess.CompletedProcess[str]:
    """Run an external command from an argument list (no shell) and capture its text output.

    Args:
        cmd (list[str]): The program and its arguments.

    Returns:
        subprocess.CompletedProcess[str]: The finished process, with decoded stdout and stderr.
    """
    return subprocess.run(cmd, check=True, capture_output=True, text=True)


def probe_duration(path: Path) -> float:
    """Read an audio file's duration with ffprobe.

    Args:
        path (Path): The audio file.

    Returns:
        float: The duration in seconds.
    """
    out = _run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=nw=1:nk=1",
            str(path),
        ]
    ).stdout
    return float(out.strip())


def make_working_copy(src: Path, dst: Path) -> None:
    """Re-encode a source file as mono 16 kHz mp3 at 48 kbps with ffmpeg.

    That is small enough for upload caps and fine for speech.

    Args:
        src (Path): The file to read.
        dst (Path): The file to write; an existing file is overwritten.
    """
    _run(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-i",
            str(src),
            "-ac",
            "1",
            "-ar",
            "16000",
            "-c:a",
            "libmp3lame",
            "-b:a",
            "48k",
            str(dst),
        ]
    )


def parse_silencedetect(stderr: str) -> list[tuple[float, float]]:
    """Pair up the silence_start and silence_end lines in ffmpeg's silencedetect output.

    A silence_end with no earlier silence_start is ignored, and a trailing silence_start with no end
    is dropped.

    Args:
        stderr (str): The stderr text of an ffmpeg run that used the silencedetect filter.

    Returns:
        list[tuple[float, float]]: The (start, end) of each silence in seconds, in order.
    """
    silences: list[tuple[float, float]] = []
    start: float | None = None
    for line in stderr.splitlines():
        m = _SILENCE_START.search(line)
        if m:
            start = float(m.group(1))
            continue
        m = _SILENCE_END.search(line)
        if m and start is not None:
            silences.append((start, float(m.group(1))))
            start = None
    return silences


def detect_silences(
    path: Path, noise_db: float = -35.0, min_seconds: float = 0.6
) -> list[tuple[float, float]]:
    """Find the silent stretches of an audio file with ffmpeg's silencedetect filter.

    Args:
        path (Path): The audio file.
        noise_db (float): The level in dB below which audio counts as silence.
        min_seconds (float): The shortest stretch, in seconds, that counts as a silence.

    Returns:
        list[tuple[float, float]]: The (start, end) of each silence in seconds, in order.
    """
    result = _run(
        [
            "ffmpeg",
            "-nostats",
            "-i",
            str(path),
            "-af",
            f"silencedetect=noise={noise_db}dB:d={min_seconds}",
            "-f",
            "null",
            "-",
        ]
    )
    return parse_silencedetect(result.stderr)


def plan_cuts(
    duration: float,
    silences: list[tuple[float, float]],
    target: float = 600.0,
    window: float = 45.0,
) -> list[float]:
    """Choose chunk boundaries near every `target` seconds.

    Each boundary snaps to the midpoint of the nearest silence within `window` seconds (and more than
    60 s after the previous boundary); with no such silence it is a hard cut at the target time.
    The last chunk is not left tiny: no cut is made within a quarter of `target` of the end.

    Args:
        duration (float): The total length in seconds.
        silences (list[tuple[float, float]]): The (start, end) of each silence in seconds.
        target (float): The wanted chunk length in seconds; must be positive.
        window (float): How far, in seconds, a silence may be from the target time and still be used.

    Returns:
        list[float]: The boundaries in seconds, starting at 0.0 and ending at `duration`.

    Raises:
        ValueError: If `target` is not positive.
    """
    if not target > 0:
        msg = f"target must be positive, got {target}"  # a non-positive step never ends
        raise ValueError(msg)
    midpoints = [(s + e) / 2 for s, e in silences]
    bounds = [0.0]
    t = target
    while t < duration - target / 4:  # avoid a tiny trailing chunk
        candidates = [
            m for m in midpoints if abs(m - t) <= window and m > bounds[-1] + 60.0
        ]
        cut = min(candidates, key=lambda m: abs(m - t)) if candidates else t
        bounds.append(round(cut, 3))
        t = bounds[-1] + target
    bounds.append(duration)
    return bounds


def _cut(work: Path, start: float, seconds: float, dst: Path) -> None:
    """Copy a time slice of an audio file, without re-encoding, using ffmpeg.

    Args:
        work (Path): The audio file to cut from.
        start (float): Where the slice starts, in seconds.
        seconds (float): The length of the slice in seconds.
        dst (Path): The file to write; an existing file is overwritten.
    """
    _run(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-ss",
            f"{start:.3f}",
            "-t",
            f"{seconds:.3f}",
            "-i",
            str(work),
            "-c",
            "copy",
            str(dst),
        ]
    )


def cut_chunks(work: Path, bounds: list[float], out_dir: Path) -> list[Part]:
    """Cut one chunk file between each pair of neighbouring boundaries.

    Args:
        work (Path): The audio file to cut from.
        bounds (list[float]): The chunk boundaries in seconds, as plan_cuts returns them.
        out_dir (Path): The folder for chunk-000.mp3, chunk-001.mp3 and so on; created if missing.

    Returns:
        list[Part]: One Part per chunk, in order.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    parts = []
    for i, (start, end) in enumerate(pairwise(bounds)):
        dst = out_dir / f"chunk-{i:03d}.mp3"
        _cut(work, start, end - start, dst)
        parts.append(Part(i, start, end, dst))
    return parts


def sha256_of(path: Path) -> str:
    """Hash a file in 1 MiB blocks.

    Args:
        path (Path): The file to hash.

    Returns:
        str: The SHA-256 digest as lowercase hex.
    """
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _verify_original(source: Path, original: Path, prep_json: Path) -> tuple[int, str]:
    """Return (size, sha256) of the source, making sure original.mp3 is a faithful copy of it.

    When the source is gone (offline OneDrive, moved file), fall back to the hash that the earlier
    prep run recorded in prep.json, and compare the preserved original against that instead.

    Args:
        source (Path): The user's source recording.
        original (Path): The preserved copy, original.mp3; copied from the source (read-only) if missing.
        prep_json (Path): The prep.json of an earlier run, read only when the source is gone.

    Returns:
        tuple[int, str]: The size in bytes and the SHA-256 hex digest of the source.

    Raises:
        ValueError: If the preserved copy does not match the source, or the recorded hash.
        FileNotFoundError: If the source is gone and no recorded hash and preserved copy exist.
    """
    if source.exists():
        if not original.exists():
            shutil.copyfile(source, original)
            original.chmod(0o444)
        digest = sha256_of(source)
        if sha256_of(original) != digest:
            msg = f"{original} does not match the source {source}; delete it and re-run prep"
            raise ValueError(msg)
        return source.stat().st_size, digest
    recorded: JSON = (
        json.loads(prep_json.read_text(encoding="utf-8")) if prep_json.exists() else {}
    )
    if not original.exists() or not recorded.get("source_sha256"):
        msg = f"source {source} is missing and there is no {original} with a sha256 recorded in {prep_json} to reuse"
        raise FileNotFoundError(msg)
    if sha256_of(original) != recorded["source_sha256"]:
        msg = (
            f"{original} does not match the recorded source sha256 in {prep_json} and the source {source} "
            "is missing; restore the source or delete audio/ and re-run prep"
        )
        raise ValueError(msg)
    return recorded.get("source_size", original.stat().st_size), recorded[
        "source_sha256"
    ]


def prepare(
    source: Path, audio_dir: Path, target: float = 600.0, smoke_seconds: float = 300.0
) -> JSON:
    """Verify the source, then build the working copy, the chunks and the smoke clip.

    Writes original.mp3, work.mp3, chunks/, smoke.mp3 and prep.json under `audio_dir`.

    Args:
        source (Path): The user's source recording.
        audio_dir (Path): The folder for all prepared audio; created if missing.
        target (float): The wanted chunk length in seconds.
        smoke_seconds (float): The length of the smoke clip in seconds, capped at the full duration.

    Returns:
        JSON: The contents written to prep.json: source size and hash, duration, the work and smoke
            file paths, the smoke length, the number of silences found and the chunk list.
    """
    audio_dir.mkdir(parents=True, exist_ok=True)
    original = audio_dir / "original.mp3"
    source_size, source_sha256 = _verify_original(
        source, original, audio_dir / "prep.json"
    )
    work = audio_dir / "work.mp3"
    make_working_copy(original, work)
    duration = probe_duration(work)
    silences = detect_silences(work)
    parts = cut_chunks(
        work, plan_cuts(duration, silences, target), audio_dir / "chunks"
    )
    smoke_len = min(smoke_seconds, duration)
    smoke = audio_dir / "smoke.mp3"
    _cut(work, 0.0, smoke_len, smoke)
    info = {
        "source_size": source_size,
        "source_sha256": source_sha256,
        "duration": duration,
        "work": str(work),
        "smoke": str(smoke),
        "smoke_seconds": smoke_len,
        "silences_found": len(silences),
        "chunks": [{**asdict(p), "path": str(p.path)} for p in parts],
    }
    (audio_dir / "prep.json").write_text(json.dumps(info, indent=2), encoding="utf-8")
    return info


def load_parts(audio_dir: Path, mode: str, *, smoke: bool) -> list[Part]:
    """Read prep.json and return the audio parts a contender should be sent.

    Args:
        audio_dir (Path): The folder that holds prep.json.
        mode (str): "whole" for one part spanning the working copy; anything else for the chunks.
        smoke (bool): True to return only the smoke clip, whatever the mode.

    Returns:
        list[Part]: The parts, in order.
    """
    info = json.loads((audio_dir / "prep.json").read_text(encoding="utf-8"))
    if smoke:
        return [Part(0, 0.0, info["smoke_seconds"], Path(info["smoke"]))]
    if mode == "whole":
        return [Part(0, 0.0, info["duration"], Path(info["work"]))]
    return [
        Part(c["index"], c["start"], c["end"], Path(c["path"])) for c in info["chunks"]
    ]
