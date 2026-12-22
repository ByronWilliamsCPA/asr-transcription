from __future__ import annotations

import json
from typing import TYPE_CHECKING

import httpx
import pytest

from asr_transcription.audio import Part
from asr_transcription.contenders import CONTENDERS
from asr_transcription.runner import (
    StaleRawError,
    load_verified_raws,
    run_contender,
    run_with_fallback,
)
from asr_transcription.vendors import ApiError

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from asr_transcription.schema import JSON

type Script = Callable[[int, httpx.Request], httpx.Response]


def make_parts(tmp_path: Path, n: int = 2) -> list[Part]:
    parts: list[Part] = []
    for i in range(n):
        f = tmp_path / f"c{i}.mp3"
        f.write_bytes(b"ID3fake")
        parts.append(Part(i, i * 600.0, (i + 1) * 600.0, f))
    return parts


def counting_client(
    responses: list[tuple[int, JSON]],
) -> tuple[httpx.Client, list[httpx.Request]]:
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        status, payload = responses[min(len(calls) - 1, len(responses) - 1)]
        return httpx.Response(status, json=payload)

    return httpx.Client(transport=httpx.MockTransport(handler)), calls


def test_run_writes_raw_log_and_summary_without_the_key(tmp_path: Path) -> None:
    client, _ = counting_client([(200, {"text": "hi"})])
    out = tmp_path / "out"
    key = "sk-secret-123"
    run_contender(
        CONTENDERS["whisper-1"],
        make_parts(tmp_path),
        key,
        [],
        out,
        client,
        parts_mode="chunks",
    )
    assert json.loads((out / "raw" / "part-001.json").read_text()) == {"text": "hi"}
    summary = json.loads((out / "summary.json").read_text())
    assert summary["parts_mode"] == "chunks" and summary["audio_minutes"] == 20.0
    assert summary["estimated_cost_usd"] == 0.12
    files = [f for f in out.rglob("*") if f.is_file()]
    assert {f.name for f in files} >= {
        "part-000.json",
        "part-000.meta.json",
        "run.log",
        "summary.json",
    }
    for f in files:
        assert key not in f.read_text(), f


def test_gemini_summary_has_a_per_minute_estimate_next_to_the_reported_cost(
    tmp_path: Path,
) -> None:
    body = {
        "status": "completed",
        "output": [{"content": [{"type": "output_text", "text": "[00:01] Hi."}]}],
        "usage": {"cost": 0.097},
    }
    client, _ = counting_client([(200, body)])
    out = tmp_path / "out"
    run_contender(
        CONTENDERS["gemini-3-5-flash"],
        make_parts(tmp_path),
        "sk-test",
        [],
        out,
        client,
        parts_mode="chunks",
    )
    summary = json.loads((out / "summary.json").read_text())
    assert summary["estimated_cost_usd"] == round(
        20.0 * CONTENDERS["gemini-3-5-flash"].price_per_min, 4
    )
    assert summary["reported_cost_usd"] == 0.194  # two parts at 0.097 each


def test_second_run_uses_the_cache(tmp_path: Path) -> None:
    client, calls = counting_client([(200, {"text": "hi"})])
    out = tmp_path / "out"
    parts = make_parts(tmp_path)
    run_contender(
        CONTENDERS["whisper-1"], parts, "k", [], out, client, parts_mode="chunks"
    )
    run_contender(
        CONTENDERS["whisper-1"], parts, "k", [], out, client, parts_mode="chunks"
    )
    assert len(calls) == 2  # one call per part, none on the rerun


def test_force_ignores_the_cache(tmp_path: Path) -> None:
    client, calls = counting_client([(200, {"text": "hi"})])
    out = tmp_path / "out"
    parts = make_parts(tmp_path, 1)
    run_contender(
        CONTENDERS["whisper-1"], parts, "k", [], out, client, parts_mode="chunks"
    )
    run_contender(
        CONTENDERS["whisper-1"],
        parts,
        "k",
        [],
        out,
        client,
        parts_mode="chunks",
        force=True,
    )
    assert len(calls) == 2


def test_deepgram_504_falls_back_to_chunks(tmp_path: Path) -> None:
    client, calls = counting_client([(504, {"err": "timeout"}), (200, {"results": {}})])
    out = tmp_path / "out"
    whole = make_parts(tmp_path, 1)
    chunks = make_parts(tmp_path, 2)
    run_with_fallback(
        CONTENDERS["deepgram-nova-3"],
        whole,
        chunks,
        "k",
        [],
        out,
        client,
        sleep=lambda s: None,
    )
    summary = json.loads((out / "summary.json").read_text())
    assert summary["parts_mode"] == "chunks" and summary["fallback"] is True
    assert len(calls) == 3  # one failed whole-file call, then two chunk calls


