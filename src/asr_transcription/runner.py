"""Run one contender over its parts, caching raw responses on disk."""

from __future__ import annotations

import hashlib
import json
import os
import time
from collections.abc import Callable
from pathlib import Path

import httpx

from .audio import Part
from .audit import RESULT_FILES
from .contenders import DEFAULT_HINTS_FILE, Contender
from .schema import JSON
from .vendors import CALLERS, LAST_RESPONSE_INFO, ApiError, elevenlabs_field_names, with_retries


def _log(path: Path, record: JSON) -> None:
    with path.open("a") as fh:
        fh.write(json.dumps(record) + "\n")


def _write_atomic(path: Path, text: str) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text)
    os.replace(tmp, path)


def _meta_for(c: Contender, part: Part, parts_mode: str, hints: list[str] | None = None) -> JSON:
    """The sidecar for one part: what must match for a raw response to be reused or built from.

    #CRITICAL: a contender with its own hints file also records a digest of the hints it sent, so
    editing that file makes its paid cache stale. The default-file contenders keep exactly the five
    keys their existing caches were written with. #VERIFY: tests/test_book_contender.py::
    test_original_contenders_keep_the_exact_sidecar_they_always_had.
    """
    meta: JSON = {"parts_mode": parts_mode, "start": part.start, "end": part.end,
                  "name": part.path.name, "contender": c.id}
    if c.hints_file != DEFAULT_HINTS_FILE:
        if hints is None:
            raise ValueError(f"{c.id} uses its own hints file; pass the hints so the cache can be checked")
        meta["hints_sha256"] = hashlib.sha256("\n".join(hints).encode()).hexdigest()
    if c.api == "elevenlabs_stt":
        # Field names only (never values): changing the request makes the paid cache stale.
        meta["request_fields"] = elevenlabs_field_names(c)
    return meta


class StaleRawError(RuntimeError):
    """The raw files on disk do not belong to the parts a summary describes."""


# Derived from the raw files and the summary: a new run makes them stale, so it removes them first.
_DERIVED_FILES = ("summary.json", "normalized.json", "transcript.html")


def _clear_derived(out_dir: Path) -> None:
    """Remove the summary and everything built from it before a run starts.

    #CRITICAL: a run that fails part-way must not leave a summary.json claiming success, or `build`
    would trust it over raw files from two different runs (whole vs chunks) and render a partial
    meeting as the whole one. #VERIFY: tests/test_runner.py::test_run_start_removes_the_old_summary_and_derived_files.
    """
    for name in _DERIVED_FILES:
        (out_dir / name).unlink(missing_ok=True)
    for name in RESULT_FILES:  # an audit of the old page would otherwise outlive it
        (out_dir / "audit" / name).unlink(missing_ok=True)


def load_verified_raws(
    c: Contender, parts: list[Part], parts_mode: str, raw_dir: Path, hints: list[str] | None = None
) -> list[JSON]:
    """The raw response of every part, each checked against its sidecar.

    A sidecar is the record of which part (mode, time range, file, contender) wrote the raw file next
    to it. Raises StaleRawError when one is missing, unreadable or differs from what the current prep
    and the summary's mode would produce, so a mix of two runs is refused instead of rendered. A
    contender with its own hints file also needs `hints`, so an edited list is refused too.
    """
    raws: list[JSON] = []
    for part in parts:
        stem = f"part-{part.index:03d}"
        expected = _meta_for(c, part, parts_mode, hints)
        try:
            actual = json.loads((raw_dir / f"{stem}.meta.json").read_text())
        except (OSError, ValueError) as exc:
            raise StaleRawError(
                f"{stem}: sidecar is missing or unreadable ({type(exc).__name__}); "
                f"re-run `asr-transcription run {c.id}` before building"
            ) from None
        if actual != expected:
            differs = sorted(k for k in expected if not isinstance(actual, dict) or actual.get(k) != expected[k])
            raise StaleRawError(
                f"{stem}: raw file was not written for {parts_mode} part {part.index} of the current prep "
                f"(sidecar differs in: {', '.join(differs)}); re-run `asr-transcription run {c.id}` before building"
            )
        raws.append(json.loads((raw_dir / f"{stem}.json").read_text()))
    return raws


def _load_cached(raw_path: Path, meta_path: Path, expected: JSON) -> JSON | None:
    """The cached raw response, only if its sidecar matches this part; any problem is a miss."""
    try:
        if json.loads(meta_path.read_text()) != expected:
            return None
        raw = json.loads(raw_path.read_text())
    except (OSError, ValueError):
        return None
    return raw if isinstance(raw, dict) else None


def _previous_run_fell_back(out_dir: Path) -> bool:
    try:
        summary = json.loads((out_dir / "summary.json").read_text())
    except (OSError, ValueError):
        return False
    return isinstance(summary, dict) and summary.get("fallback") is True and summary.get("parts_mode") == "chunks"


def _reported_cost(raws: list[JSON]) -> float | None:
    costs = [r["usage"]["cost"] for r in raws if isinstance(r.get("usage"), dict) and "cost" in r["usage"]]
    return round(sum(costs), 4) if costs else None


