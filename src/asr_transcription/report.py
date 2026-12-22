"""Per-transcript stats, fixed-window excerpts, and the REPORT.md builder."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from .contenders import CONTENDERS
from .render import fmt_clock
from .schema import Transcript

if TYPE_CHECKING:
    from pathlib import Path

    from .schema import JSON

# The recording is 7224 s (prep.json), so all three windows end inside it (the last at 6720 s). A
# shorter recording would just show "(no text in this window)".
EXCERPT_STARTS = (0.0, 3600.0, 6600.0)  # opening, middle, near the end
EXCERPT_SECONDS = 120.0

CAVEAT = (
    "No output here can be certified as WCAG 2.1 AA compliant. SC 1.2.1 requires a text "
    "alternative that presents equivalent information, and without a verified reference an "
    "unreviewed machine transcript cannot promise that. The contenders are ranked as starting "
    "drafts for a human review pass, with an estimate of how much cleanup each appears to need."
)


def transcript_stats(t: Transcript, spot_terms: list[str]) -> JSON:
    """Count words, speakers, cues and segments, and how often each spot term occurs.

    Args:
        t (Transcript): The transcript.
        spot_terms (list[str]): The terms to count, case-insensitively, in the speech text.

    Returns:
        JSON: `words`, `speakers`, `cues`, `segments`, and `term_hits` (the count per term).
    """
    speech = [s for s in t.segments if s.kind == "speech"]
    text = " ".join(s.text for s in speech).lower()
    return {
        "words": sum(len(s.text.split()) for s in speech),
        "speakers": len({s.speaker for s in speech if s.speaker}),
        "cues": sum(1 for s in t.segments if s.kind == "cue"),
        "segments": len(t.segments),
        "term_hits": {term: text.count(term.lower()) for term in spot_terms},
    }


def excerpt(t: Transcript, start: float, seconds: float) -> str:
    """The segments that start inside a time window, one line each with a clock and speaker.

    Args:
        t (Transcript): The transcript.
        start (float): The window start in seconds.
        seconds (float): The window length in seconds.

    Returns:
        str: The lines, or "(no text in this window)" when no segment starts inside it.
    """
    lines = []
    for s in sorted(t.segments, key=lambda s: s.start):
        if start <= s.start < start + seconds:
            body = f"[{s.text}]" if s.kind == "cue" else s.text
            who = f" {s.speaker}:" if s.speaker and s.kind == "speech" else ""
            lines.append(f"[{fmt_clock(s.start)}]{who} {body}")
    return "\n".join(lines) if lines else "(no text in this window)"


def _load(run_dir: Path, cid: str) -> tuple[JSON, Transcript, JSON | None] | None:
    """Load what the report needs for one contender.

    Args:
        run_dir (Path): The folder that holds the contender folders.
        cid (str): The contender id.

    Returns:
        tuple[JSON, Transcript, JSON | None] | None: The run summary (empty when summary.json is
            missing), the transcript, and the audit summary (None when not audited); or None when the
            contender has no normalized.json.
    """
    base = run_dir / cid
    if not (base / "normalized.json").exists():
        return None
    summary_path = base / "summary.json"
    return (
        # A missing summary.json is treated as unknown values rather than a crash.
        json.loads(summary_path.read_text(encoding="utf-8"))
        if summary_path.exists()
        else {},
        Transcript.from_dict(
            json.loads((base / "normalized.json").read_text(encoding="utf-8"))
        ),
        json.loads((base / "audit" / "audit_summary.json").read_text(encoding="utf-8"))
        if (base / "audit" / "audit_summary.json").exists()
        else None,
    )


def _completed_parts(raw_dir: Path) -> int:
    """Count the raw parts whose sidecar was also written.

    Args:
        raw_dir (Path): The contender's raw folder.

    Returns:
        int: The number of part-NNN.json files that have a part-NNN.meta.json beside them.
    """
    # The runner writes the .meta.json sidecar after the raw response, so a pair is a completed part.
    return sum(
        1
        for p in raw_dir.glob("part-*.json")
        if not p.name.endswith(".meta.json") and p.with_suffix(".meta.json").exists()
    )


def _expected_parts(base: Path) -> int | None:
    """The number of parts that the run summary says the run had.

    Args:
        base (Path): The contender's result folder.

    Returns:
        int | None: The `parts` count, or None when summary.json is missing, unreadable or has no integer.
    """
    # summary.json is written only after the last part, and records how many parts the run had.
    try:
        parts = json.loads((base / "summary.json").read_text(encoding="utf-8")).get(
            "parts"
        )
    except (OSError, ValueError, AttributeError):
        return None
    return parts if isinstance(parts, int) else None


def _plural(n: int, noun: str) -> str:
    """Join a count and a noun, adding "s" unless the count is 1.

    Args:
        n (int): The count.
        noun (str): The singular noun.

    Returns:
        str: For example "1 raw part" or "3 raw parts".
    """
    return f"{n} {noun}" if n == 1 else f"{n} {noun}s"


def _without_results_note(run_dir: Path, cid: str) -> str:
    """What the disk shows about a contender that has no normalized.json, stated factually.

    Args:
        run_dir (Path): The folder that holds the contender folders.
        cid (str): The contender id.

    Returns:
        str: A one-line description of how far the run got.
    """
    base = run_dir / cid
    # The runner creates <contender>/raw before its first API call, so that directory means a run was
    # started. No directory: never started. Why a run produced nothing is not recorded on disk.
    if not (base / "raw").is_dir():
        return "not attempted, no results in this run; the reason, if known, is in the Recommendation"
    done, expected = _completed_parts(base / "raw"), _expected_parts(base)
    if done == 0:
        return "attempted, no results (see the Recommendation section)"
    if expected is None:
        return (
            f"run started, {_plural(done, 'raw part')} on disk, no run summary; "
            "run not confirmed finished, transcript not built"
        )
    if done == expected:
        return (
            f"run finished, {_plural(done, 'raw part')} on disk, transcript not built"
        )
    if done > expected:
        return (
            f"{_plural(done, 'raw part')} on disk but the run summary says {expected}; "
            "the counts differ, transcript not built"
        )
    return (
        f"run started, {done} of {expected} expected parts complete on disk; "
        "run not confirmed finished, transcript not built"
    )


def build_report(run_dir: Path, spot_terms: list[str]) -> str:
    """Build REPORT.md: run summary, statistics, spot terms, audits, excerpts and a scoring table.

    Contenders with no normalized.json are listed under "Contenders without results".

    Args:
        run_dir (Path): The folder that holds the contender folders.
        spot_terms (list[str]): The held-out terms to count in each transcript.

    Returns:
        str: The Markdown text.
    """
    loaded = {cid: _load(run_dir, cid) for cid in CONTENDERS}
    loaded = {cid: v for cid, v in loaded.items() if v}
    out = [
        "# ASR transcription report",
        "",
        "## Caveat",
        "",
        CAVEAT,
        "",
        "## Run summary",
        "",
        "| Contender | Parts | Mode | Audio min | Wall s | Est. cost USD | Reported cost USD | Fallback |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for cid, (summary, _, _) in loaded.items():

        def field(name: str, summary: JSON = summary) -> object:
            """Look up one value of this contender's run summary.

            Args:
                name (str): The summary key.
                summary (JSON): The summary to read; bound to this contender at definition time.

            Returns:
                object: The value, or "unknown" when the key is missing.
            """
            return summary.get(name, "unknown")

        out.append(
            f"| {CONTENDERS[cid].label} | {field('parts')} | {field('parts_mode')} | "
            f"{field('audio_minutes')} | {field('wall_seconds')} | {field('estimated_cost_usd')} | "
            f"{field('reported_cost_usd')} | {field('fallback')} |"
        )
    missing = [cid for cid in CONTENDERS if cid not in loaded]
    if missing:
        out += ["", "## Contenders without results", ""]
        out += [
            f"- {CONTENDERS[cid].label} ({cid}): {_without_results_note(run_dir, cid)}"
            for cid in missing
        ]
    out += [
        "",
        "## Transcript statistics",
        "",
        "| Contender | Words | Speakers | Cues | Segments | Notes |",
        "|---|---|---|---|---|---|",
    ]
    stats = {cid: transcript_stats(t, spot_terms) for cid, (_, t, _) in loaded.items()}
    for cid, (_, t, _) in loaded.items():
        s = stats[cid]
        out.append(
            f"| {CONTENDERS[cid].label} | {s['words']} | {s['speakers']} | {s['cues']} | "
            f"{s['segments']} | {' '.join(t.notes) or '-'} |"
        )
    out += ["", "## Held-out spot-check terms (occurrences in transcript)", ""]
    if spot_terms:
        out += [
            "| Term | " + " | ".join(CONTENDERS[c].id for c in loaded) + " |",
            "|---|" + "---|" * len(loaded),
        ]
        for term in spot_terms:
            out.append(
                f"| {term} | "
                + " | ".join(str(stats[c]["term_hits"][term]) for c in loaded)
                + " |"
            )
    else:
        out.append("No spot terms were provided (`scoring/spot_terms.txt` is empty).")
    out += [
        "",
        "## Delivery audit (Lighthouse accessibility score, axe violations)",
        "",
        "| Contender | Lighthouse | Failed Lighthouse audits | axe violations | axe rules | axe incomplete |",
        "|---|---|---|---|---|---|",
    ]
    for cid, (_, _, audit) in loaded.items():
        if audit:
            lh, ax = audit["lighthouse"], audit["axe"]
            out.append(
                f"| {CONTENDERS[cid].label} | {lh['score']} | {', '.join(lh['failed']) or '-'} | "
                f"{ax['violations']} | {', '.join(ax['rules']) or '-'} | {ax['incomplete']} |"
            )
        else:
            out.append(f"| {CONTENDERS[cid].label} | not run | | | | |")
    out += ["", "## Side-by-side excerpts", ""]
    for start in EXCERPT_STARTS:
        out += [
            f"### Window starting {fmt_clock(start)} ({int(EXCERPT_SECONDS)} seconds)",
            "",
        ]
        for cid, (_, t, _) in loaded.items():
            out += [
                f"**{CONTENDERS[cid].label}**",
                "",
                "```text",
                excerpt(t, start, EXCERPT_SECONDS),
                "```",
                "",
            ]
    out += [
        "## Reviewer scores (1 to 5, from scoring/rubric.md)",
        "",
        "| Contender | Completeness | Speakers | Names and jargon | Sound cues | Readability | Notes |",
        "|---|---|---|---|---|---|---|",
    ]
    out += [f"| {CONTENDERS[cid].label} | | | | | | |" for cid in loaded]
    out += [
        "",
        "## Recommendation",
        "",
        "Written by the reviewer after reading the transcripts.",
        "",
    ]
    return "\n".join(out)