def scripted_client(script: Script) -> tuple[httpx.Client, list[httpx.Request]]:
    """script(call_number, request) -> httpx.Response, or raises."""
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return script(len(calls), request)

    return httpx.Client(transport=httpx.MockTransport(handler)), calls


def test_failure_with_the_key_in_the_error_body_writes_no_key(tmp_path: Path) -> None:
    key = "sk-secret-123"

    def script(n: int, request: httpx.Request) -> httpx.Response:
        if n == 1:
            return httpx.Response(200, json={"text": "ok"})
        return httpx.Response(400, text=f"Incorrect API key provided: {key}")

    client, _ = scripted_client(script)
    out = tmp_path / "out"
    with pytest.raises(ApiError):
        run_contender(
            CONTENDERS["whisper-1"],
            make_parts(tmp_path),
            key,
            [],
            out,
            client,
            parts_mode="chunks",
        )
    files = [f for f in out.rglob("*") if f.is_file()]
    assert files
    for f in files:
        assert key not in f.read_text(), f


def test_each_raw_file_has_a_matching_sidecar_and_no_tmp_files(tmp_path: Path) -> None:
    client, _ = counting_client([(200, {"text": "hi"})])
    out = tmp_path / "out"
    parts = make_parts(tmp_path)
    run_contender(
        CONTENDERS["whisper-1"], parts, "k", [], out, client, parts_mode="chunks"
    )
    meta = json.loads((out / "raw" / "part-001.meta.json").read_text())
    assert meta == {
        "parts_mode": "chunks",
        "start": 600.0,
        "end": 1200.0,
        "name": "c1.mp3",
        "contender": "whisper-1",
    }
    assert not list(out.rglob("*.tmp"))


def test_raw_file_without_sidecar_is_a_cache_miss(tmp_path: Path) -> None:
    client, calls = counting_client([(200, {"text": "fresh"})])
    out = tmp_path / "out"
    (out / "raw").mkdir(parents=True)
    (out / "raw" / "part-000.json").write_text(json.dumps({"text": "stale"}))
    raws = run_contender(
        CONTENDERS["whisper-1"],
        make_parts(tmp_path, 1),
        "k",
        [],
        out,
        client,
        parts_mode="chunks",
    )
    assert raws == [{"text": "fresh"}] and len(calls) == 1
    assert (out / "raw" / "part-000.meta.json").exists()


@pytest.mark.parametrize("damage", ["corrupt_raw", "corrupt_meta", "other_mode"])
def test_unreadable_or_mismatched_cache_is_a_miss(tmp_path: Path, damage: str) -> None:
    client, calls = counting_client([(200, {"text": "hi"})])
    out = tmp_path / "out"
    parts = make_parts(tmp_path, 1)
    run_contender(
        CONTENDERS["whisper-1"], parts, "k", [], out, client, parts_mode="chunks"
    )
    if damage == "corrupt_raw":
        (out / "raw" / "part-000.json").write_text("{not json")
    elif damage == "corrupt_meta":
        (out / "raw" / "part-000.meta.json").write_text("")
    run_contender(
        CONTENDERS["whisper-1"],
        parts,
        "k",
        [],
        out,
        client,
        parts_mode="whole" if damage == "other_mode" else "chunks",
    )
    assert len(calls) == 2


def test_error_shaped_200_is_not_cached(tmp_path: Path) -> None:
    client, _ = counting_client([(200, {"error": {"message": "overloaded"}})])
    out = tmp_path / "out"
    with pytest.raises(ApiError):
        run_contender(
            CONTENDERS["whisper-1"],
            make_parts(tmp_path, 1),
            "k",
            [],
            out,
            client,
            parts_mode="chunks",
            sleep=lambda s: None,
        )
    assert not list((out / "raw").glob("part-*"))