def _record_single_attempt_failure(c: Contender, part: Part, exc: Exception, key: str, raw_dir: Path,
                                   log_path: Path, seconds: float) -> None:
    """Keep the error body (key redacted) and the response headers of a failed single-attempt call.

    The headers may show whether the failed call was billed. Nothing is written under the part-NNN names,
    so a failure can never be read back as a result.
    """
    info = LAST_RESPONSE_INFO.pop(c.id, None)
    reason: int | str = exc.status_code if isinstance(exc, ApiError) else type(exc).__name__
    failure: JSON = {"contender": c.id, "part": part.index, "reason": reason, "seconds": round(seconds, 2)}
    if isinstance(exc, ApiError):
        failure["status"] = exc.status_code
        failure["body"] = exc.body.replace(key, "[REDACTED]") if key else exc.body
    if info is not None:
        failure["response"] = info
    _write_atomic(raw_dir / "failure.json", json.dumps(failure))
    _log(log_path, {"event": "failed", **{k: v for k, v in failure.items() if k != "body"}})


def run_contender(
    c: Contender,
    parts: list[Part],
    key: str,
    hints: list[str],
    out_dir: Path,
    client: httpx.Client,
    *,
    parts_mode: str,
    fallback: bool = False,
    force: bool = False,
    sleep: Callable[[float], None] = time.sleep,
) -> list[JSON]:
    out_dir.mkdir(parents=True, exist_ok=True)
    _clear_derived(out_dir)
    raw_dir = out_dir / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    log_path = out_dir / "run.log"
    caller = CALLERS[c.api]
    wall0 = time.monotonic()
    raws: list[JSON] = []
    for part in parts:
        raw_path = raw_dir / f"part-{part.index:03d}.json"
        meta_path = raw_dir / f"part-{part.index:03d}.meta.json"
        expected = _meta_for(c, part, parts_mode, hints)
        cached = None if force else _load_cached(raw_path, meta_path, expected)
        if cached is not None:
            _log(log_path, {"contender": c.id, "part": part.index, "cached": True})
            raws.append(cached)
            continue
        t0 = time.monotonic()
        if c.single_attempt:  # one paid request, never repeated: fail, keep what the vendor said, and stop
            try:
                raw = caller(client, key, c, part, hints)
            except Exception as exc:
                _record_single_attempt_failure(c, part, exc, key, raw_dir, log_path, time.monotonic() - t0)
                raise
        else:
            raw = with_retries(lambda p=part: caller(client, key, c, p, hints), sleep=sleep)
        # The sidecar is written last, so a crash between the two leaves a raw file that reads as a miss.
        meta_path.unlink(missing_ok=True)
        _write_atomic(raw_path, json.dumps(raw))
        _write_atomic(meta_path, json.dumps(expected))
        record: JSON = {"contender": c.id, "part": part.index, "cached": False,
                        "seconds": round(time.monotonic() - t0, 2),
                        "audio_seconds": round(part.end - part.start, 2)}
        if c.id in LAST_RESPONSE_INFO:  # status and allow-listed headers of the call just made
            record["response"] = LAST_RESPONSE_INFO.pop(c.id)
        _log(log_path, record)
        raws.append(raw)
    minutes = sum(p.end - p.start for p in parts) / 60
    summary = {
        "contender": c.id,
        "model": c.model,
        "parts": len(parts),
        "parts_mode": parts_mode,
        "fallback": fallback,
        "audio_minutes": round(minutes, 2),
        "wall_seconds": round(time.monotonic() - wall0, 2),
        "estimated_cost_usd": None if c.price_per_min is None else round(minutes * c.price_per_min, 4),
        "reported_cost_usd": _reported_cost(raws),
    }
    _write_atomic(out_dir / "summary.json", json.dumps(summary, indent=2))
    return raws


def run_with_fallback(
    c: Contender,
    primary_parts: list[Part],
    chunk_parts: list[Part] | None,
    key: str,
    hints: list[str],
    out_dir: Path,
    client: httpx.Client,
    *,
    force: bool = False,
    sleep: Callable[[float], None] = time.sleep,
) -> list[JSON]:
    """Whole-file contenders retry as chunks when the vendor times out (HTTP 504 or read timeout).

    A single-attempt contender (native ElevenLabs) never does: a failure is raised after one request.
    """
    if c.single_attempt:
        return run_contender(c, primary_parts, key, hints, out_dir, client,
                             parts_mode="whole" if c.mode == "whole" else "chunks", force=force, sleep=sleep)
    if c.mode == "whole" and chunk_parts is not None:
        # A previous run already fell back: do not repeat the failed whole-file call (force opts back in).
        if force or not _previous_run_fell_back(out_dir):
            try:
                return run_contender(c, primary_parts, key, hints, out_dir, client,
                                     parts_mode="whole", force=force, sleep=sleep)
            except (ApiError, httpx.ReadTimeout) as exc:
                if isinstance(exc, ApiError) and exc.status_code != 504:
                    raise
                reason = exc.status_code if isinstance(exc, ApiError) else "ReadTimeout"
                _log(out_dir / "run.log", {"contender": c.id, "event": "fallback_to_chunks", "reason": reason})
        return run_contender(c, chunk_parts, key, hints, out_dir, client,
                             parts_mode="chunks", fallback=True, force=force, sleep=sleep)
    return run_contender(c, primary_parts, key, hints, out_dir, client,
                         parts_mode="whole" if c.mode == "whole" else "chunks", force=force, sleep=sleep)
