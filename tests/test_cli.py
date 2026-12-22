from __future__ import annotations

import json
import subprocess
from typing import TYPE_CHECKING, Never

import httpx
import pytest

from asr_transcription import cli
from asr_transcription.audio import Part, load_parts
from asr_transcription.cli import describe_shape, main
from asr_transcription.contenders import CONTENDERS, Contender
from asr_transcription.runner import _meta_for
from asr_transcription.vendors import TIMEOUT

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from asr_transcription.schema import JSON, Transcript

FAKE_KEY = "sk-test-FAKEKEY-0123456789"
SECRET_BODY = "vendor says your key sk-test-FAKEKEY-0123456789 is bad, account acct_42"


def test_describe_shape_lists_keys_and_types_not_values() -> None:
    shape = describe_shape(
        {"text": "secret words", "segments": [{"start": 1.0, "speaker": 0}], "n": 3}
    )
    assert shape == {
        "text": "str",
        "segments": [{"start": "float", "speaker": "int"}],
        "n": "int",
    }


def _make_audio(root: Path, n_chunks: int = 2) -> Path:
    audio = root / "audio"
    (audio / "chunks").mkdir(parents=True)
    chunks = []
    for i in range(n_chunks):
        path = audio / "chunks" / f"chunk-{i:03d}.mp3"
        path.write_bytes(b"fake-mp3")
        chunks.append(
            {"index": i, "start": i * 60.0, "end": (i + 1) * 60.0, "path": str(path)}
        )
    smoke = audio / "smoke.mp3"
    smoke.write_bytes(b"fake-mp3")
    (audio / "prep.json").write_text(
        json.dumps(
            {
                "duration": 60.0 * n_chunks,
                "work": str(audio / "work.mp3"),
                "smoke": str(smoke),
                "smoke_seconds": 30.0,
                "silences_found": 0,
                "chunks": chunks,
            }
        )
    )
    return audio


def _write_raws(
    tmp_path: Path,
    out: Path,
    cid: str,
    mode: str,
    raws: list[JSON],
    *,
    smoke: bool = False,
) -> None:
    """Write raw files with the sidecars the runner would write for the prepped audio."""
    parts = load_parts(tmp_path / "audio", mode, smoke=smoke)
    (out / "raw").mkdir(parents=True, exist_ok=True)
    for part, raw in zip(parts, raws, strict=True):
        (out / "raw" / f"part-{part.index:03d}.json").write_text(json.dumps(raw))
        meta = _meta_for(CONTENDERS[cid], part, mode)
        (out / "raw" / f"part-{part.index:03d}.meta.json").write_text(json.dumps(meta))


def _mock_client(
    monkeypatch: pytest.MonkeyPatch, handler: Callable[[httpx.Request], httpx.Response]
) -> dict[str, object]:
    """Route the CLI's httpx.Client to a MockTransport and record the kwargs it was built with."""
    built: dict[str, object] = {}
    real = httpx.Client

    def factory(**kwargs: object) -> httpx.Client:
        built.update(kwargs)
        return real(transport=httpx.MockTransport(handler), **kwargs)

    monkeypatch.setattr(cli.httpx, "Client", factory)
    return built


