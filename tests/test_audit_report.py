from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import TYPE_CHECKING, Never

import pytest

from asr_transcription import audit, env
from asr_transcription.audit import run_audit, summarize_axe, summarize_lighthouse
from asr_transcription.report import build_report, excerpt, transcript_stats
from asr_transcription.schema import Segment, Transcript

if TYPE_CHECKING:
    from collections.abc import Iterable


def test_summarize_lighthouse_reports_score_and_failed_audits() -> None:
    lh = {
        "categories": {"accessibility": {"score": 0.97}},
        "audits": {
            "color-contrast": {"score": 0},
            "html-has-lang": {"score": 1},
            "label": {"score": None},
        },
    }
    assert summarize_lighthouse(lh) == {"score": 97, "failed": ["color-contrast"]}


def test_summarize_axe_counts_violations_and_lists_rules() -> None:
    axe = {
        "violations": [
            {"id": "region", "nodes": [1, 2]},
            {"id": "heading-order", "nodes": [1]},
        ],
        "incomplete": [{"id": "x"}],
    }
    assert summarize_axe(axe) == {
        "violations": 2,
        "rules": ["heading-order", "region"],
        "incomplete": 1,
    }


def sample() -> Transcript:
    return Transcript(
        "x",
        [
            Segment(0.0, 5.0, "Speaker 1", "Welcome to the Oregon Investment Council."),
            Segment(5.0, 6.0, None, "applause", "cue"),
            Segment(130.0, 135.0, "Speaker 2", "Private equity pacing is on plan."),
        ],
    )


def test_transcript_stats_counts_and_term_hits() -> None:
    s = transcript_stats(sample(), ["private equity", "OPERF"])
    assert s["words"] == 12
    assert s["speakers"] == 2 and s["cues"] == 1 and s["segments"] == 3
    assert s["term_hits"] == {"private equity": 1, "OPERF": 0}


def test_excerpt_selects_window_with_clock_and_speaker() -> None:
    text = excerpt(sample(), 120.0, 60.0)
    assert text == "[00:02:10] Speaker 2: Private equity pacing is on plan."


def test_excerpt_reports_empty_window() -> None:
    assert excerpt(sample(), 3600.0, 120.0) == "(no text in this window)"