def test_rerun_after_fallback_reuses_chunks_and_skips_whole(tmp_path: Path) -> None:
    def script(n: int, request: httpx.Request) -> httpx.Response:
        if n == 1:
            return httpx.Response(504, json={"err": "timeout"})
        return httpx.Response(200, json={"results": {"call": n}})

    client, calls = scripted_client(script)
    out = tmp_path / "out"
    whole_file = tmp_path / "whole.mp3"
    whole_file.write_bytes(b"ID3whole")
    whole = [Part(0, 0.0, 1200.0, whole_file)]
    chunks = make_parts(tmp_path, 2)
    dg = CONTENDERS["deepgram-nova-3"]
    first = run_with_fallback(
        dg, whole, chunks, "k", [], out, client, sleep=lambda s: None
    )
    assert len(calls) == 3
    second = run_with_fallback(
        dg, whole, chunks, "k", [], out, client, sleep=lambda s: None
    )
    assert len(calls) == 3  # no whole-file call, no chunk calls
    assert second == first == [{"results": {"call": 2}}, {"results": {"call": 3}}]
    summary = json.loads((out / "summary.json").read_text())
    assert (
        summary["parts_mode"] == "chunks"
        and summary["fallback"] is True
        and summary["parts"] == 2
    )


def test_fallback_logs_its_reason(tmp_path: Path) -> None:
    client, _ = counting_client([(504, {"err": "timeout"}), (200, {"results": {}})])
    out = tmp_path / "out"
    run_with_fallback(
        CONTENDERS["deepgram-nova-3"],
        make_parts(tmp_path, 1),
        make_parts(tmp_path, 2),
        "k",
        [],
        out,
        client,
        sleep=lambda s: None,
    )
    records = [json.loads(line) for line in (out / "run.log").read_text().splitlines()]
    assert {
        "event": "fallback_to_chunks",
        "reason": 504,
        "contender": "deepgram-nova-3",
    } in records


def test_read_timeout_also_falls_back_to_chunks(tmp_path: Path) -> None:
    def script(n: int, request: httpx.Request) -> httpx.Response:
        if n == 1:
            msg = "slow"
            raise httpx.ReadTimeout(msg)
        return httpx.Response(200, json={"results": {}})

    client, calls = scripted_client(script)
    out = tmp_path / "out"
    run_with_fallback(
        CONTENDERS["deepgram-nova-3"],
        make_parts(tmp_path, 1),
        make_parts(tmp_path, 2),
        "k",
        [],
        out,
        client,
        sleep=lambda s: None,
    )
    assert len(calls) == 3
    summary = json.loads((out / "summary.json").read_text())
    assert summary["parts_mode"] == "chunks" and summary["fallback"] is True
    records = [json.loads(line) for line in (out / "run.log").read_text().splitlines()]
    assert any(r.get("reason") == "ReadTimeout" for r in records)


def test_a_400_does_not_fall_back(tmp_path: Path) -> None:
    client, calls = counting_client([(400, {"err": "bad"})])
    out = tmp_path / "out"
    with pytest.raises(ApiError) as exc:
        run_with_fallback(
            CONTENDERS["deepgram-nova-3"],
            make_parts(tmp_path, 1),
            make_parts(tmp_path, 2),
            "k",
            [],
            out,
            client,
            sleep=lambda s: None,
        )
    assert exc.value.status_code == 400 and len(calls) == 1


def test_run_start_removes_the_old_summary_and_derived_files(tmp_path: Path) -> None:
    out = tmp_path / "out"
    client, _ = counting_client([(200, {"text": "hi"})])
    parts = make_parts(tmp_path, 1)
    run_contender(
        CONTENDERS["whisper-1"], parts, "k", [], out, client, parts_mode="chunks"
    )
    for name in ("normalized.json", "transcript.html"):
        (out / name).write_text("old")
    assert (out / "summary.json").exists()

    failing, _ = counting_client([(400, {"err": "bad"})])
    with pytest.raises(ApiError):
        run_contender(
            CONTENDERS["whisper-1"],
            parts,
            "k",
            [],
            out,
            failing,
            force=True,
            parts_mode="chunks",
            sleep=lambda s: None,
        )

    assert not (out / "summary.json").exists()
    assert (
        not (out / "normalized.json").exists()
        and not (out / "transcript.html").exists()
    )


def test_failed_force_whole_call_then_failed_chunk_leaves_no_summary_claiming_whole(
    tmp_path: Path,
) -> None:
    out = tmp_path / "out"
    whole_file = tmp_path / "whole.mp3"
    whole_file.write_bytes(b"ID3whole")
    whole = [Part(0, 0.0, 1200.0, whole_file)]
    chunks = make_parts(tmp_path, 2)
    dg = CONTENDERS["deepgram-nova-3"]
    ok, _ = counting_client([(200, {"results": {}})])
    run_with_fallback(dg, whole, None, "k", [], out, ok, sleep=lambda s: None)
    assert json.loads((out / "summary.json").read_text())["parts_mode"] == "whole"

    def script(n: int, request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            504 if n == 1 else (200 if n == 2 else 400), json={"results": {}}
        )

    client, _ = scripted_client(script)
    with pytest.raises(ApiError):
        run_with_fallback(
            dg, whole, chunks, "k", [], out, client, force=True, sleep=lambda s: None
        )

    assert not (out / "summary.json").exists()