def test_run_builds_client_with_vendor_timeout_and_writes_per_contender_dir(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _make_audio(tmp_path)
    monkeypatch.setenv("OPENAI_API_KEY", FAKE_KEY)
    body = {"text": "hello", "segments": [{"start": 0.0, "end": 1.0, "text": "hello"}]}
    built = _mock_client(monkeypatch, lambda request: httpx.Response(200, json=body))

    assert main(["--root", str(tmp_path), "run", "whisper-1", "--smoke"]) == 0

    assert built["timeout"] is TIMEOUT
    out = tmp_path / "results" / "smoke" / "whisper-1"
    assert (out / "raw" / "part-000.json").exists()
    assert json.loads((out / "summary.json").read_text())["parts"] == 1


def test_run_failure_prints_status_only_never_body_or_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _make_audio(tmp_path)
    monkeypatch.setenv("OPENAI_API_KEY", FAKE_KEY)
    _mock_client(monkeypatch, lambda request: httpx.Response(401, text=SECRET_BODY))

    assert main(["--root", str(tmp_path), "run", "whisper-1", "--smoke"]) == 1

    captured = capsys.readouterr()
    shown = captured.out + captured.err
    assert "whisper-1: FAILED" in shown and "401" in shown
    assert (
        FAKE_KEY not in shown and "acct_42" not in shown and "vendor says" not in shown
    )
    for path in tmp_path.rglob("*"):
        if path.is_file() and path.suffix in {".log", ".json"}:
            assert (
                FAKE_KEY not in path.read_text() and "acct_42" not in path.read_text()
            )


def test_run_transport_error_redacts_key_from_message(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _make_audio(tmp_path)
    monkeypatch.setenv("OPENAI_API_KEY", FAKE_KEY)

    def boom(request: httpx.Request) -> Never:
        # ReadTimeout is not retried, so the test never sleeps through the backoff delays.
        msg = f"timed out, auth was Bearer {FAKE_KEY}"
        raise httpx.ReadTimeout(msg)

    _mock_client(monkeypatch, boom)

    assert main(["--root", str(tmp_path), "run", "whisper-1", "--smoke"]) == 1
    captured = capsys.readouterr()
    assert FAKE_KEY not in captured.out + captured.err
    assert "ReadTimeout" in captured.err and "[redacted]" in captured.err


def test_run_without_key_reports_the_key_name_and_fails(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _make_audio(tmp_path)
    assert main(["--root", str(tmp_path), "run", "whisper-1", "--smoke"]) == 1
    assert "OPENAI_API_KEY" in capsys.readouterr().err


def test_build_reads_raws_by_part_list_ignores_orphans_and_keeps_notes(
    tmp_path: Path,
) -> None:
    _make_audio(tmp_path)
    out = tmp_path / "results" / "full" / "gemini-3-5-flash"
    raw = out / "raw"
    out.mkdir(parents=True)
    (out / "summary.json").write_text(json.dumps({"parts_mode": "chunks"}))
    _write_raws(
        tmp_path,
        out,
        "gemini-3-5-flash",
        "chunks",
        [{"output_text": "no timestamps here"}] * 2,
    )
    (raw / "part-009.json").write_text(
        "not json at all"
    )  # orphan from a forced mode switch

    assert main(["--root", str(tmp_path), "build", "gemini-3-5-flash"]) == 0

    normalized = json.loads((out / "normalized.json").read_text())
    assert len(normalized["segments"]) == 2
    assert any("timestamps could not be parsed" in n for n in normalized["notes"])
    assert "<html" in (out / "transcript.html").read_text()


def test_build_skips_contender_without_results(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _make_audio(tmp_path)
    assert main(["--root", str(tmp_path), "build", "whisper-1"]) == 0
    assert "no results, skipping" in capsys.readouterr().out


def test_unknown_contender_exits_with_message(tmp_path: Path) -> None:
    with pytest.raises(SystemExit, match="unknown contender"):
        main(["--root", str(tmp_path), "build", "nope"])


# ---- redaction layers -------------------------------------------------------------------


def test_describe_failure_redacts_repr_escaped_key_with_trailing_newline() -> None:
    keys = {
        "OPENAI_API_KEY": FAKE_KEY + "\n"
    }  # unstripped on purpose: the formatter must not rely on load_keys
    exc = httpx.LocalProtocolError(
        f"Illegal header value {('Bearer ' + FAKE_KEY + chr(10))!r}"
    )
    assert "\\n" in str(
        exc
    )  # the message holds the backslash-n escaped form, not a real newline

    line = cli._describe_failure(exc, keys)

    assert FAKE_KEY not in line
    assert "LocalProtocolError" in line and "[redacted]" in line


def test_run_with_newline_terminated_key_never_prints_key_core(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _make_audio(tmp_path)
    monkeypatch.setenv("OPENAI_API_KEY", FAKE_KEY + "\n")

    def boom(request: httpx.Request) -> Never:
        msg = f"bad header {('Bearer ' + FAKE_KEY + chr(10))!r}"
        raise httpx.ReadTimeout(msg)

    _mock_client(monkeypatch, boom)

    assert main(["--root", str(tmp_path), "run", "whisper-1", "--smoke"]) == 1
    captured = capsys.readouterr()
    assert FAKE_KEY not in captured.out + captured.err
    assert "ReadTimeout" in captured.err


# ---- --show-error-body ------------------------------------------------------------------


def test_run_default_hides_error_body(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _make_audio(tmp_path)
    monkeypatch.setenv("OPENAI_API_KEY", FAKE_KEY)
    _mock_client(
        monkeypatch,
        lambda request: httpx.Response(400, text="unknown field 'language_hint'"),
    )

    assert main(["--root", str(tmp_path), "run", "whisper-1", "--smoke"]) == 1

    captured = capsys.readouterr()
    assert (
        "HTTP 400" in captured.err
        and "language_hint" not in captured.out + captured.err
    )


def test_run_show_error_body_prints_redacted_truncated_body(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _make_audio(tmp_path)
    monkeypatch.setenv("OPENAI_API_KEY", FAKE_KEY)
    body = f"unknown field 'language_hint', key {FAKE_KEY} rejected " + "x" * 400
    _mock_client(monkeypatch, lambda request: httpx.Response(400, text=body))

    code = main(
        ["--root", str(tmp_path), "run", "whisper-1", "--smoke", "--show-error-body"]
    )

    assert code == 1
    shown = capsys.readouterr().err
    assert "HTTP 400" in shown and "unknown field 'language_hint'" in shown
    assert FAKE_KEY not in shown and "[redacted]" in shown
    assert shown.count("x") <= 300


def test_show_error_body_redacts_before_truncating_a_key_that_straddles_the_cut() -> (
    None
):
    keys = {"OPENAI_API_KEY": FAKE_KEY}
    body = "a" * (300 - 5) + FAKE_KEY + "tail"
    line = cli._describe_failure(cli.ApiError(400, body), keys, show_body=True)
    assert FAKE_KEY[:5] not in line and FAKE_KEY not in line


# ---- per-contender isolation ------------------------------------------------------------


@pytest.mark.parametrize(
    "exc",
    [
        FileNotFoundError("prep.json missing"),
        ValueError("bad shape"),
        json.JSONDecodeError("bad json", "doc", 0),
    ],
)
def test_run_all_continues_after_untyped_failure_and_exits_nonzero(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    exc: Exception,
) -> None:
    _make_audio(tmp_path)
    monkeypatch.setenv("OPENAI_API_KEY", FAKE_KEY)
    monkeypatch.setattr(
        cli,
        "CONTENDERS",
        {k: cli.CONTENDERS[k] for k in ("whisper-1", "gpt-transcribe")},
    )
    _mock_client(monkeypatch, lambda request: httpx.Response(200, json={}))
    seen = []

    def fake_run(
        c: Contender,
        primary: list[Part],
        chunks: list[Part] | None,
        key: str,
        hints: list[str],
        out_dir: Path,
        client: httpx.Client,
        *,
        force: bool = False,
    ) -> None:
        seen.append(c.id)
        if c.id == "whisper-1":
            raise exc

    monkeypatch.setattr(cli, "run_with_fallback", fake_run)

    assert main(["--root", str(tmp_path), "run", "all", "--smoke"]) == 1

    captured = capsys.readouterr()
    assert seen == ["whisper-1", "gpt-transcribe"]
    assert "whisper-1: FAILED" in captured.err and "gpt-transcribe: ok" in captured.out


def _good_gemini(tmp_path: Path) -> Path:
    out = tmp_path / "results" / "full" / "gemini-3-5-flash"
    out.mkdir(parents=True)
    (out / "summary.json").write_text(json.dumps({"parts_mode": "chunks"}))
    _write_raws(
        tmp_path,
        out,
        "gemini-3-5-flash",
        "chunks",
        [{"output_text": "no timestamps here"}] * 2,
    )
    return out


@pytest.mark.parametrize(
    "raw_text", [None, "{not json"], ids=["missing-raw", "bad-json"]
)
def test_build_all_continues_after_untyped_failure_and_exits_nonzero(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], raw_text: str | None
) -> None:
    _make_audio(tmp_path)
    broken = tmp_path / "results" / "full" / "whisper-1"
    broken.mkdir(parents=True)
    (broken / "summary.json").write_text(json.dumps({"parts_mode": "chunks"}))
    _write_raws(tmp_path, broken, "whisper-1", "chunks", [{}, {}])
    if raw_text is None:
        (broken / "raw" / "part-000.json").unlink()
    else:
        (broken / "raw" / "part-000.json").write_text(raw_text)
    good = _good_gemini(tmp_path)

    assert main(["--root", str(tmp_path), "build", "all"]) == 1

    captured = capsys.readouterr()
    assert "whisper-1: FAILED" in captured.err
    assert "gemini-3-5-flash: built 2 segments" in captured.out
    assert (good / "normalized.json").exists()


def test_build_all_with_one_contender_with_results_and_the_rest_without(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _make_audio(tmp_path)
    _good_gemini(tmp_path)

    assert main(["--root", str(tmp_path), "build", "all"]) == 0

    out = capsys.readouterr().out
    assert "gemini-3-5-flash: built 2 segments" in out
    assert "whisper-1: no results, skipping" in out


def test_build_follows_fallback_parts_mode_for_a_whole_mode_contender(
    tmp_path: Path,
) -> None:
    _make_audio(tmp_path)
    out = (
        tmp_path / "results" / "full" / "deepgram-nova-3"
    )  # whole-mode contender that fell back
    out.mkdir(parents=True)
    (out / "summary.json").write_text(
        json.dumps({"parts_mode": "chunks", "fallback": True})
    )
    raws = [
        {
            "results": {
                "utterances": [
                    {"start": 1.0, "end": 2.0, "speaker": 0, "transcript": f"part {i}"}
                ]
            }
        }
        for i in (0, 1)
    ]
    _write_raws(tmp_path, out, "deepgram-nova-3", "chunks", raws)

    assert main(["--root", str(tmp_path), "build", "deepgram-nova-3"]) == 0

    starts = [
        s["start"]
        for s in json.loads((out / "normalized.json").read_text())["segments"]
    ]
    assert starts == [
        1.0,
        61.0,
    ]  # chunk offsets 0 and 60 applied, not one whole-file part


# ---- audit command ----------------------------------------------------------------------


def _html(tmp_path: Path, cid: str, *, smoke: bool = False) -> Path:
    path = (
        tmp_path / "results" / ("smoke" if smoke else "full") / cid / "transcript.html"
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("<html></html>")
    return path


def test_audit_reports_skipped_and_audited_contenders(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _html(tmp_path, "whisper-1")
    audited = []
    monkeypatch.setattr(
        cli,
        "run_audit",
        lambda html, out, root: audited.append((html.parent.name, out.name)),
    )

    assert main(["--root", str(tmp_path), "audit", "all"]) == 0

    out = capsys.readouterr().out
    assert audited == [("whisper-1", "audit")]
    assert "whisper-1: audited" in out
    assert "gpt-transcribe: skipped: no transcript.html" in out


def test_audit_exits_nonzero_when_nothing_was_audited(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(cli, "run_audit", lambda *a: pytest.fail("must not run"))

    assert main(["--root", str(tmp_path), "audit", "all"]) == 1

    captured = capsys.readouterr()
    assert "skipped: no transcript.html" in captured.out
    assert "nothing was audited" in captured.err


def test_audit_all_continues_after_called_process_error_and_prints_redacted_stderr_tail(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", FAKE_KEY)
    _html(tmp_path, "whisper-1")
    _html(tmp_path, "gpt-transcribe")
    audited = []

    def fake_audit(html: Path, out: Path, root: Path) -> None:
        if html.parent.name == "whisper-1":
            noise = "n" * 1000
            raise subprocess.CalledProcessError(
                1, ["lighthouse"], "", f"{noise}\nfatal: used {FAKE_KEY} here"
            )
        audited.append(html.parent.name)

    monkeypatch.setattr(cli, "run_audit", fake_audit)

    assert main(["--root", str(tmp_path), "audit", "all"]) == 1

    captured = capsys.readouterr()
    assert audited == ["gpt-transcribe"] and "gpt-transcribe: audited" in captured.out
    assert (
        "whisper-1: FAILED" in captured.err
        and "fatal: used [redacted] here" in captured.err
    )
    assert FAKE_KEY not in captured.out + captured.err
    assert captured.err.count("n") < 500  # only the last ~400 characters of stderr


def test_audit_all_continues_after_missing_tool_and_after_timeout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    for cid in ("whisper-1", "gpt-transcribe", "gemini-3-5-flash"):
        _html(tmp_path, cid)
    audited = []

    def fake_audit(html: Path, out: Path, root: Path) -> None:
        cid = html.parent.name
        if cid == "whisper-1":
            raise FileNotFoundError(2, "No such file or directory", "node")
        if cid == "gpt-transcribe":
            raise subprocess.TimeoutExpired(["node"], 300, stderr=b"still running")
        audited.append(cid)

    monkeypatch.setattr(cli, "run_audit", fake_audit)

    assert main(["--root", str(tmp_path), "audit", "all"]) == 1

    captured = capsys.readouterr()
    assert audited == ["gemini-3-5-flash"]
    assert "whisper-1: FAILED" in captured.err and "FileNotFoundError" in captured.err
    assert "gpt-transcribe: FAILED" in captured.err and "TimeoutExpired" in captured.err
    assert "still running" in captured.err


# ---- report command ---------------------------------------------------------------------


def test_report_fails_clearly_when_run_dir_is_missing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["--root", str(tmp_path), "report"]) == 1
    assert "no results directory" in capsys.readouterr().err


def test_report_fails_clearly_when_no_contender_loaded(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "results" / "full").mkdir(parents=True)
    assert main(["--root", str(tmp_path), "report"]) == 1
    assert "no contender results" in capsys.readouterr().err
    assert not (tmp_path / "results" / "full" / "REPORT.md").exists()


def test_report_writes_report_md_and_reads_spot_terms(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    base = tmp_path / "results" / "smoke" / "whisper-1"
    base.mkdir(parents=True)
    (base / "normalized.json").write_text(
        json.dumps(
            {
                "contender_id": "whisper-1",
                "segments": [
                    {
                        "start": 0.0,
                        "end": 1.0,
                        "speaker": None,
                        "text": "private equity pacing",
                        "kind": "speech",
                    }
                ],
                "notes": [],
            }
        )
    )
    (tmp_path / "scoring").mkdir()
    (tmp_path / "scoring" / "spot_terms.txt").write_text("private equity\n")

    assert main(["--root", str(tmp_path), "report", "--smoke"]) == 0

    report = (tmp_path / "results" / "smoke" / "REPORT.md").read_text()
    assert "| private equity | 1 |" in report
    assert "REPORT.md" in capsys.readouterr().out


# ---- shape command ----------------------------------------------------------------------


def test_shape_command_prints_keys_and_types_only(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    raw = tmp_path / "raw.json"
    raw.write_text(json.dumps({"text": "secret words", "segments": [{"start": 1.0}]}))

    assert main(["shape", str(raw)]) == 0

    out = capsys.readouterr().out
    assert json.loads(out) == {"text": "str", "segments": [{"start": "float"}]}
    assert "secret words" not in out


# ---- CLI resilience: unexpected exceptions, redaction, debug traceback, stale results ----


def _broken_whisper(tmp_path: Path) -> Path:
    broken = tmp_path / "results" / "full" / "whisper-1"
    broken.mkdir(parents=True)
    (broken / "summary.json").write_text(json.dumps({"parts_mode": "chunks"}))
    _write_raws(tmp_path, broken, "whisper-1", "chunks", [{"segments": []}] * 2)
    return broken


def _normalize_failing_for_whisper(
    monkeypatch: pytest.MonkeyPatch, exc: Exception
) -> None:
    real = cli.normalize

    def fake(c: Contender, pairs: list[tuple[Part, JSON]]) -> Transcript:
        if c.id == "whisper-1":
            raise exc
        return real(c, pairs)

    monkeypatch.setattr(cli, "normalize", fake)


@pytest.mark.parametrize(
    "exc",
    [
        TypeError("'<' not supported between instances of 'NoneType' and 'float'"),
        AttributeError("'NoneType' object has no attribute 'get'"),
        IndexError("list index out of range"),
    ],
    ids=lambda e: type(e).__name__,
)
def test_build_all_continues_after_unexpected_exception_from_normalize(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    exc: Exception,
) -> None:
    _make_audio(tmp_path)
    _broken_whisper(tmp_path)
    good = _good_gemini(tmp_path)
    _normalize_failing_for_whisper(monkeypatch, exc)

    assert main(["--root", str(tmp_path), "build", "all"]) == 1

    captured = capsys.readouterr()
    assert f"whisper-1: FAILED {type(exc).__name__}: {exc}" in captured.err
    assert "Traceback" not in captured.err
    assert "gemini-3-5-flash: built 2 segments" in captured.out
    assert (good / "normalized.json").exists()


@pytest.mark.parametrize(
    "exc",
    [
        TypeError("None is not subscriptable"),
        AttributeError("'NoneType' object has no attribute 'strip'"),
    ],
    ids=lambda e: type(e).__name__,
)
def test_run_all_continues_after_unexpected_exception(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    exc: Exception,
) -> None:
    _make_audio(tmp_path)
    monkeypatch.setenv("OPENAI_API_KEY", FAKE_KEY)
    monkeypatch.setattr(
        cli,
        "CONTENDERS",
        {k: cli.CONTENDERS[k] for k in ("whisper-1", "gpt-transcribe")},
    )
    _mock_client(monkeypatch, lambda request: httpx.Response(200, json={}))
    seen = []

    def fake_run(
        c: Contender,
        primary: list[Part],
        chunks: list[Part] | None,
        key: str,
        hints: list[str],
        out_dir: Path,
        client: httpx.Client,
        *,
        force: bool = False,
    ) -> None:
        seen.append(c.id)
        if c.id == "whisper-1":
            raise exc

    monkeypatch.setattr(cli, "run_with_fallback", fake_run)

    assert main(["--root", str(tmp_path), "run", "all", "--smoke"]) == 1

    captured = capsys.readouterr()
    assert seen == ["whisper-1", "gpt-transcribe"]
    assert f"whisper-1: FAILED {type(exc).__name__}" in captured.err
    assert "gpt-transcribe: ok" in captured.out and "Traceback" not in captured.err


def test_debug_flag_prints_redacted_traceback_for_unexpected_exception(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _make_audio(tmp_path)
    monkeypatch.setenv("OPENAI_API_KEY", FAKE_KEY)
    _broken_whisper(tmp_path)
    _normalize_failing_for_whisper(monkeypatch, TypeError(f"bad value near {FAKE_KEY}"))

    assert main(["--root", str(tmp_path), "--debug", "build", "whisper-1"]) == 1

    err = capsys.readouterr().err
    assert "whisper-1: FAILED TypeError" in err
    assert "Traceback (most recent call last)" in err and "fake" in err
    assert FAKE_KEY not in err and "[redacted]" in err


def test_debug_flag_prints_redacted_traceback_for_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _make_audio(tmp_path)
    monkeypatch.setenv("OPENAI_API_KEY", FAKE_KEY)

    def fake_run(*args: object, **kwargs: object) -> Never:
        msg = f"oops {FAKE_KEY}"
        raise AttributeError(msg)

    monkeypatch.setattr(cli, "run_with_fallback", fake_run)

    assert (
        main(["--root", str(tmp_path), "--debug", "run", "whisper-1", "--smoke"]) == 1
    )

    err = capsys.readouterr().err
    assert "Traceback (most recent call last)" in err and "AttributeError" in err
    assert FAKE_KEY not in err


def test_audit_redacts_stderr_tail_before_cutting_a_key_that_straddles_the_cut(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", FAKE_KEY)
    _html(tmp_path, "whisper-1")
    # The last 400 characters would start 10 characters into the key if cut before redaction.
    stderr = FAKE_KEY + "y" * (cli.STDERR_TAIL_CHARS - 10)

    def fake_audit(html: Path, out: Path, root: Path) -> Never:
        raise subprocess.CalledProcessError(1, ["lighthouse"], "", stderr)

    monkeypatch.setattr(cli, "run_audit", fake_audit)

    assert main(["--root", str(tmp_path), "audit", "whisper-1"]) == 1

    err = capsys.readouterr().err
    assert "tool stderr" in err
    assert FAKE_KEY[-10:] not in err and FAKE_KEY[:5] not in err


@pytest.mark.parametrize(
    "exc",
    [
        PermissionError(13, "Permission denied", "/x/node_modules/.bin/lighthouse"),
        OSError(8, "Exec format error", "/x/node_modules/.bin/lighthouse"),
    ],
    ids=lambda e: type(e).__name__,
)
def test_audit_all_continues_after_permission_or_os_error(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    exc: Exception,
) -> None:
    for cid in ("whisper-1", "gpt-transcribe"):
        _html(tmp_path, cid)
    audited = []

    def fake_audit(html: Path, out: Path, root: Path) -> None:
        if html.parent.name == "whisper-1":
            raise exc
        audited.append(html.parent.name)

    monkeypatch.setattr(cli, "run_audit", fake_audit)

    assert main(["--root", str(tmp_path), "audit", "all"]) == 1

    captured = capsys.readouterr()
    assert audited == ["gpt-transcribe"]
    assert f"whisper-1: FAILED audit {type(exc).__name__}" in captured.err


@pytest.mark.parametrize("command", ["build", "audit"])
def test_build_and_audit_survive_an_unreadable_env_file(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    command: str,
) -> None:
    bad = tmp_path / "bad.env"
    bad.write_bytes(b"OPENAI_API_KEY=\xff\xfe\xfa\n")  # not UTF-8
    monkeypatch.setenv("ASR_TRANSCRIPTION_ENV_FILE", str(bad))
    monkeypatch.setenv(
        "DEEPGRAM_API_KEY", FAKE_KEY
    )  # still redacted: env keys remain the fallback
    _make_audio(tmp_path)
    _good_gemini(tmp_path)
    _html(tmp_path, "whisper-1")
    monkeypatch.setattr(
        cli,
        "run_audit",
        lambda html, out, root: (_ for _ in ()).throw(
            RuntimeError(f"no chrome {FAKE_KEY}")
        ),
    )

    code = main(["--root", str(tmp_path), command, "all"])

    shown = capsys.readouterr()
    assert code == (1 if command == "audit" else 0)
    if command == "audit":
        assert "RuntimeError" in shown.err and FAKE_KEY not in shown.err + shown.out


def test_build_removes_stale_audit_results_for_that_contender(tmp_path: Path) -> None:
    _make_audio(tmp_path)
    good = _good_gemini(tmp_path)
    other = tmp_path / "results" / "full" / "whisper-1" / "audit"
    other.mkdir(parents=True)
    (other / "audit_summary.json").write_text("{}")
    audit_dir = good / "audit"
    audit_dir.mkdir()
    for name in ("audit_summary.json", "lighthouse.json", "axe.json"):
        (audit_dir / name).write_text("{}")
    (audit_dir / "keepme.txt").write_text("x")

    assert main(["--root", str(tmp_path), "build", "gemini-3-5-flash"]) == 0

    assert [p.name for p in audit_dir.iterdir()] == ["keepme.txt"]
    assert (other / "audit_summary.json").exists()  # another contender is untouched


# ---- build refuses raw files that do not belong to the summary's parts ------------------


def _whole_deepgram(tmp_path: Path) -> Path:
    """A finished whole-file deepgram result: one part covering the whole 120 s of audio."""
    audio = tmp_path / "audio"
    info = json.loads((audio / "prep.json").read_text())
    work = audio / "work.mp3"
    work.write_bytes(b"fake-mp3")
    info["duration"] = 120.0
    info["work"] = str(work)
    (audio / "prep.json").write_text(json.dumps(info))
    out = tmp_path / "results" / "full" / "deepgram-nova-3"
    out.mkdir(parents=True)
    (out / "summary.json").write_text(
        json.dumps({"parts_mode": "whole", "fallback": False})
    )
    raw = {
        "results": {
            "utterances": [
                {"start": 1.0, "end": 2.0, "speaker": 0, "transcript": "whole"}
            ]
        }
    }
    _write_raws(tmp_path, out, "deepgram-nova-3", "whole", [raw])
    return out


def test_build_happy_path_passes_the_sidecar_check_for_whole_and_chunks(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _make_audio(tmp_path)
    _good_gemini(tmp_path)
    _whole_deepgram(tmp_path)
    assert main(["--root", str(tmp_path), "build", "all"]) == 0
    out = capsys.readouterr().out
    assert (
        "gemini-3-5-flash: built 2 segments" in out
        and "deepgram-nova-3: built 1 segments" in out
    )


def test_build_refuses_a_chunk_written_over_a_whole_part(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The failed `--force` scenario: summary says whole, part-000 now holds chunk 0 from the fallback."""
    _make_audio(tmp_path)
    out = _whole_deepgram(tmp_path)
    chunk0 = load_parts(tmp_path / "audio", "chunks", smoke=False)[0]
    meta = _meta_for(CONTENDERS["deepgram-nova-3"], chunk0, "chunks")
    (out / "raw" / "part-000.meta.json").write_text(json.dumps(meta))
    before = (out / "raw" / "part-000.json").read_text()

    assert main(["--root", str(tmp_path), "build", "deepgram-nova-3"]) == 1

    err = capsys.readouterr().err
    assert "deepgram-nova-3: FAILED" in err and "part-000" in err and "run" in err
    assert (
        not (out / "normalized.json").exists()
        and not (out / "transcript.html").exists()
    )
    assert (out / "raw" / "part-000.json").read_text() == before


def test_build_refuses_a_sidecar_from_another_chunking(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _make_audio(tmp_path)
    out = _good_gemini(tmp_path)
    meta_path = out / "raw" / "part-001.meta.json"
    meta = json.loads(meta_path.read_text())
    meta["end"] = 300.0  # raw file written for a different prep
    meta_path.write_text(json.dumps(meta))

    assert main(["--root", str(tmp_path), "build", "gemini-3-5-flash"]) == 1

    assert "part-001" in capsys.readouterr().err
    assert not (out / "normalized.json").exists()


@pytest.mark.parametrize("damage", ["missing", "unreadable", "other_contender"])
def test_build_refuses_a_missing_or_foreign_sidecar(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], damage: str
) -> None:
    _make_audio(tmp_path)
    out = _good_gemini(tmp_path)
    meta_path = out / "raw" / "part-000.meta.json"
    if damage == "missing":
        meta_path.unlink()
    elif damage == "unreadable":
        meta_path.write_text("{not json")
    else:
        meta_path.write_text(
            json.dumps({**json.loads(meta_path.read_text()), "contender": "whisper-1"})
        )

    assert main(["--root", str(tmp_path), "build", "gemini-3-5-flash"]) == 1

    assert "part-000" in capsys.readouterr().err
    assert not (out / "normalized.json").exists()


def test_describe_failure_names_payment_required_for_http_402() -> None:
    line = cli._describe_failure(
        cli.ApiError(402, "vendor text: acct_42 balance 0.00"), {}
    )
    assert line == "HTTP 402 (payment required (account balance too low))"
    assert "acct_42" not in line and "request rejected" not in line


def test_build_does_not_print_vendor_error_text_by_default(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _make_audio(tmp_path)
    out = tmp_path / "results" / "full" / "gemini-3-5-flash"
    out.mkdir(parents=True)
    (out / "summary.json").write_text(json.dumps({"parts_mode": "chunks"}))
    vendor_text = "quota exceeded for account acct_42"
    _write_raws(
        tmp_path,
        out,
        "gemini-3-5-flash",
        "chunks",
        [{"error": {"message": vendor_text}}, {"output_text": "fine"}],
    )

    assert main(["--root", str(tmp_path), "build", "gemini-3-5-flash"]) == 1

    err = capsys.readouterr().err
    assert "gemini-3-5-flash: FAILED" in err and "VendorResponseError" in err
    assert vendor_text not in err and "acct_42" not in err


@pytest.mark.parametrize("value", ["0", "-5", "59", "nan", "abc"])
def test_prep_rejects_a_target_below_60_seconds(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], value: str
) -> None:
    # --root points at an empty tmp dir so a missing validation can never re-prep the real audio/.
    with pytest.raises(SystemExit) as caught:
        main(
            [
                "--root",
                str(tmp_path),
                "prep",
                "--source",
                str(tmp_path / "x.mp3"),
                "--target",
                value,
            ]
        )
    assert caught.value.code == 2
    assert "--target" in capsys.readouterr().err


def test_prep_accepts_a_target_of_60_seconds(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen = {}
    monkeypatch.setattr(
        cli,
        "prepare",
        lambda src, audio, target: (
            seen.update(target=target)
            or {"duration": 1.0, "chunks": [], "silences_found": 0}
        ),
    )
    assert (
        main(["--root", str(tmp_path), "prep", "--source", "x.mp3", "--target", "60"])
        == 0
    )
    assert seen["target"] == 60.0


# ---- explicit-only contenders -----------------------------------------------------------------


def test_run_all_leaves_out_explicit_only_contenders_and_says_so(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _make_audio(tmp_path)
    monkeypatch.setenv("OPENAI_API_KEY", FAKE_KEY)
    monkeypatch.setenv("ELEVENLABS_API_KEY", FAKE_KEY)
    monkeypatch.setattr(
        cli,
        "CONTENDERS",
        {k: CONTENDERS[k] for k in ("whisper-1", "elevenlabs-scribe-v3-native")},
    )
    _mock_client(monkeypatch, lambda request: httpx.Response(200, json={}))
    seen = []
    monkeypatch.setattr(cli, "run_with_fallback", lambda c, *a, **k: seen.append(c.id))

    assert main(["--root", str(tmp_path), "run", "all", "--smoke"]) == 0

    assert seen == ["whisper-1"]
    assert "skipping elevenlabs-scribe-v3-native" in capsys.readouterr().err


def test_run_by_id_runs_an_explicit_only_contender_with_the_elevenlabs_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _make_audio(tmp_path)
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "keyterms.txt").write_text("OPERF\n")
    monkeypatch.setenv("ELEVENLABS_API_KEY", FAKE_KEY)
    _mock_client(monkeypatch, lambda request: httpx.Response(200, json={}))
    calls = []

    def fake_run(
        c: Contender,
        primary: list[Part],
        chunks: list[Part] | None,
        key: str,
        hints: list[str],
        out_dir: Path,
        client: httpx.Client,
        *,
        force: bool = False,
    ) -> None:
        calls.append(
            (c.id, key, hints, [p.end for p in primary], chunks, out_dir.parts[-2:])
        )

    monkeypatch.setattr(cli, "run_with_fallback", fake_run)

    assert (
        main(["--root", str(tmp_path), "run", "elevenlabs-scribe-v3-native", "--smoke"])
        == 0
    )

    assert calls == [
        (
            "elevenlabs-scribe-v3-native",
            FAKE_KEY,
            ["OPERF"],
            [30.0],
            None,
            ("smoke", "elevenlabs-scribe-v3-native"),
        )
    ]


def test_run_by_id_without_the_elevenlabs_key_fails_before_any_call(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _make_audio(tmp_path)
    for name in (
        "OPENAI_API_KEY",
        "DEEPGRAM_API_KEY",
        "OPENROUTER_API_KEY",
        "ELEVENLABS_API_KEY",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("ASR_TRANSCRIPTION_ENV_FILE", str(tmp_path / "no.env"))
    monkeypatch.setattr(
        cli, "run_with_fallback", lambda *a, **k: pytest.fail("must not run")
    )
    assert (
        main(["--root", str(tmp_path), "run", "elevenlabs-scribe-v3-native", "--smoke"])
        == 1
    )
    assert "ELEVENLABS_API_KEY" in capsys.readouterr().err


def test_build_all_still_covers_explicit_only_contenders() -> None:
    assert cli._select("all") == list(CONTENDERS)
    assert "elevenlabs-scribe-v3-native" not in cli._select("all", for_run=True)
    assert cli._select("elevenlabs-scribe-v3-native", for_run=True) == [
        "elevenlabs-scribe-v3-native"
    ]