def _fake_audit_tools(
    monkeypatch: pytest.MonkeyPatch,
    calls: list[tuple[list[str], dict[str, object]]],
) -> None:
    """Stub Chrome lookup and subprocess.run so no browser, Lighthouse or node ever starts."""
    monkeypatch.setattr(
        audit.shutil,
        "which",
        {"google-chrome": "/fake/chrome", "node": "/fake/node"}.get,
    )

    def fake_run(cmd: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        calls.append((cmd, kwargs))
        if cmd[0] == "/fake/node":
            payload = {"violations": [{"id": "region"}], "incomplete": []}
            out = cmd[-1]
        else:
            payload = {"categories": {"accessibility": {"score": 1.0}}, "audits": {}}
            out = next(
                a.split("=", 1)[1] for a in cmd if a.startswith("--output-path=")
            )
        Path(out).write_text(json.dumps(payload), encoding="utf-8")
        return subprocess.CompletedProcess(cmd, 0, "", "")

    monkeypatch.setattr(audit.subprocess, "run", fake_run)


def test_run_audit_invokes_lighthouse_and_axe_and_writes_summary(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = []
    _fake_audit_tools(monkeypatch, calls)
    html = tmp_path / "transcript.html"
    html.write_text("<html></html>")
    out_dir = tmp_path / "audit"

    run_audit(html, out_dir, tmp_path)

    assert [c[0][0] for c in calls] == [
        str(tmp_path / "node_modules" / ".bin" / "lighthouse"),
        "/fake/node",
    ]
    assert all(c[1]["env"]["CHROME_PATH"] == "/fake/chrome" for c in calls)
    summary = json.loads((out_dir / "audit_summary.json").read_text())
    assert summary == {
        "lighthouse": {"score": 100, "failed": []},
        "axe": {"violations": 1, "rules": ["region"], "incomplete": 0},
    }


def test_run_audit_gives_lighthouse_a_served_http_url_not_a_file_url(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Lighthouse rejects file:// URLs (INVALID_URL), so the page must be served on loopback."""
    import urllib.request

    monkeypatch.setattr(
        audit.shutil,
        "which",
        {"google-chrome": "/fake/chrome", "node": "/fake/node"}.get,
    )
    html = tmp_path / "transcript.html"
    html.write_text("<html>served marker</html>")
    seen = {}

    def fake_run(cmd: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        if cmd[0] == "/fake/node":
            payload, out = {"violations": [], "incomplete": []}, cmd[-1]
        else:
            seen["url"] = cmd[1]
            seen["body"] = (
                urllib.request.urlopen(cmd[1], timeout=5).read().decode()
            )  # server is up during the call
            payload = {"categories": {"accessibility": {"score": 1.0}}, "audits": {}}
            out = next(
                a.split("=", 1)[1] for a in cmd if a.startswith("--output-path=")
            )
        Path(out).write_text(json.dumps(payload), encoding="utf-8")
        return subprocess.CompletedProcess(cmd, 0, "", "")

    monkeypatch.setattr(audit.subprocess, "run", fake_run)
    run_audit(html, tmp_path / "audit", tmp_path)
    assert seen["url"].startswith("http://127.0.0.1:") and seen["url"].endswith(
        "/transcript.html"
    )
    assert "served marker" in seen["body"]


def test_run_audit_runs_lighthouse_outside_the_project_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Under WSL, Chrome writes C:\\Users\\...\\lighthouse.* temp dirs into the cwd; keep that off the repo."""
    calls = []
    _fake_audit_tools(monkeypatch, calls)
    html = tmp_path / "transcript.html"
    html.write_text("<html></html>")
    root = tmp_path / "root"
    root.mkdir()

    run_audit(html, tmp_path / "audit", root)

    lighthouse_kwargs = calls[0][1]
    cwd = Path(lighthouse_kwargs["cwd"]).resolve()
    assert cwd != root.resolve() and root.resolve() not in cwd.parents
    assert Path.cwd().resolve() != cwd


def test_run_audit_passes_lighthouse_an_absolute_output_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The cwd changes for Lighthouse, so a relative out_dir must not be resolved against it."""
    calls = []
    _fake_audit_tools(monkeypatch, calls)
    html = tmp_path / "transcript.html"
    html.write_text("<html></html>")
    monkeypatch.chdir(tmp_path)

    run_audit(html, Path("audit"), tmp_path)

    output_arg = next(a for a in calls[0][0] if a.startswith("--output-path="))
    assert Path(output_arg.split("=", 1)[1]).is_absolute()


def test_gitignore_ignores_lighthouse_temp_dirs_but_not_lighthouse_files() -> None:
    repo = Path(__file__).resolve().parent.parent

    def ignored(rel: str) -> bool:
        return (
            subprocess.run(
                ["git", "check-ignore", "-q", "--no-index", rel], cwd=repo, check=False
            ).returncode
            == 0
        )

    assert ignored("lighthouse.abc123/x")
    assert ignored("scoring/lighthouse.abc123/x")
    assert not ignored("scoring/lighthouse.config.js")
    assert not ignored("lighthouse.config.js")


def test_run_audit_with_relative_paths_hands_subprocesses_only_absolute_paths(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The default `--root` is "."; Lighthouse runs from a temp cwd, so a relative executable would not resolve."""
    calls = []
    _fake_audit_tools(monkeypatch, calls)
    project = tmp_path / "project"
    (project / "out").mkdir(parents=True)
    (project / "out" / "transcript.html").write_text("<html></html>")
    monkeypatch.chdir(project)

    run_audit(Path("out/transcript.html"), Path("out/audit"), Path("."))

    (lh_cmd, lh_kwargs), (axe_cmd, axe_kwargs) = calls
    assert (
        Path(lh_cmd[0]).is_absolute()
        and Path(lh_cmd[0]) == project / "node_modules" / ".bin" / "lighthouse"
    )
    output_arg = next(a for a in lh_cmd if a.startswith("--output-path="))
    assert Path(output_arg.split("=", 1)[1]).is_absolute()
    assert all(
        Path(a).is_absolute() for a in axe_cmd[1:]
    )  # script, input html, output json
    assert Path(axe_cmd[1]) == project / "scoring" / "axe_audit.mjs"
    assert (
        Path(lh_kwargs["cwd"]).is_absolute()
        and Path(lh_kwargs["cwd"]).resolve() != project.resolve()
    )
    assert Path(axe_kwargs["cwd"]).is_absolute()


def test_run_audit_without_chrome_raises_before_running_anything(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(audit.shutil, "which", lambda name: None)
    monkeypatch.setattr(
        audit.subprocess, "run", lambda *a, **k: pytest.fail("subprocess must not run")
    )
    with pytest.raises(RuntimeError, match="Chrome"):
        run_audit(tmp_path / "t.html", tmp_path / "audit", tmp_path)


def test_build_report_has_caveat_tables_and_excerpts(tmp_path: Path) -> None:
    base = tmp_path / "whisper-1"
    (base / "audit").mkdir(parents=True)
    (base / "summary.json").write_text(
        json.dumps(
            {
                "parts": 2,
                "parts_mode": "chunks",
                "audio_minutes": 10.0,
                "wall_seconds": 5.0,
                "estimated_cost_usd": 0.06,
                "reported_cost_usd": None,
                "fallback": False,
            }
        )
    )
    (base / "normalized.json").write_text(json.dumps(sample().to_dict()))
    (base / "audit" / "audit_summary.json").write_text(
        json.dumps(
            {
                "lighthouse": {"score": 97, "failed": ["color-contrast"]},
                "axe": {"violations": 0, "rules": [], "incomplete": 1},
            }
        )
    )

    text = build_report(tmp_path, ["private equity"])

    assert "No output here can be certified as WCAG 2.1 AA compliant" in text
    assert (
        "| OpenAI whisper-1 | 2 | chunks | 10.0 | 5.0 | 0.06 | None | False |" in text
    )
    assert "| private equity | 1 |" in text
    assert "| OpenAI whisper-1 | 97 | color-contrast | 0 | - | 1 |" in text
    assert "[00:00:00] Speaker 1: Welcome to the Oregon Investment Council." in text
    assert "[00:00:05] [applause]" in text
    assert text.count("(no text in this window)") == 2  # the 1 h and 1 h 50 min windows
    # Deepgram has no results here, so its name may appear only in the "no results" section: no table
    # column or row, no excerpt heading, no spot-term column. Removing that section must leave no trace.
    head, section = text.split("## Contenders without results", 1)
    section, rest = section.split("\n## ", 1)
    assert "- Deepgram Nova-3 (deepgram-nova-3): not attempted" in section
    assert "deepgram" not in (head + rest).lower()
    # the label and the id on the one line per Deepgram contender in that section
    assert (
        "- Deepgram Nova-3 (board-book key terms) (deepgram-nova-3-book): not attempted"
        in section
    )
    assert text.lower().count("deepgram") == 4
    assert "\u2014" not in text


def _write_stale_audit(out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    for name in ("audit_summary.json", "lighthouse.json", "axe.json"):
        (out_dir / name).write_text('{"stale": true}')


def test_run_audit_deletes_stale_results_before_running(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(audit.shutil, "which", lambda name: "/fake/chrome")

    def failing(cmd: list[str], **kwargs: object) -> Never:
        raise subprocess.CalledProcessError(1, cmd, "", "lighthouse crashed")

    monkeypatch.setattr(audit.subprocess, "run", failing)
    out_dir = tmp_path / "audit"
    _write_stale_audit(out_dir)
    (tmp_path / "t.html").write_text("<html></html>")

    with pytest.raises(subprocess.CalledProcessError):
        run_audit(tmp_path / "t.html", out_dir, tmp_path)

    assert not [p.name for p in out_dir.iterdir()]


def test_run_audit_deletes_stale_results_even_without_chrome(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(audit.shutil, "which", lambda name: None)
    out_dir = tmp_path / "audit"
    _write_stale_audit(out_dir)

    with pytest.raises(RuntimeError, match="Chrome"):
        run_audit(tmp_path / "t.html", out_dir, tmp_path)

    assert not [p.name for p in out_dir.iterdir()]


def test_run_audit_passes_timeout_and_no_vendor_keys_to_subprocesses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name in env.KEY_NAMES:
        monkeypatch.setenv(name, "fake-key-for-" + name)
    monkeypatch.setenv("UNRELATED_VAR", "kept")
    calls = []
    _fake_audit_tools(monkeypatch, calls)
    html = tmp_path / "transcript.html"
    html.write_text("<html></html>")

    run_audit(html, tmp_path / "audit", tmp_path)

    assert len(calls) == 2
    for _, kwargs in calls:
        assert kwargs["timeout"] == audit.AUDIT_TIMEOUT_SECONDS == 300
        assert not set(env.KEY_NAMES) & set(kwargs["env"])
        assert "fake-key-for-" not in " ".join(kwargs["env"].values())
        assert kwargs["env"]["UNRELATED_VAR"] == "kept"


def test_build_report_tolerates_missing_summary_json(tmp_path: Path) -> None:
    base = tmp_path / "whisper-1"
    base.mkdir()
    (base / "normalized.json").write_text(json.dumps(sample().to_dict()))

    text = build_report(tmp_path, [])

    assert (
        "| OpenAI whisper-1 | unknown | unknown | unknown | unknown | unknown | unknown | unknown |"
        in text
    )
    assert "[00:00:00] Speaker 1: Welcome to the Oregon Investment Council." in text


def test_report_notes_cell_shows_the_no_timestamps_note(tmp_path: Path) -> None:
    from asr_transcription.normalize import NO_TIMESTAMPS_NOTE

    base = tmp_path / "gpt-transcribe"
    base.mkdir()
    t = Transcript(
        "gpt-transcribe",
        [Segment(0.0, 600.0, None, "Whole chunk.")],
        notes=[NO_TIMESTAMPS_NOTE],
    )
    (base / "normalized.json").write_text(json.dumps(t.to_dict()))
    report = build_report(tmp_path, [])
    row = next(
        line
        for line in report.splitlines()
        if line.startswith("| ")
        and "Whole chunk" not in line
        and NO_TIMESTAMPS_NOTE in line
    )
    assert row.endswith(f"| {NO_TIMESTAMPS_NOTE} |")


def test_report_distinguishes_attempted_from_never_attempted_contenders(
    tmp_path: Path,
) -> None:
    from asr_transcription.contenders import CONTENDERS

    base = tmp_path / "whisper-1"
    base.mkdir()
    (base / "normalized.json").write_text(json.dumps(sample().to_dict()))
    (tmp_path / "gemini-3-5-flash" / "raw").mkdir(
        parents=True
    )  # a run started, produced nothing

    text = build_report(tmp_path, [])

    section = text.split("## Contenders without results", 1)[1].split("\n## ", 1)[0]
    for cid, contender in CONTENDERS.items():
        if cid == "whisper-1":
            assert f"({cid})" not in section
            continue
        if cid == "gemini-3-5-flash":
            line = f"- {contender.label} ({cid}): attempted, no results (see the Recommendation section)"
        else:
            line = (
                f"- {contender.label} ({cid}): not attempted, no results in this run; "
                "the reason, if known, is in the Recommendation"
            )
        assert line in section
    assert "not run, no results" not in text


def test_report_has_no_without_results_section_when_every_contender_ran(
    tmp_path: Path,
) -> None:
    from asr_transcription.contenders import CONTENDERS

    for cid in CONTENDERS:
        base = tmp_path / cid
        base.mkdir()
        (base / "normalized.json").write_text(json.dumps(sample().to_dict()))

    assert "Contenders without results" not in build_report(tmp_path, [])


def _raw_parts(base: Path, indices: Iterable[int]) -> None:
    raw = base / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    for i in indices:
        (raw / f"part-{i:03d}.json").write_text("{}")
        (raw / f"part-{i:03d}.meta.json").write_text("{}")


def _without_results_line(tmp_path: Path, cid: str) -> tuple[str, str]:
    from asr_transcription.contenders import CONTENDERS

    section = (
        build_report(tmp_path, [])
        .split("## Contenders without results", 1)[1]
        .split("\n## ", 1)[0]
    )
    return next(
        line for line in section.splitlines() if f"({cid})" in line
    ), CONTENDERS[cid].label


def test_run_finished_but_not_built_is_not_described_as_a_failure(
    tmp_path: Path,
) -> None:
    base = tmp_path / "gemini-3-5-flash"
    _raw_parts(base, range(3))
    (base / "summary.json").write_text(
        json.dumps({"parts": 3})
    )  # written only after the last part
    (tmp_path / "whisper-1").mkdir()
    (tmp_path / "whisper-1" / "normalized.json").write_text(
        json.dumps(sample().to_dict())
    )

    line, label = _without_results_line(tmp_path, "gemini-3-5-flash")

    assert (
        line
        == f"- {label} (gemini-3-5-flash): run finished, 3 raw parts on disk, transcript not built"
    )
    assert "attempted" not in line and "no results" not in line


def test_part_files_without_a_matching_summary_are_reported_as_an_unfinished_run(
    tmp_path: Path,
) -> None:
    base = tmp_path / "gemini-3-5-flash"
    _raw_parts(base, range(2))
    (base / "summary.json").write_text(json.dumps({"parts": 3}))  # 2 of 3 parts saved
    (base / "raw" / "part-002.json").write_text(
        "{}"
    )  # raw without its sidecar: not a completed part
    (tmp_path / "whisper-1").mkdir()
    (tmp_path / "whisper-1" / "normalized.json").write_text(
        json.dumps(sample().to_dict())
    )
    line, label = _without_results_line(tmp_path, "gemini-3-5-flash")
    assert line == (
        f"- {label} (gemini-3-5-flash): run started, 2 of 3 expected parts complete on disk; "
        "run not confirmed finished, transcript not built"
    )

    (base / "summary.json").unlink()  # no summary: the expected number is unknown
    line, _ = _without_results_line(tmp_path, "gemini-3-5-flash")
    assert line == (
        f"- {label} (gemini-3-5-flash): run started, 2 raw parts on disk, no run summary; "
        "run not confirmed finished, transcript not built"
    )


def test_empty_raw_directory_is_attempted_with_no_results(tmp_path: Path) -> None:
    (tmp_path / "gemini-3-5-flash" / "raw").mkdir(parents=True)
    (tmp_path / "whisper-1").mkdir()
    (tmp_path / "whisper-1" / "normalized.json").write_text(
        json.dumps(sample().to_dict())
    )
    line, label = _without_results_line(tmp_path, "gemini-3-5-flash")
    assert (
        line
        == f"- {label} (gemini-3-5-flash): attempted, no results (see the Recommendation section)"
    )


def test_more_raw_parts_on_disk_than_the_summary_expects_is_stated_as_a_mismatch(
    tmp_path: Path,
) -> None:
    base = tmp_path / "gemini-3-5-flash"
    _raw_parts(base, range(4))
    (base / "summary.json").write_text(json.dumps({"parts": 3}))
    (tmp_path / "whisper-1").mkdir()
    (tmp_path / "whisper-1" / "normalized.json").write_text(
        json.dumps(sample().to_dict())
    )
    line, label = _without_results_line(tmp_path, "gemini-3-5-flash")
    assert line == (
        f"- {label} (gemini-3-5-flash): 4 raw parts on disk but the run summary says 3; "
        "the counts differ, transcript not built"
    )
    assert "of 3 expected" not in line