def test_load_verified_raws_returns_raws_in_part_order(tmp_path: Path) -> None:
    out = tmp_path / "out"
    client, _ = counting_client([(200, {"text": "hi"})])
    parts = make_parts(tmp_path)
    run_contender(
        CONTENDERS["whisper-1"], parts, "k", [], out, client, parts_mode="chunks"
    )
    assert (
        load_verified_raws(CONTENDERS["whisper-1"], parts, "chunks", out / "raw")
        == [{"text": "hi"}] * 2
    )


def test_load_verified_raws_refuses_the_wrong_mode(tmp_path: Path) -> None:
    out = tmp_path / "out"
    client, _ = counting_client([(200, {"text": "hi"})])
    parts = make_parts(tmp_path, 1)
    run_contender(
        CONTENDERS["whisper-1"], parts, "k", [], out, client, parts_mode="chunks"
    )
    with pytest.raises(StaleRawError, match="part-000"):
        load_verified_raws(CONTENDERS["whisper-1"], parts, "whole", out / "raw")


def test_native_elevenlabs_run_records_field_names_and_response_info_never_the_key(
    tmp_path: Path,
) -> None:
    key = "xi-secret-123"
    body = {"language_code": "eng", "text": "hi", "words": []}

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["xi-api-key"] == key
        return httpx.Response(
            200, json=body, headers={"request-id": "req_9", "character-cost": "300"}
        )

    out = tmp_path / "out"
    c = CONTENDERS["elevenlabs-scribe-v3-native"]
    parts = make_parts(tmp_path, 1)
    run_contender(
        c,
        parts,
        key,
        ["OPERF"],
        out,
        httpx.Client(transport=httpx.MockTransport(handler)),
        parts_mode="whole",
    )
    meta = json.loads((out / "raw" / "part-000.meta.json").read_text())
    assert meta["request_fields"] == [
        "diarize",
        "infer_speaker_names",
        "keyterms",
        "language_code",
        "model_id",
        "tag_audio_events",
        "timestamps_granularity",
    ]
    log = json.loads((out / "run.log").read_text().splitlines()[0])
    assert log["response"]["status"] == 200
    assert (
        log["response"]["headers"]["request-id"] == "req_9"
        and log["response"]["headers"]["character-cost"] == "300"
    )
    assert load_verified_raws(c, parts, "whole", out / "raw") == [
        body
    ]  # build recomputes the same sidecar
    for f in out.rglob("*"):
        if f.is_file():
            assert key not in f.read_text(), f


def test_defaults_contender_sidecar_lists_no_tag_audio_events_so_the_cache_tells_them_apart(
    tmp_path: Path,
) -> None:
    body = {"language_code": "eng", "text": "hi", "words": []}
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["body"] = request.content
        return httpx.Response(200, json=body)

    out = tmp_path / "out"
    c = CONTENDERS["elevenlabs-scribe-v3-native-defaults"]
    assert c.explicit_only is True and c.model == "scribe_v3"
    parts = make_parts(tmp_path, 1)
    run_contender(
        c,
        parts,
        "k",
        ["OPERF"],
        out,
        httpx.Client(transport=httpx.MockTransport(handler)),
        parts_mode="whole",
    )
    assert b"tag_audio_events" not in seen["body"]
    meta = json.loads((out / "raw" / "part-000.meta.json").read_text())
    assert meta["request_fields"] == [
        "diarize",
        "infer_speaker_names",
        "keyterms",
        "language_code",
        "model_id",
        "timestamps_granularity",
    ]
    assert load_verified_raws(c, parts, "whole", out / "raw") == [body]
    other = CONTENDERS[
        "elevenlabs-scribe-v3-native"
    ]  # same raw files, other request shape: stale
    with pytest.raises(StaleRawError):
        load_verified_raws(other, parts, "whole", out / "raw")


NATIVE_IDS = [
    "elevenlabs-scribe-v3-native",
    "elevenlabs-scribe-v2-native",
    "elevenlabs-scribe-v3-native-defaults",
]


