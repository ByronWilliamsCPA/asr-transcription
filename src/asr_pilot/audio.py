"""Audio preparation: re-encode, find silences, cut chunks, load parts."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path

from .schema import JSON


@dataclass(frozen=True)
class Part:
    index: int
    start: float
    end: float
    path: Path


_SILENCE_START = re.compile(r"silence_start:\s*(-?[\d.]+)")
_SILENCE_END = re.compile(r"silence_end:\s*(-?[\d.]+)")


def _run(cmd: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, check=True, capture_output=True, text=True)


def probe_duration(path: Path) -> float:
    out = _run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(path)]
    ).stdout
    return float(out.strip())


def make_working_copy(src: Path, dst: Path) -> None:
    """Mono 16 kHz mp3 at 48 kbps: small enough for upload caps, fine for speech."""
    _run(["ffmpeg", "-y", "-v", "error", "-i", str(src), "-ac", "1", "-ar", "16000",
          "-c:a", "libmp3lame", "-b:a", "48k", str(dst)])


def parse_silencedetect(stderr: str) -> list[tuple[float, float]]:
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


def detect_silences(path: Path, noise_db: float = -35.0, min_seconds: float = 0.6) -> list[tuple[float, float]]:
    result = _run(["ffmpeg", "-nostats", "-i", str(path), "-af",
                   f"silencedetect=noise={noise_db}dB:d={min_seconds}", "-f", "null", "-"])
    return parse_silencedetect(result.stderr)


def plan_cuts(duration: float, silences: list[tuple[float, float]],
              target: float = 600.0, window: float = 45.0) -> list[float]:
    """Chunk boundaries near every `target` seconds, snapped to the midpoint of the
    nearest silence within `window`; hard cut when there is none."""
    if not target > 0:
        raise ValueError(f"target must be positive, got {target}")  # a non-positive step never ends
    midpoints = [(s + e) / 2 for s, e in silences]
    bounds = [0.0]
    t = target
    while t < duration - target / 4:  # avoid a tiny trailing chunk
        candidates = [m for m in midpoints if abs(m - t) <= window and m > bounds[-1] + 60.0]
        cut = min(candidates, key=lambda m: abs(m - t)) if candidates else t
        bounds.append(round(cut, 3))
        t = bounds[-1] + target
    bounds.append(duration)
    return bounds


def _cut(work: Path, start: float, seconds: float, dst: Path) -> None:
    _run(["ffmpeg", "-y", "-v", "error", "-ss", f"{start:.3f}", "-t", f"{seconds:.3f}",
          "-i", str(work), "-c", "copy", str(dst)])


def cut_chunks(work: Path, bounds: list[float], out_dir: Path) -> list[Part]:
    out_dir.mkdir(parents=True, exist_ok=True)
    parts = []
    for i, (start, end) in enumerate(zip(bounds, bounds[1:])):
        dst = out_dir / f"chunk-{i:03d}.mp3"
        _cut(work, start, end - start, dst)
        parts.append(Part(i, start, end, dst))
    return parts


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _verify_original(source: Path, original: Path, prep_json: Path) -> tuple[int, str]:
    """Return (size, sha256) of the source, making sure original.mp3 is a faithful copy of it.

    When the source is gone (offline OneDrive, moved file), fall back to the hash that the earlier
    prep run recorded in prep.json, and compare the preserved original against that instead.
    """
    if source.exists():
        if not original.exists():
            shutil.copyfile(source, original)
            original.chmod(0o444)
        digest = sha256_of(source)
        if sha256_of(original) != digest:
            raise ValueError(f"{original} does not match the source {source}; delete it and re-run prep")
        return source.stat().st_size, digest
    recorded = json.loads(prep_json.read_text()) if prep_json.exists() else {}
    if not original.exists() or not recorded.get("source_sha256"):
        raise FileNotFoundError(
            f"source {source} is missing and there is no {original} with a sha256 recorded in {prep_json} to reuse"
        )
    if sha256_of(original) != recorded["source_sha256"]:
        raise ValueError(
            f"{original} does not match the recorded source sha256 in {prep_json} and the source {source} "
            "is missing; restore the source or delete audio/ and re-run prep"
        )
    return recorded.get("source_size", original.stat().st_size), recorded["source_sha256"]


def prepare(source: Path, audio_dir: Path, target: float = 600.0, smoke_seconds: float = 300.0) -> JSON:
    audio_dir.mkdir(parents=True, exist_ok=True)
    original = audio_dir / "original.mp3"
    source_size, source_sha256 = _verify_original(source, original, audio_dir / "prep.json")
    work = audio_dir / "work.mp3"
    make_working_copy(original, work)
    duration = probe_duration(work)
    silences = detect_silences(work)
    parts = cut_chunks(work, plan_cuts(duration, silences, target), audio_dir / "chunks")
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
    (audio_dir / "prep.json").write_text(json.dumps(info, indent=2))
    return info


def load_parts(audio_dir: Path, mode: str, smoke: bool) -> list[Part]:
    info = json.loads((audio_dir / "prep.json").read_text())
    if smoke:
        return [Part(0, 0.0, info["smoke_seconds"], Path(info["smoke"]))]
    if mode == "whole":
        return [Part(0, 0.0, info["duration"], Path(info["work"]))]
    return [Part(c["index"], c["start"], c["end"], Path(c["path"])) for c in info["chunks"]]
