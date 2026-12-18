"""Command line entry point: prep, run, build, audit, report, shape."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

import httpx

from .audio import load_parts, prepare
from .audit import run_audit
from .config import load_agenda, load_hints, load_terms
from .contenders import CONTENDERS, KEY_FOR_VENDOR
from .env import MissingKeyError, load_keys, require_keys
from .normalize import normalize
from .render import render_page
from .report import build_report
from .runner import run_with_fallback
from .vendors import TIMEOUT, ApiError


def describe_shape(obj, depth: int = 4):
    """Key names and value types only, to compare a real response with parser assumptions."""
    if depth == 0:
        return type(obj).__name__
    if isinstance(obj, dict):
        return {k: describe_shape(v, depth - 1) for k, v in obj.items()}
    if isinstance(obj, list):
        return [describe_shape(obj[0], depth - 1)] if obj else []
    return type(obj).__name__


def _select(name: str) -> list[str]:
    if name == "all":
        return list(CONTENDERS)
    if name not in CONTENDERS:
        raise SystemExit(f"unknown contender {name!r}; choose from: all, {', '.join(CONTENDERS)}")
    return [name]


def _run_dir(root: Path, smoke: bool) -> Path:
    return root / "results" / ("smoke" if smoke else "full")


def cmd_prep(args) -> int:
    info = prepare(Path(args.source), Path(args.root) / "audio", target=args.target)
    print(f"duration {info['duration']:.1f}s, {len(info['chunks'])} chunks, {info['silences_found']} silences found")
    return 0


def _redact(text: str, secrets: list[str]) -> str:
    for secret in secrets:
        if secret:
            text = text.replace(secret, "[redacted]")
    return text


def _describe_failure(exc: Exception, keys: dict[str, str]) -> str:
    """One safe line for a failed contender: never the vendor body, never a key value.

    #CRITICAL: ApiError.body is vendor text that can echo credentials or account details.
    #VERIFY: tests/test_cli.py::test_run_failure_prints_status_only_never_body_or_key.
    """
    if isinstance(exc, ApiError):
        if exc.status_code in (401, 403):
            reason = "authentication or permission rejected"
        elif exc.status_code == 429:
            reason = "rate limited"
        elif exc.status_code >= 500:
            reason = "vendor server error"
        elif exc.status_code >= 400:
            reason = "request rejected"
        else:
            reason = "error or unusable response body"
        return f"HTTP {exc.status_code} ({reason})"
    return _redact(f"{type(exc).__name__}: {exc}", list(keys.values()))[:200]


def cmd_run(args) -> int:
    root = Path(args.root)
    keys = load_keys()
    hints = load_hints(root / "config" / "keyterms.txt")
    audio = root / "audio"
    failed = []
    # httpx's default 5 s timeout would fail every long vendor call, so pass vendors.TIMEOUT.
    with httpx.Client(timeout=TIMEOUT) as client:
        for cid in _select(args.contender):
            c = CONTENDERS[cid]
            try:
                require_keys(keys, [KEY_FOR_VENDOR[c.vendor]])
                primary = load_parts(audio, c.mode, args.smoke)
                chunks = load_parts(audio, "chunks", False) if (c.mode == "whole" and not args.smoke) else None
                run_with_fallback(c, primary, chunks, keys[KEY_FOR_VENDOR[c.vendor]], hints,
                                  _run_dir(root, args.smoke) / cid, client, force=args.force)
                print(f"{cid}: ok")
            except (MissingKeyError, ApiError, httpx.HTTPError) as exc:
                print(f"{cid}: FAILED {_describe_failure(exc, keys)}", file=sys.stderr)
                failed.append(cid)
    return 1 if failed else 0


def cmd_build(args) -> int:
    root = Path(args.root)
    run_dir = _run_dir(root, args.smoke)
    agenda = load_agenda(root / "config" / "agenda.json")
    for cid in _select(args.contender):
        c, out = CONTENDERS[cid], run_dir / cid
        if not (out / "summary.json").exists():
            print(f"{cid}: no results, skipping")
            continue
        mode = json.loads((out / "summary.json").read_text())["parts_mode"]
        parts = load_parts(root / "audio", mode, args.smoke)
        raws = [json.loads((out / "raw" / f"part-{p.index:03d}.json").read_text()) for p in parts]
        transcript = normalize(c, list(zip(parts, raws)))
        (out / "normalized.json").write_text(json.dumps(transcript.to_dict(), indent=2))
        (out / "transcript.html").write_text(render_page(transcript, c.label, agenda, date.today().isoformat()))
        print(f"{cid}: built {len(transcript.segments)} segments")
    return 0


def cmd_audit(args) -> int:
    root = Path(args.root)
    run_dir = _run_dir(root, args.smoke)
    for cid in _select(args.contender):
        html = run_dir / cid / "transcript.html"
        if html.exists():
            run_audit(html, run_dir / cid / "audit", root)
            print(f"{cid}: audited")
    return 0


def cmd_report(args) -> int:
    root = Path(args.root)
    run_dir = _run_dir(root, args.smoke)
    text = build_report(run_dir, load_terms(root / "scoring" / "spot_terms.txt"))
    (run_dir / "REPORT.md").write_text(text)
    print(f"wrote {run_dir / 'REPORT.md'}")
    return 0


def cmd_shape(args) -> int:
    print(json.dumps(describe_shape(json.loads(Path(args.path).read_text())), indent=2))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="asr-pilot")
    parser.add_argument("--root", default=".", help="project root (default: current directory)")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("prep", help="copy, re-encode and chunk the source MP3")
    p.add_argument("--source", required=True)
    p.add_argument("--target", type=float, default=600.0)
    p.set_defaults(func=cmd_prep)

    for name, func in (("run", cmd_run), ("build", cmd_build), ("audit", cmd_audit)):
        p = sub.add_parser(name)
        p.add_argument("contender", help="a contender id or 'all'")
        p.add_argument("--smoke", action="store_true", help="use the 5-minute clip and results/smoke")
        if name == "run":
            p.add_argument("--force", action="store_true", help="ignore cached raw responses")
        p.set_defaults(func=func)

    p = sub.add_parser("report")
    p.add_argument("--smoke", action="store_true")
    p.set_defaults(func=cmd_report)

    p = sub.add_parser("shape", help="print key names and types of a raw response")
    p.add_argument("path")
    p.set_defaults(func=cmd_shape)

    args = parser.parse_args(argv)
    return args.func(args)
