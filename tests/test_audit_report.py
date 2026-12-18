import json
import subprocess
from pathlib import Path

import pytest

from asr_pilot import audit, env
from asr_pilot.audit import run_audit, summarize_axe, summarize_lighthouse
from asr_pilot.report import build_report, excerpt, transcript_stats
from asr_pilot.schema import Segment, Transcript


def test_summarize_lighthouse_reports_score_and_failed_audits():
    lh = {"categories": {"accessibility": {"score": 0.97}},
          "audits": {"color-contrast": {"score": 0}, "html-has-lang": {"score": 1},
                     "label": {"score": None}}}
    assert summarize_lighthouse(lh) == {"score": 97, "failed": ["color-contrast"]}


def test_summarize_axe_counts_violations_and_lists_rules():
    axe = {"violations": [{"id": "region", "nodes": [1, 2]}, {"id": "heading-order", "nodes": [1]}],
           "incomplete": [{"id": "x"}]}
    assert summarize_axe(axe) == {"violations": 2, "rules": ["heading-order", "region"], "incomplete": 1}


def sample():
    return Transcript("x", [
        Segment(0.0, 5.0, "Speaker 1", "Welcome to the Oregon Investment Council."),
        Segment(5.0, 6.0, None, "applause", "cue"),
        Segment(130.0, 135.0, "Speaker 2", "Private equity pacing is on plan."),
    ])


def test_transcript_stats_counts_and_term_hits():
    s = transcript_stats(sample(), ["private equity", "OPERF"])
    assert s["words"] == 12
    assert s["speakers"] == 2 and s["cues"] == 1 and s["segments"] == 3
    assert s["term_hits"] == {"private equity": 1, "OPERF": 0}


def test_excerpt_selects_window_with_clock_and_speaker():
    text = excerpt(sample(), 120.0, 60.0)
    assert text == "[00:02:10] Speaker 2: Private equity pacing is on plan."


def test_excerpt_reports_empty_window():
    assert excerpt(sample(), 3600.0, 120.0) == "(no text in this window)"


def _fake_audit_tools(monkeypatch, calls):
    """Stub Chrome lookup and subprocess.run so no browser, Lighthouse or node ever starts."""
    monkeypatch.setattr(audit.shutil, "which", lambda name: "/fake/chrome" if name == "google-chrome" else None)

    def fake_run(cmd, **kwargs):
        calls.append((cmd, kwargs))
        if cmd[0] == "node":
            payload = {"violations": [{"id": "region"}], "incomplete": []}
            out = cmd[-1]
        else:
            payload = {"categories": {"accessibility": {"score": 1.0}}, "audits": {}}
            out = next(a.split("=", 1)[1] for a in cmd if a.startswith("--output-path="))
        Path(out).write_text(json.dumps(payload))
        return subprocess.CompletedProcess(cmd, 0, "", "")

    monkeypatch.setattr(audit.subprocess, "run", fake_run)


def test_run_audit_invokes_lighthouse_and_axe_and_writes_summary(tmp_path, monkeypatch):
    calls = []
    _fake_audit_tools(monkeypatch, calls)
    html = tmp_path / "transcript.html"
    html.write_text("<html></html>")
    out_dir = tmp_path / "audit"

    run_audit(html, out_dir, tmp_path)

    assert [c[0][0] for c in calls] == [str(tmp_path / "node_modules" / ".bin" / "lighthouse"), "node"]
    assert all(c[1]["env"]["CHROME_PATH"] == "/fake/chrome" for c in calls)
    summary = json.loads((out_dir / "audit_summary.json").read_text())
    assert summary == {"lighthouse": {"score": 100, "failed": []},
                       "axe": {"violations": 1, "rules": ["region"], "incomplete": 0}}


def test_run_audit_gives_lighthouse_a_served_http_url_not_a_file_url(tmp_path, monkeypatch):
    """Lighthouse rejects file:// URLs (INVALID_URL), so the page must be served on loopback."""
    import urllib.request

    monkeypatch.setattr(audit.shutil, "which", lambda name: "/fake/chrome" if name == "google-chrome" else None)
    html = tmp_path / "transcript.html"
    html.write_text("<html>served marker</html>")
    seen = {}

    def fake_run(cmd, **kwargs):
        if cmd[0] == "node":
            payload, out = {"violations": [], "incomplete": []}, cmd[-1]
        else:
            seen["url"] = cmd[1]
            seen["body"] = urllib.request.urlopen(cmd[1], timeout=5).read().decode()  # server is up during the call
            payload = {"categories": {"accessibility": {"score": 1.0}}, "audits": {}}
            out = next(a.split("=", 1)[1] for a in cmd if a.startswith("--output-path="))
        Path(out).write_text(json.dumps(payload))
        return subprocess.CompletedProcess(cmd, 0, "", "")

    monkeypatch.setattr(audit.subprocess, "run", fake_run)
    run_audit(html, tmp_path / "audit", tmp_path)
    assert seen["url"].startswith("http://127.0.0.1:") and seen["url"].endswith("/transcript.html")
    assert "served marker" in seen["body"]


