import json

import httpx

from asr_pilot.audio import Part
from asr_pilot.contenders import CONTENDERS
from asr_pilot.runner import run_contender, run_with_fallback


def make_parts(tmp_path, n=2):
    parts = []
    for i in range(n):
        f = tmp_path / f"c{i}.mp3"
        f.write_bytes(b"ID3fake")
        parts.append(Part(i, i * 600.0, (i + 1) * 600.0, f))
    return parts


def counting_client(responses):
    calls = []

    def handler(request):
        calls.append(request)
        status, payload = responses[min(len(calls) - 1, len(responses) - 1)]
        return httpx.Response(status, json=payload)

    return httpx.Client(transport=httpx.MockTransport(handler)), calls


def test_run_writes_raw_log_and_summary_without_the_key(tmp_path):
    client, _ = counting_client([(200, {"text": "hi"})])
    out = tmp_path / "out"
    key = "sk-secret-123"
    run_contender(CONTENDERS["whisper-1"], make_parts(tmp_path), key, [], out, client, parts_mode="chunks")
    assert json.loads((out / "raw" / "part-001.json").read_text()) == {"text": "hi"}
    summary = json.loads((out / "summary.json").read_text())
    assert summary["parts_mode"] == "chunks" and summary["audio_minutes"] == 20.0
    assert summary["estimated_cost_usd"] == 0.12
    for name in ("run.log", "summary.json"):
        assert key not in (out / name).read_text()


def test_second_run_uses_the_cache(tmp_path):
    client, calls = counting_client([(200, {"text": "hi"})])
    out = tmp_path / "out"
    parts = make_parts(tmp_path)
    run_contender(CONTENDERS["whisper-1"], parts, "k", [], out, client, parts_mode="chunks")
    run_contender(CONTENDERS["whisper-1"], parts, "k", [], out, client, parts_mode="chunks")
    assert len(calls) == 2  # one call per part, none on the rerun


def test_force_ignores_the_cache(tmp_path):
    client, calls = counting_client([(200, {"text": "hi"})])
    out = tmp_path / "out"
    parts = make_parts(tmp_path, 1)
    run_contender(CONTENDERS["whisper-1"], parts, "k", [], out, client, parts_mode="chunks")
    run_contender(CONTENDERS["whisper-1"], parts, "k", [], out, client, parts_mode="chunks", force=True)
    assert len(calls) == 2


def test_deepgram_504_falls_back_to_chunks(tmp_path):
    client, calls = counting_client([(504, {"err": "timeout"}), (200, {"results": {}})])
    out = tmp_path / "out"
    whole = make_parts(tmp_path, 1)
    chunks = make_parts(tmp_path, 2)
    run_with_fallback(CONTENDERS["deepgram-nova-3"], whole, chunks, "k", [], out, client, sleep=lambda s: None)
    summary = json.loads((out / "summary.json").read_text())
    assert summary["parts_mode"] == "chunks" and summary["fallback"] is True
    assert len(calls) == 3  # one failed whole-file call, then two chunk calls
