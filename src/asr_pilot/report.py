"""Per-transcript stats, fixed-window excerpts, and the REPORT.md builder."""

from __future__ import annotations

import json
from pathlib import Path

from .contenders import CONTENDERS
from .render import fmt_clock
from .schema import Transcript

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


def transcript_stats(t: Transcript, spot_terms: list[str]) -> dict:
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
    lines = []
    for s in sorted(t.segments, key=lambda s: s.start):
        if start <= s.start < start + seconds:
            body = f"[{s.text}]" if s.kind == "cue" else s.text
            who = f" {s.speaker}:" if s.speaker and s.kind == "speech" else ""
            lines.append(f"[{fmt_clock(s.start)}]{who} {body}")
    return "\n".join(lines) if lines else "(no text in this window)"


def _load(run_dir: Path, cid: str):
    base = run_dir / cid
    if not (base / "normalized.json").exists():
        return None
    summary_path = base / "summary.json"
    return (
        # A missing summary.json is treated as unknown values rather than a crash.
        json.loads(summary_path.read_text()) if summary_path.exists() else {},
        Transcript.from_dict(json.loads((base / "normalized.json").read_text())),
        json.loads((base / "audit" / "audit_summary.json").read_text())
        if (base / "audit" / "audit_summary.json").exists() else None,
    )


def _attempt_state(run_dir: Path, cid: str) -> str:
    # The runner creates <contender>/raw before its first API call, so that directory means a run was
    # started and produced nothing usable (for example the vendor refused it). No directory: never started.
    return "attempted" if (run_dir / cid / "raw").is_dir() else "not attempted"


def build_report(run_dir: Path, spot_terms: list[str]) -> str:
    loaded = {cid: _load(run_dir, cid) for cid in CONTENDERS}
    loaded = {cid: v for cid, v in loaded.items() if v}
    out = ["# ASR pilot report", "", "## Caveat", "", CAVEAT, "", "## Run summary", "",
           "| Contender | Parts | Mode | Audio min | Wall s | Est. cost USD | Reported cost USD | Fallback |",
           "|---|---|---|---|---|---|---|---|"]
    for cid, (summary, _, _) in loaded.items():
        def field(name: str, summary=summary):
            return summary.get(name, "unknown")

        out.append(f"| {CONTENDERS[cid].label} | {field('parts')} | {field('parts_mode')} | "
                   f"{field('audio_minutes')} | {field('wall_seconds')} | {field('estimated_cost_usd')} | "
                   f"{field('reported_cost_usd')} | {field('fallback')} |")
    missing = [cid for cid in CONTENDERS if cid not in loaded]
    if missing:
        out += ["", "## Contenders without results", ""]
        out += [f"- {CONTENDERS[cid].label} ({cid}): {_attempt_state(run_dir, cid)}, no results in this run; "
                "the reason, if known, is in the Recommendation" for cid in missing]
    out += ["", "## Transcript statistics", "",
            "| Contender | Words | Speakers | Cues | Segments | Notes |", "|---|---|---|---|---|---|"]
    stats = {cid: transcript_stats(t, spot_terms) for cid, (_, t, _) in loaded.items()}
    for cid, (_, t, _) in loaded.items():
        s = stats[cid]
        out.append(f"| {CONTENDERS[cid].label} | {s['words']} | {s['speakers']} | {s['cues']} | "
                   f"{s['segments']} | {' '.join(t.notes) or '-'} |")
    out += ["", "## Held-out spot-check terms (occurrences in transcript)", ""]
    if spot_terms:
        out += ["| Term | " + " | ".join(CONTENDERS[c].id for c in loaded) + " |",
                "|---|" + "---|" * len(loaded)]
        for term in spot_terms:
            out.append(f"| {term} | " + " | ".join(str(stats[c]["term_hits"][term]) for c in loaded) + " |")
    else:
        out.append("No spot terms were provided (`scoring/spot_terms.txt` is empty).")
    out += ["", "## Delivery audit (Lighthouse accessibility score, axe violations)", "",
            "| Contender | Lighthouse | Failed Lighthouse audits | axe violations | axe rules | axe incomplete |",
            "|---|---|---|---|---|---|"]
    for cid, (_, _, audit) in loaded.items():
        if audit:
            lh, ax = audit["lighthouse"], audit["axe"]
            out.append(f"| {CONTENDERS[cid].label} | {lh['score']} | {', '.join(lh['failed']) or '-'} | "
                       f"{ax['violations']} | {', '.join(ax['rules']) or '-'} | {ax['incomplete']} |")
        else:
            out.append(f"| {CONTENDERS[cid].label} | not run | | | | |")
    out += ["", "## Side-by-side excerpts", ""]
    for start in EXCERPT_STARTS:
        out += [f"### Window starting {fmt_clock(start)} ({int(EXCERPT_SECONDS)} seconds)", ""]
        for cid, (_, t, _) in loaded.items():
            out += [f"**{CONTENDERS[cid].label}**", "", "```text", excerpt(t, start, EXCERPT_SECONDS), "```", ""]
    out += ["## Reviewer scores (1 to 5, from scoring/rubric.md)", "",
            "| Contender | Completeness | Speakers | Names and jargon | Sound cues | Readability | Notes |",
            "|---|---|---|---|---|---|---|"]
    out += [f"| {CONTENDERS[cid].label} | | | | | | |" for cid in loaded]
    out += ["", "## Recommendation", "", "Written by the reviewer after reading the transcripts.", ""]
    return "\n".join(out)