def _native_failure_cases() -> list[tuple[str, Script]]:
    return [
        ("504", lambda n, r: httpx.Response(504, json={"detail": "gateway timeout"})),
        ("429", lambda n, r: httpx.Response(429, json={"detail": "busy"})),
        ("503", lambda n, r: httpx.Response(503, json={"detail": "busy"})),
        ("500", lambda n, r: httpx.Response(500, json={"detail": "boom"})),
        ("ReadTimeout", lambda n, r: (_ for _ in ()).throw(httpx.ReadTimeout("slow"))),
        (
            "ConnectError",
            lambda n, r: (_ for _ in ()).throw(httpx.ConnectError("down")),
        ),
        ("ReadError", lambda n, r: (_ for _ in ()).throw(httpx.ReadError("reset"))),
    ]


@pytest.mark.parametrize("cid", NATIVE_IDS)
@pytest.mark.parametrize(
    "label,script", _native_failure_cases(), ids=[c[0] for c in _native_failure_cases()]
)
def test_native_elevenlabs_failure_makes_one_attempt_and_never_chunks(
    tmp_path: Path, cid: str, label: str, script: Script
) -> None:
    client, calls = scripted_client(script)
    out = tmp_path / "out"
    sleeps = []
    with pytest.raises((ApiError, httpx.TransportError)):
        run_with_fallback(
            CONTENDERS[cid],
            make_parts(tmp_path, 1),
            make_parts(tmp_path, 12),
            "xi-secret-key",
            [],
            out,
            client,
            sleep=sleeps.append,
        )
    assert (
        len(calls) == 1
    )  # no retry, no chunk calls: a second paid call must never be sent
    assert sleeps == []
    log = (out / "run.log").read_text() if (out / "run.log").exists() else ""
    assert "fallback_to_chunks" not in log
    assert not (out / "summary.json").exists()
    assert "xi-secret-key" not in log


def test_native_elevenlabs_failure_keeps_the_error_body_and_logs_the_failure(
    tmp_path: Path,
) -> None:
    client, _ = counting_client([(504, {"detail": "gateway timeout"})])
    out = tmp_path / "out"
    with pytest.raises(ApiError):
        run_with_fallback(
            CONTENDERS["elevenlabs-scribe-v3-native"],
            make_parts(tmp_path, 1),
            make_parts(tmp_path, 12),
            "k",
            [],
            out,
            client,
            sleep=lambda s: None,
        )
    failure = json.loads((out / "raw" / "failure.json").read_text())
    assert failure["status"] == 504 and "gateway timeout" in failure["body"]
    records = [json.loads(line) for line in (out / "run.log").read_text().splitlines()]
    assert any(r.get("event") == "failed" and r.get("reason") == 504 for r in records)
    assert not list(
        (out / "raw").glob("part-*")
    )  # nothing that could be mistaken for a result


def test_native_elevenlabs_success_is_unchanged(tmp_path: Path) -> None:
    client, calls = counting_client([(200, {"words": [], "text": "hi"})])
    out = tmp_path / "out"
    raws = run_with_fallback(
        CONTENDERS["elevenlabs-scribe-v3-native"],
        make_parts(tmp_path, 1),
        make_parts(tmp_path, 12),
        "k",
        [],
        out,
        client,
        sleep=lambda s: None,
    )
    assert len(calls) == 1 and raws == [{"words": [], "text": "hi"}]
    summary = json.loads((out / "summary.json").read_text())
    assert summary["parts_mode"] == "whole" and summary["fallback"] is False


def test_non_elevenlabs_whole_file_contender_still_falls_back_on_504_and_timeout(
    tmp_path: Path,
) -> None:
    for exc in (None, httpx.ReadTimeout("slow")):

        def script(
            n: int, r: httpx.Request, exc: httpx.ReadTimeout | None = exc
        ) -> httpx.Response:
            if n == 1:
                if exc is None:
                    return httpx.Response(504, json={"err": "timeout"})
                raise exc
            return httpx.Response(200, json={"results": {}})

        client, calls = scripted_client(script)
        out = tmp_path / f"out-{type(exc).__name__}"
        run_with_fallback(
            CONTENDERS["deepgram-nova-3"],
            make_parts(tmp_path, 1),
            make_parts(tmp_path, 2),
            "k",
            [],
            out,
            client,
            sleep=lambda s: None,
        )
        assert len(calls) == 3
        assert json.loads((out / "summary.json").read_text())["fallback"] is True


def test_non_elevenlabs_contenders_keep_their_retries(tmp_path: Path) -> None:
    client, calls = counting_client([(503, {"err": "busy"}), (200, {"text": "hi"})])
    run_contender(
        CONTENDERS["whisper-1"],
        make_parts(tmp_path, 1),
        "k",
        [],
        tmp_path / "out",
        client,
        parts_mode="chunks",
        sleep=lambda s: None,
    )
    assert len(calls) == 2
