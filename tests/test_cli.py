import json

import httpx
import pytest

from asr_pilot import cli
from asr_pilot.cli import describe_shape, main
from asr_pilot.vendors import TIMEOUT

FAKE_KEY = "sk-test-FAKEKEY-0123456789"
SECRET_BODY = "vendor says your key sk-test-FAKEKEY-0123456789 is bad, account acct_42"


def test_describe_shape_lists_keys_and_types_not_values():
    shape = describe_shape({"text": "secret words", "segments": [{"start": 1.0, "speaker": 0}], "n": 3})
    assert shape == {"text": "str", "segments": [{"start": "float", "speaker": "int"}], "n": "int"}


def _make_audio(root, n_chunks=2):
    audio = root / "audio"
    (audio / "chunks").mkdir(parents=True)
    chunks = []
    for i in range(n_chunks):
        path = audio / "chunks" / f"chunk-{i:03d}.mp3"
        path.write_bytes(b"fake-mp3")
        chunks.append({"index": i, "start": i * 60.0, "end": (i + 1) * 60.0, "path": str(path)})
    smoke = audio / "smoke.mp3"
    smoke.write_bytes(b"fake-mp3")
    (audio / "prep.json").write_text(json.dumps({
        "duration": 60.0 * n_chunks, "work": str(audio / "work.mp3"), "smoke": str(smoke),
        "smoke_seconds": 30.0, "silences_found": 0, "chunks": chunks}))
    return audio


def _mock_client(monkeypatch, handler):
    """Route the CLI's httpx.Client to a MockTransport and record the kwargs it was built with."""
    built = {}
    real = httpx.Client

    def factory(**kwargs):
        built.update(kwargs)
        return real(transport=httpx.MockTransport(handler), **kwargs)

    monkeypatch.setattr(cli.httpx, "Client", factory)
    return built


def test_run_builds_client_with_vendor_timeout_and_writes_per_contender_dir(tmp_path, monkeypatch):
    _make_audio(tmp_path)
    monkeypatch.setenv("OPENAI_API_KEY", FAKE_KEY)
    body = {"text": "hello", "segments": [{"start": 0.0, "end": 1.0, "text": "hello"}]}
    built = _mock_client(monkeypatch, lambda request: httpx.Response(200, json=body))

    assert main(["--root", str(tmp_path), "run", "whisper-1", "--smoke"]) == 0

    assert built["timeout"] is TIMEOUT
    out = tmp_path / "results" / "smoke" / "whisper-1"
    assert (out / "raw" / "part-000.json").exists()
    assert json.loads((out / "summary.json").read_text())["parts"] == 1


def test_run_failure_prints_status_only_never_body_or_key(tmp_path, monkeypatch, capsys):
    _make_audio(tmp_path)
    monkeypatch.setenv("OPENAI_API_KEY", FAKE_KEY)
    _mock_client(monkeypatch, lambda request: httpx.Response(401, text=SECRET_BODY))

    assert main(["--root", str(tmp_path), "run", "whisper-1", "--smoke"]) == 1

    captured = capsys.readouterr()
    shown = captured.out + captured.err
    assert "whisper-1: FAILED" in shown and "401" in shown
    assert FAKE_KEY not in shown and "acct_42" not in shown and "vendor says" not in shown
    for path in tmp_path.rglob("*"):
        if path.is_file() and path.suffix in {".log", ".json"}:
            assert FAKE_KEY not in path.read_text() and "acct_42" not in path.read_text()


def test_run_transport_error_redacts_key_from_message(tmp_path, monkeypatch, capsys):
    _make_audio(tmp_path)
    monkeypatch.setenv("OPENAI_API_KEY", FAKE_KEY)

    def boom(request):
        # ReadTimeout is not retried, so the test never sleeps through the backoff delays.
        raise httpx.ReadTimeout(f"timed out, auth was Bearer {FAKE_KEY}")

    _mock_client(monkeypatch, boom)

    assert main(["--root", str(tmp_path), "run", "whisper-1", "--smoke"]) == 1
    captured = capsys.readouterr()
    assert FAKE_KEY not in captured.out + captured.err
    assert "ReadTimeout" in captured.err and "[redacted]" in captured.err


def test_run_without_key_reports_the_key_name_and_fails(tmp_path, capsys):
    _make_audio(tmp_path)
    assert main(["--root", str(tmp_path), "run", "whisper-1", "--smoke"]) == 1
    assert "OPENAI_API_KEY" in capsys.readouterr().err


def test_build_reads_raws_by_part_list_ignores_orphans_and_keeps_notes(tmp_path):
    _make_audio(tmp_path)
    out = tmp_path / "results" / "full" / "gemini-3-5-flash"
    raw = out / "raw"
    raw.mkdir(parents=True)
    (out / "summary.json").write_text(json.dumps({"parts_mode": "chunks"}))
    for i in (0, 1):
        (raw / f"part-{i:03d}.json").write_text(json.dumps({"output_text": "no timestamps here"}))
        (raw / f"part-{i:03d}.meta.json").write_text("{}")
    (raw / "part-009.json").write_text("not json at all")  # orphan from a forced mode switch

    assert main(["--root", str(tmp_path), "build", "gemini-3-5-flash"]) == 0

    normalized = json.loads((out / "normalized.json").read_text())
    assert len(normalized["segments"]) == 2
    assert any("timestamps could not be parsed" in n for n in normalized["notes"])
    assert "<html" in (out / "transcript.html").read_text()


def test_build_skips_contender_without_results(tmp_path, capsys):
    _make_audio(tmp_path)
    assert main(["--root", str(tmp_path), "build", "whisper-1"]) == 0
    assert "no results, skipping" in capsys.readouterr().out


def test_unknown_contender_exits_with_message(tmp_path):
    with pytest.raises(SystemExit, match="unknown contender"):
        main(["--root", str(tmp_path), "build", "nope"])