def test_run_audit_without_chrome_raises_before_running_anything(tmp_path, monkeypatch):
    monkeypatch.setattr(audit.shutil, "which", lambda name: None)
    monkeypatch.setattr(audit.subprocess, "run", lambda *a, **k: pytest.fail("subprocess must not run"))
    with pytest.raises(RuntimeError, match="Chrome"):
        run_audit(tmp_path / "t.html", tmp_path / "audit", tmp_path)


def test_build_report_has_caveat_tables_and_excerpts(tmp_path):
    base = tmp_path / "whisper-1"
    (base / "audit").mkdir(parents=True)
    (base / "summary.json").write_text(json.dumps({
        "parts": 2, "parts_mode": "chunks", "audio_minutes": 10.0, "wall_seconds": 5.0,
        "estimated_cost_usd": 0.06, "reported_cost_usd": None, "fallback": False}))
    (base / "normalized.json").write_text(json.dumps(sample().to_dict()))
    (base / "audit" / "audit_summary.json").write_text(json.dumps({
        "lighthouse": {"score": 97, "failed": ["color-contrast"]},
        "axe": {"violations": 0, "rules": [], "incomplete": 1}}))

    text = build_report(tmp_path, ["private equity"])

    assert "No output here can be certified as WCAG 2.1 AA compliant" in text
    assert "| OpenAI whisper-1 | 2 | chunks | 10.0 | 5.0 | 0.06 | None | False |" in text
    assert "| private equity | 1 |" in text
    assert "| OpenAI whisper-1 | 97 | color-contrast | 0 | - | 1 |" in text
    assert "[00:00:00] Speaker 1: Welcome to the Oregon Investment Council." in text
    assert "[00:00:05] [applause]" in text
    assert text.count("(no text in this window)") == 2  # the 1 h and 1 h 50 min windows
    assert "deepgram" not in text.lower()
    assert "\u2014" not in text


def _write_stale_audit(out_dir):
    out_dir.mkdir(parents=True, exist_ok=True)
    for name in ("audit_summary.json", "lighthouse.json", "axe.json"):
        (out_dir / name).write_text('{"stale": true}')


def test_run_audit_deletes_stale_results_before_running(tmp_path, monkeypatch):
    monkeypatch.setattr(audit.shutil, "which", lambda name: "/fake/chrome")

    def failing(cmd, **kwargs):
        raise subprocess.CalledProcessError(1, cmd, "", "lighthouse crashed")

    monkeypatch.setattr(audit.subprocess, "run", failing)
    out_dir = tmp_path / "audit"
    _write_stale_audit(out_dir)
    (tmp_path / "t.html").write_text("<html></html>")

    with pytest.raises(subprocess.CalledProcessError):
        run_audit(tmp_path / "t.html", out_dir, tmp_path)

    assert not [p.name for p in out_dir.iterdir()]


def test_run_audit_deletes_stale_results_even_without_chrome(tmp_path, monkeypatch):
    monkeypatch.setattr(audit.shutil, "which", lambda name: None)
    out_dir = tmp_path / "audit"
    _write_stale_audit(out_dir)

    with pytest.raises(RuntimeError, match="Chrome"):
        run_audit(tmp_path / "t.html", out_dir, tmp_path)

    assert not [p.name for p in out_dir.iterdir()]


def test_run_audit_passes_timeout_and_no_vendor_keys_to_subprocesses(tmp_path, monkeypatch):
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


def test_build_report_tolerates_missing_summary_json(tmp_path):
    base = tmp_path / "whisper-1"
    base.mkdir()
    (base / "normalized.json").write_text(json.dumps(sample().to_dict()))

    text = build_report(tmp_path, [])

    assert "| OpenAI whisper-1 | unknown | unknown | unknown | unknown | unknown | unknown | unknown |" in text
    assert "[00:00:00] Speaker 1: Welcome to the Oregon Investment Council." in text
