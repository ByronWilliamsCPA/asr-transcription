"""Command line entry point: prep, run, build, audit, report, review-page, review-tally, shape, crosscheck."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import traceback
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

import httpx

from . import crosscheck as cc
from .audio import load_parts, prepare
from .audit import RESULT_FILES, run_audit
from .config import load_agenda, load_hints, load_terms
from .contenders import (
    BOOK_HINTS_FILE,
    CONTENDERS,
    DEFAULT_HINTS_FILE,
    KEY_FOR_VENDOR,
)
from .env import load_keys, load_keys_for_redaction, redact, require_keys
from .normalize import normalize
from .render import render_page
from .report import build_report
from .review import ReviewError, clean_text, organiser_limits, tally_files, write_review
from .runner import load_verified_raws, run_with_fallback
from .vendors import TIMEOUT, ApiError

if TYPE_CHECKING:
    from collections.abc import Generator

    from .contenders import Contender


def describe_shape(
    obj: object, depth: int = 4
) -> str | dict[str, object] | list[object]:
    """Describe the shape of a decoded JSON value: key names and value types only, no values.

    This lets a real response be compared with parser assumptions without printing its content.

    Args:
        obj (object): A decoded JSON value.
        depth (int): How many levels of nesting to descend; a value at depth 0 is named by its type.

    Returns:
        str | dict[str, object] | list[object]: The type name for a scalar or a value at depth 0;
            for a dict, the same shape per key; for a list, a one-item list with the shape of the
            first element, or an empty list.
    """
    if depth == 0:
        return type(obj).__name__
    if isinstance(obj, dict):
        return {k: describe_shape(v, depth - 1) for k, v in obj.items()}
    if isinstance(obj, list):
        return [describe_shape(obj[0], depth - 1)] if obj else []
    return type(obj).__name__


def _select(name: str, *, for_run: bool = False) -> list[str]:
    """Contender ids for a name. For `run`, `all` leaves out explicit-only (paid, experimental) contenders.

    Args:
        name (str): A contender id, or "all".
        for_run (bool): True for the `run` command, which skips explicit-only contenders under "all"
            and says so on stderr.

    Returns:
        list[str]: The selected contender ids.

    Raises:
        SystemExit: If `name` is neither "all" nor a known contender id.
    """
    if name == "all":
        if for_run:
            skipped = [cid for cid, c in CONTENDERS.items() if c.explicit_only]
            if skipped:
                print(
                    f"run all: skipping {', '.join(skipped)} (explicit id only, run it by name)",
                    file=sys.stderr,
                )
            return [cid for cid, c in CONTENDERS.items() if not c.explicit_only]
        return list(CONTENDERS)
    if name not in CONTENDERS:
        msg = f"unknown contender {name!r}; choose from: all, {', '.join(CONTENDERS)}"
        raise SystemExit(msg)
    return [name]


def _run_dir(root: Path, *, smoke: bool) -> Path:
    """The results folder for a smoke or a full run.

    Args:
        root (Path): The project root.
        smoke (bool): True for results/smoke, False for results/full.

    Returns:
        Path: The folder, not necessarily existing.
    """
    return root / "results" / ("smoke" if smoke else "full")


MIN_TARGET_SECONDS = 60.0


def _target_seconds(value: str) -> float:
    """argparse type for --target: a chunk length of at least MIN_TARGET_SECONDS.

    Args:
        value (str): The command-line text.

    Returns:
        float: The chunk length in seconds.

    Raises:
        argparse.ArgumentTypeError: If the text is not a number, or is below MIN_TARGET_SECONDS.
    """
    try:
        seconds = float(value)
    except ValueError:
        msg = f"invalid number: {value!r}"
        raise argparse.ArgumentTypeError(msg) from None
    if not seconds >= MIN_TARGET_SECONDS:  # also rejects nan
        msg = f"must be at least {MIN_TARGET_SECONDS:g} seconds, got {value}"
        raise argparse.ArgumentTypeError(msg)
    return seconds


def cmd_prep(args: argparse.Namespace) -> int:
    """Prepare the source recording: working copy, chunks and smoke clip.

    Args:
        args (argparse.Namespace): Parsed arguments with `source`, `root` and `target`.

    Returns:
        int: The exit status, always 0.
    """
    info = prepare(Path(args.source), Path(args.root) / "audio", target=args.target)
    print(
        f"duration {info['duration']:.1f}s, {len(info['chunks'])} chunks, {info['silences_found']} silences found"
    )
    return 0


ERROR_BODY_CHARS = 300
STDERR_TAIL_CHARS = 400


def _describe_failure(
    exc: Exception, keys: dict[str, str], *, show_body: bool = False
) -> str:
    """One safe line for a failed contender: never a key value, vendor body only on request.

    #CRITICAL: ApiError.body is vendor text that can echo credentials or account details; it is
    printed only with --show-error-body, and only after key redaction.
    #VERIFY: tests/test_cli.py::test_run_default_hides_error_body and
    test_run_show_error_body_prints_redacted_truncated_body.

    Args:
        exc (Exception): The failure.
        keys (dict[str, str]): The loaded API keys, whose values are scrubbed from the line.
        show_body (bool): True to append the vendor's response body for an ApiError.

    Returns:
        str: One line: the HTTP status and a reason for an ApiError, otherwise the exception type
            and message cut to 200 characters; redacted either way.
    """
    secrets = list(keys.values())
    if isinstance(exc, ApiError):
        if exc.status_code in (401, 403):
            reason = "authentication or permission rejected"
        elif exc.status_code == 402:
            reason = "payment required (account balance too low)"
        elif exc.status_code == 429:
            reason = "rate limited"
        elif exc.status_code >= 500:
            reason = "vendor server error"
        elif exc.status_code >= 400:
            reason = "request rejected"
        else:
            reason = "error or unusable response body"
        line = f"HTTP {exc.status_code} ({reason})"
        if show_body:
            body = redact(exc.body, secrets)[
                :ERROR_BODY_CHARS
            ]  # redact first so a key cannot straddle the cut
            line += f" body: {' '.join(body.split())}"
        return line
    return redact(f"{type(exc).__name__}: {exc}", secrets)[:200]


def _stderr_tail(exc: Exception, secrets: list[str]) -> str:
    """Last STDERR_TAIL_CHARS of the tool stderr, redacted first so a key cannot straddle the cut.

    Args:
        exc (Exception): The failure; its `stderr` attribute (text or bytes) is used if it has one.
        secrets (list[str]): The secret values to scrub.

    Returns:
        str: The redacted tail, or an empty string when the exception carries no stderr.
    """
    stderr = getattr(exc, "stderr", None) or ""
    if isinstance(stderr, bytes):
        stderr = stderr.decode("utf-8", "replace")
    return redact(stderr, secrets)[-STDERR_TAIL_CHARS:]


class _ContenderFailed(Exception):
    """Carrier for whatever one contender's step raised, so a loop can catch one specific type.

    Args:
        original (Exception): The exception that was raised; kept as `original` for the report.
    """

    def __init__(self, original: Exception) -> None:
        super().__init__(str(original))
        self.original = original


@contextmanager
def _isolate() -> Generator[None]:
    """Re-raise anything a contender's step raises as `_ContenderFailed`.

    Ruff's BLE001 accepts a broad `except Exception` only when the handler re-raises. Keeping that
    one broad catch here, and having each per-contender loop catch the specific carrier type,
    means one bad contender, even with a TypeError, is isolated without a lint suppression.
    `KeyboardInterrupt` and `SystemExit` are not `Exception`, so they still stop the run.

    Yields:
        None: Control to the guarded block.

    Raises:
        _ContenderFailed: If the guarded block raises any `Exception`.
    """
    try:
        yield
    except Exception as exc:
        raise _ContenderFailed(exc) from exc


def _report_unexpected(
    cid: str,
    exc: Exception,
    keys: dict[str, str],
    args: argparse.Namespace,
    *,
    show_body: bool = False,
) -> None:
    """One FAILED line per contender; with --debug also the traceback, redacted like the line.

    Args:
        cid (str): The contender id.
        exc (Exception): The failure.
        keys (dict[str, str]): The loaded API keys, whose values are scrubbed from the output.
        args (argparse.Namespace): Parsed arguments; `debug` turns on the traceback.
        show_body (bool): True to include the vendor's response body in the line.
    """
    print(
        f"{cid}: FAILED {_describe_failure(exc, keys, show_body=show_body)}",
        file=sys.stderr,
    )
    if args.debug:
        tb = "".join(traceback.format_exception(exc))
        print(redact(tb, list(keys.values())), file=sys.stderr)


def _hints_for(c: Contender, root: Path) -> list[str]:
    """The key terms for one contender. A contender with its own list must not silently run without it.

    #CRITICAL: load_hints returns [] for a missing file, which for the board-book variant would store
    an unboosted run under the boosted contender's name. #VERIFY: tests/test_book_contender.py::
    test_run_refuses_to_send_an_empty_list_for_a_contender_that_must_have_one.

    Args:
        c (Contender): The contender.
        root (Path): The project root that its hints file is relative to.

    Returns:
        list[str]: The hint terms, at most `c.max_hints`.

    Raises:
        FileNotFoundError: If a contender with its own hints file gets no terms from it.
    """
    hints = load_hints(root / c.hints_file, c.max_hints)
    if not hints and c.hints_file != DEFAULT_HINTS_FILE:
        msg = f"no key terms found in {c.hints_file}"
        raise FileNotFoundError(msg)
    return hints


def cmd_run(args: argparse.Namespace) -> int:
    """Send the audio to the selected contenders and store their raw responses.

    One contender that fails, for any reason, is reported and does not stop the others.

    Args:
        args (argparse.Namespace): Parsed arguments: `root`, `contender`, `smoke`, `force`,
            `show_error_body` and `debug`.

    Returns:
        int: 1 if any contender failed, otherwise 0.
    """
    root = Path(args.root)
    keys = load_keys()
    audio = root / "audio"
    failed = []
    # httpx's default 5 s timeout would fail every long vendor call, so pass vendors.TIMEOUT.
    with httpx.Client(timeout=TIMEOUT) as client:
        for cid in _select(args.contender, for_run=True):
            c = CONTENDERS[cid]
            # One bad contender (even a TypeError) must not stop the rest.
            try:
                with _isolate():
                    require_keys(keys, [KEY_FOR_VENDOR[c.vendor]])
                    hints = _hints_for(c, root)
                    primary = load_parts(audio, c.mode, smoke=args.smoke)
                    chunks = (
                        load_parts(audio, "chunks", smoke=False)
                        if (c.mode == "whole" and not args.smoke)
                        else None
                    )
                    run_with_fallback(
                        c,
                        primary,
                        chunks,
                        keys[KEY_FOR_VENDOR[c.vendor]],
                        hints,
                        _run_dir(root, smoke=args.smoke) / cid,
                        client,
                        force=args.force,
                    )
                print(f"{cid}: ok")
            except _ContenderFailed as failure:
                _report_unexpected(
                    cid, failure.original, keys, args, show_body=args.show_error_body
                )
                failed.append(cid)
    return 1 if failed else 0


def cmd_build(args: argparse.Namespace) -> int:
    """Normalize each selected contender's raw responses and render its transcript page.

    A contender with no summary.json is skipped. One that fails is reported and does not stop the
    others. A rebuilt page removes the old audit results for that contender.

    Args:
        args (argparse.Namespace): Parsed arguments: `root`, `contender`, `smoke` and `debug`.

    Returns:
        int: 1 if any contender failed, otherwise 0.
    """
    root = Path(args.root)
    run_dir = _run_dir(root, smoke=args.smoke)
    keys = (
        load_keys_for_redaction()
    )  # only to redact failure lines; a bad .env must not crash
    agenda = load_agenda(root / "config" / "agenda.json")
    failed = []
    for cid in _select(args.contender):
        c, out = CONTENDERS[cid], run_dir / cid
        if not (out / "summary.json").exists():
            print(f"{cid}: no results, skipping")
            continue
        # One bad contender (even a TypeError) must not stop the rest.
        try:
            with _isolate():
                mode = json.loads((out / "summary.json").read_text(encoding="utf-8"))[
                    "parts_mode"
                ]
                parts = load_parts(root / "audio", mode, smoke=args.smoke)
                # Only a contender with its own list needs it: its sidecar records the list it was run with.
                hints = (
                    _hints_for(c, root) if c.hints_file != DEFAULT_HINTS_FILE else None
                )
                raws = load_verified_raws(c, parts, mode, out / "raw", hints)
                transcript = normalize(c, list(zip(parts, raws, strict=True)))
                (out / "normalized.json").write_text(
                    json.dumps(transcript.to_dict(), indent=2), encoding="utf-8"
                )
                # A rewritten page invalidates any audit of the old one; drop it so the report cannot show it.
                for name in RESULT_FILES:
                    (out / "audit" / name).unlink(missing_ok=True)
                (out / "transcript.html").write_text(
                    render_page(
                        transcript,
                        c.label,
                        agenda,
                        datetime.now().astimezone().date().isoformat(),
                    ),
                    encoding="utf-8",
                )
                print(f"{cid}: built {len(transcript.segments)} segments")
        except _ContenderFailed as failure:
            _report_unexpected(cid, failure.original, keys, args)
            failed.append(cid)
    return 1 if failed else 0


# OSError covers FileNotFoundError and PermissionError (missing or non-executable binary).
AUDIT_ERRORS = (
    subprocess.CalledProcessError,
    subprocess.TimeoutExpired,
    OSError,
    RuntimeError,
    ValueError,
    KeyError,
)


def cmd_audit(args: argparse.Namespace) -> int:
    """Run Lighthouse and axe-core on each selected contender's transcript page.

    Args:
        args (argparse.Namespace): Parsed arguments: `root`, `contender` and `smoke`.

    Returns:
        int: 1 if any audit failed or nothing was audited, otherwise 0.
    """
    root = Path(args.root)
    run_dir = _run_dir(root, smoke=args.smoke)
    keys = (
        load_keys_for_redaction()
    )  # only to redact failure lines; a bad .env must not crash
    audited, failed = 0, []
    for cid in _select(args.contender):
        html = run_dir / cid / "transcript.html"
        if not html.exists():
            print(f"{cid}: skipped: no transcript.html")
            continue
        try:
            run_audit(html, run_dir / cid / "audit", root)
        except AUDIT_ERRORS as exc:
            print(
                f"{cid}: FAILED audit {_describe_failure(exc, keys)}", file=sys.stderr
            )
            tail = _stderr_tail(exc, list(keys.values()))
            if tail:
                print(
                    f"{cid}: tool stderr (last {STDERR_TAIL_CHARS} chars): {tail}",
                    file=sys.stderr,
                )
            failed.append(cid)
            continue
        audited += 1
        print(f"{cid}: audited")
    if not audited and not failed:
        print(
            "nothing was audited: no transcript.html found (run `build` first)",
            file=sys.stderr,
        )
        return 1
    return 1 if failed else 0


def cmd_report(args: argparse.Namespace) -> int:
    """Write REPORT.md for a run folder from the built contender results.

    Args:
        args (argparse.Namespace): Parsed arguments: `root` and `smoke`.

    Returns:
        int: 1 if the results folder or its normalized.json files are missing, otherwise 0.
    """
    root = Path(args.root)
    run_dir = _run_dir(root, smoke=args.smoke)
    if not run_dir.is_dir():
        print(
            f"no results directory at {run_dir}; run `run` and `build` first",
            file=sys.stderr,
        )
        return 1
    if not any((run_dir / cid / "normalized.json").exists() for cid in CONTENDERS):
        print(
            f"no contender results (normalized.json) under {run_dir}; run `build` first",
            file=sys.stderr,
        )
        return 1
    text = build_report(run_dir, load_terms(root / "scoring" / "spot_terms.txt"))
    (run_dir / "REPORT.md").write_text(text, encoding="utf-8")
    print(f"wrote {run_dir / 'REPORT.md'}")
    return 0


def _key_term_list(root: Path) -> list[str] | None:
    """The key-term list the book run was given, or None if the file is missing (counts are then skipped)."""
    path = root / BOOK_HINTS_FILE
    return load_terms(path) if path.is_file() else None


def cmd_review_page(args: argparse.Namespace) -> int:
    """Write the blinded human-review page and its key, then print the limits of the review.

    Args:
        args (argparse.Namespace): Parsed arguments: `root`, `run`, `baseline`, `seed` and `replace`.

    Returns:
        int: 1 if the page could not be written, otherwise 0.
    """
    root = Path(args.root)
    run_dir = _run_dir(root, smoke=False) / args.run
    try:
        html_path, key_path, count = write_review(
            run_dir,
            _run_dir(root, smoke=False) / args.baseline,
            load_agenda(root / "config" / "agenda.json"),
            seed=args.seed,
            replace=args.replace,
        )
    except (ReviewError, OSError, KeyError, ValueError) as exc:
        print(f"review-page: FAILED {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    print(f"wrote {html_path} ({count} passages) and {key_path}")
    print(
        "To keep the review blind, copy review.html alone into a separate empty folder for the reviewer, and keep "
        "review-key.json out of the reviewer's reach until the answers are in."
    )
    print()
    try:
        print(organiser_limits(run_dir, _key_term_list(root)))
    except (ReviewError, OSError) as exc:
        print(
            f"review-page: could not list the limits of the review: {clean_text(str(exc), 300)}",
            file=sys.stderr,
        )
    return 0


def cmd_review_tally(args: argparse.Namespace) -> int:
    """Resolve a reviewer's exported answers against the key and print the tally.

    Args:
        args (argparse.Namespace): Parsed arguments: `root`, `answers`, `run` and `key`.

    Returns:
        int: 1 if the answers or key could not be tallied, otherwise 0.
    """
    root = Path(args.root)
    key_path = (
        Path(args.key)
        if args.key
        else _run_dir(root, smoke=False) / args.run / "review-key.json"
    )
    try:
        print(tally_files(Path(args.answers), key_path, _key_term_list(root)))
    except (ReviewError, OSError) as exc:
        print(f"review-tally: {clean_text(str(exc), 300)}", file=sys.stderr)
        return 1
    return 0


def cmd_shape(args: argparse.Namespace) -> int:
    """Print the key names and value types of a JSON file.

    Args:
        args (argparse.Namespace): Parsed arguments with `path`.

    Returns:
        int: The exit status, always 0.
    """
    print(
        json.dumps(
            describe_shape(json.loads(Path(args.path).read_text(encoding="utf-8"))),
            indent=2,
        )
    )
    return 0


def cmd_crosscheck(args: argparse.Namespace) -> int:
    """Offline: align the native ElevenLabs run with each Deepgram run and size two-model review policies.

    Args:
        args (argparse.Namespace): Parsed arguments: `root`, `dg_runs`, `el`, `openrouter`,
            `no_openrouter`, `no_self_check`, `duration`, `per_cell`, `fuzzy` and `out`.

    Returns:
        int: 1 if no Deepgram run was named or a run's words file is missing, otherwise 0.
    """
    root = Path(args.root)
    dg_runs = [r for r in args.dg_runs.split(",") if r]
    if not dg_runs:
        print(
            "crosscheck: --dg-runs needs at least one Deepgram run folder",
            file=sys.stderr,
        )
        return 1
    try:
        el_words = cc.load_run_words(root, args.el)
        dg_words = {run: cc.load_run_words(root, run) for run in dg_runs}
        third_words = (
            None if args.no_openrouter else cc.load_run_words(root, args.openrouter)
        )
    except FileNotFoundError as e:
        print(f"crosscheck: {e}", file=sys.stderr)
        return 1
    out = (
        root / "results" / "analysis" / "crosscheck"
        if args.out is None
        else Path(args.out)
    )
    out.mkdir(parents=True, exist_ok=True)
    config = root / "config"
    term_files = [
        config / "keyterms.txt",
        config / "keyterms_book.txt",
        config / "crosscheck_terms.txt",
    ]
    groups = cc.load_term_groups(term_files)
    sent = {
        "default": {t.lower() for t in cc.load_term_groups([term_files[0]])},
        "book": {t.lower() for t in cc.load_term_groups([term_files[1]])},
    }
    # What each run was sent: every run but the book variant used the default list (verified in code and meta).
    sent_by_run = {
        run: sent["book"] if run.endswith("-book") else sent["default"]
        for run in [*dg_runs, args.el]
    }
    stats_a, third = cc.NormStats(), None
    a_tokens = cc.normalize_words(el_words, stats_a)
    if third_words is not None:
        third = cc.normalize_words(third_words)
    last_end = max(
        (w.end for words in (el_words, *dg_words.values()) for w in words), default=0.0
    )
    duration, duration_source, duration_warnings = cc.resolve_duration(
        args.duration, last_end
    )
    for warning in duration_warnings:
        print(f"crosscheck: {warning}", file=sys.stderr)
    result: cc.Row = {
        "duration": duration,
        "duration_source": duration_source,
        "primary": dg_runs[0],
        "el": args.el,
        "terms": len(groups),
        "variants": {},
        "twins": {"words": dict(cc.DEFAULT_TWINS), "in_sample": True},
        "duration_warnings": duration_warnings,
    }
    if not args.no_self_check:
        checks = {args.el: el_words, **dg_words}
        if third_words is not None:
            checks[args.openrouter] = third_words
        result["self_check"] = cc.self_check(checks)
    vocab = cc.name_vocab(groups)
    index_a = cc.TokenIndex(a_tokens)
    samples: cc.Row = {}
    for run, words in dg_words.items():
        stats_b = cc.NormStats()
        b_tokens = cc.normalize_words(words, stats_b)
        align_stats = cc.AlignStats()
        positions = cc.align(a_tokens, b_tokens, align_stats)
        sent_run = {args.el: sent_by_run[args.el], run: sent_by_run[run]}
        result["variants"][run] = cc.analyse_variant(
            positions,
            a_tokens,
            b_tokens,
            third,
            groups,
            sent_run,
            duration,
            args.fuzzy,
            stats_a,
            stats_b,
            index_a,
            align_stats,
        )
        suffix = "" if run == dg_runs[0] else f"-{run.removeprefix('deepgram-nova-3-')}"
        (out / f"alignment{suffix}.json").write_text(
            json.dumps(
                {
                    "a": args.el,
                    "b": run,
                    "cutoff": 0.90,
                    "positions": cc.alignment_rows(positions, vocab, 0.90),
                }
            ),
            encoding="utf-8",
        )
        samples[run] = cc.audit_sample(positions, 0.90, 0.90, args.per_cell)
    primary = dg_runs[0]
    (out / "tables.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
    (out / "tables.md").write_text(cc.tables_markdown(result), encoding="utf-8")
    (out / "audit-sample.json").write_text(
        json.dumps(
            {
                "a": args.el,
                "b": primary,
                "cutoff": 0.90,
                "seed": 20261220,
                "cells": samples[primary],
            },
            indent=1,
        ),
        encoding="utf-8",
    )
    print(f"wrote {out}")
    return 0


def main(argv: list[str] | None = None) -> int:
    """Parse the command line and run the chosen subcommand.

    Args:
        argv (list[str] | None): The arguments after the program name; None reads `sys.argv`.

    Returns:
        int: The exit status of the subcommand.
    """
    parser = argparse.ArgumentParser(prog="asr-transcription")
    parser.add_argument(
        "--root", default=".", help="project root (default: current directory)"
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="print a key-redacted traceback for each failed contender",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("prep", help="copy, re-encode and chunk the source MP3")
    p.add_argument("--source", required=True)
    p.add_argument(
        "--target",
        type=_target_seconds,
        default=600.0,
        help="chunk length in seconds, at least 60 (default 600)",
    )
    p.set_defaults(func=cmd_prep)

    for name, func in (("run", cmd_run), ("build", cmd_build), ("audit", cmd_audit)):
        p = sub.add_parser(name)
        p.add_argument("contender", help="a contender id or 'all'")
        p.add_argument(
            "--smoke",
            action="store_true",
            help="use the 5-minute clip and results/smoke",
        )
        if name == "run":
            p.add_argument(
                "--force", action="store_true", help="ignore cached raw responses"
            )
            p.add_argument(
                "--show-error-body",
                action="store_true",
                help="also print the first 300 characters of a vendor error body, key-redacted",
            )
        p.set_defaults(func=func)

    p = sub.add_parser("report")
    p.add_argument("--smoke", action="store_true")
    p.set_defaults(func=cmd_report)

    p = sub.add_parser(
        "review-page",
        help="write the blinded human-review page for the changed passages",
    )
    p.add_argument(
        "--run",
        default="deepgram-nova-3-book",
        help="the key-term run folder under results/full",
    )
    p.add_argument(
        "--baseline",
        default="deepgram-nova-3",
        help="the baseline run folder under results/full",
    )
    p.add_argument(
        "--seed",
        type=int,
        default=None,
        help="A/B assignment seed. Default: a random 64-bit seed stored only in review-key.json "
        "(an existing key for the same passages keeps its seed). Give one only for tests",
    )
    p.add_argument(
        "--replace",
        action="store_true",
        help="overwrite an existing review-key.json that belongs to a different page",
    )
    p.set_defaults(func=cmd_review_page)

    p = sub.add_parser(
        "review-tally", help="resolve a reviewer's exported answers against the key"
    )
    p.add_argument("answers", help="the JSON file exported from the review page")
    p.add_argument(
        "--run",
        default="deepgram-nova-3-book",
        help="the key-term run folder under results/full",
    )
    p.add_argument("--key", help="path to review-key.json (default: in the run folder)")
    p.set_defaults(func=cmd_review_tally)

    p = sub.add_parser("shape", help="print key names and types of a raw response")
    p.add_argument("path")
    p.set_defaults(func=cmd_shape)

    p = sub.add_parser(
        "crosscheck",
        help="offline: compare the ElevenLabs and Deepgram runs and size review policies",
    )
    p.add_argument(
        "--dg-runs",
        default=",".join(cc.DEFAULT_DG_RUNS),
        help="comma-separated Deepgram run folders; the first is the primary",
    )
    p.add_argument(
        "--el", default=cc.DEFAULT_EL, help="the native ElevenLabs run folder (side A)"
    )
    p.add_argument(
        "--openrouter",
        default=cc.DEFAULT_OPENROUTER,
        help="chunked OpenRouter run for the term table",
    )
    p.add_argument(
        "--no-openrouter",
        action="store_true",
        help="leave out the OpenRouter third column",
    )
    p.add_argument(
        "--no-self-check",
        action="store_true",
        help="skip reproducing the earlier single-vendor numbers",
    )
    p.add_argument(
        "--duration",
        type=float,
        default=None,
        help="recording length in seconds (default: the 2026-12 meeting's length when the last word "
        "ends within 5%% of it, else the end of the last word)",
    )
    p.add_argument(
        "--per-cell", type=int, default=10, help="audit-sample windows per cell"
    )
    p.add_argument(
        "--fuzzy",
        type=float,
        default=0.75,
        help="fuzzy-match threshold for near variants of a term",
    )
    p.add_argument(
        "--out",
        default=None,
        help="output folder (default results/analysis/crosscheck)",
    )
    p.set_defaults(func=cmd_crosscheck)

    args = parser.parse_args(argv)
    return args.func(args)
