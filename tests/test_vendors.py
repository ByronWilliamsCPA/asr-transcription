from __future__ import annotations

import base64
import json
from typing import TYPE_CHECKING, Never

import httpx
import pytest

from asr_transcription.audio import Part
from asr_transcription.contenders import CONTENDERS
from asr_transcription.vendors import (
    LAST_RESPONSE_INFO,
    ApiError,
    call_deepgram,
    call_elevenlabs,
    call_openai,
    call_openrouter_responses,
    call_openrouter_stt,
    elevenlabs_field_names,
    with_retries,
)

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path


def client_for(handler: Callable[[httpx.Request], httpx.Response]) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


@pytest.fixture
def part(tmp_path: Path) -> Part:
    audio = tmp_path / "a.mp3"
    audio.write_bytes(b"ID3fake")
    return Part(0, 0.0, 10.0, audio)


def capture(
    seen: dict[str, object], response: httpx.Response
) -> Callable[[httpx.Request], httpx.Response]:
    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = request.url
        seen["headers"] = request.headers
        seen["body"] = request.read()
        return response

    return handler


def test_openai_whisper_request(part: Part) -> None:
    seen = {}
    raw = call_openai(
        client_for(capture(seen, httpx.Response(200, json={"text": "x"}))),
        "sk-test",
        CONTENDERS["whisper-1"],
        part,
        ["OPERF"],
    )
    assert str(seen["url"]) == "https://api.openai.com/v1/audio/transcriptions"
    assert seen["headers"]["authorization"] == "Bearer sk-test"
    assert seen["headers"]["content-type"].startswith("multipart/form-data")
    for needle in (
        b'name="model"',
        b"whisper-1",
        b"timestamp_granularities[]",
        b"verbose_json",
        b"OPERF",
    ):
        assert needle in seen["body"]
    assert raw == {"text": "x"}


def test_openai_gpt_transcribe_sends_keywords(part: Part) -> None:
    seen = {}
    call_openai(
        client_for(capture(seen, httpx.Response(200, json={"text": "x"}))),
        "sk-test",
        CONTENDERS["gpt-transcribe"],
        part,
        ["OPERF", "private equity"],
    )
    assert b'name="keywords[]"' in seen["body"] and b"private equity" in seen["body"]


def test_openai_diarize_requests_diarized_json_and_auto_chunking(part: Part) -> None:
    seen = {}
    call_openai(
        client_for(capture(seen, httpx.Response(200, json={"segments": []}))),
        "sk-test",
        CONTENDERS["gpt-4o-transcribe-diarize"],
        part,
        ["OPERF"],
    )
    assert b"diarized_json" in seen["body"] and b"chunking_strategy" in seen["body"]
    assert b"OPERF" not in seen["body"]  # the diarize model takes no prompt or keywords


def test_deepgram_request(part: Part) -> None:
    seen = {}
    call_deepgram(
        client_for(capture(seen, httpx.Response(200, json={"results": {}}))),
        "dg-test",
        CONTENDERS["deepgram-nova-3"],
        part,
        ["private equity", "OPERF"],
    )
    url = seen["url"]
    assert url.host == "api.deepgram.com" and url.path == "/v1/listen"
    assert url.params["model"] == "nova-3" and url.params["diarize"] == "true"
    assert url.params["utterances"] == "true" and url.params["paragraphs"] == "true"
    assert url.params.get_list("keyterm") == ["private equity", "OPERF"]
    assert seen["headers"]["authorization"] == "Token dg-test"
    assert seen["headers"]["content-type"] == "audio/mpeg"
    assert seen["body"] == b"ID3fake"


def test_openrouter_stt_request(part: Part) -> None:
    seen = {}
    call_openrouter_stt(
        client_for(capture(seen, httpx.Response(200, json={"text": "x"}))),
        "or-test",
        CONTENDERS["elevenlabs-scribe-v2"],
        part,
        ["OPERF"],
    )
    body = json.loads(seen["body"])
    assert str(seen["url"]) == "https://openrouter.ai/api/v1/audio/transcriptions"
    assert seen["headers"]["authorization"] == "Bearer or-test"
    assert body["model"] == "elevenlabs/scribe-v2" and body["diarize"] is True
    assert body["response_format"] == "verbose_json" and body["keyterms"] == ["OPERF"]
    assert body["input_audio"]["format"] == "mp3"
    assert base64.b64decode(body["input_audio"]["data"]) == b"ID3fake"


def test_openrouter_responses_request(part: Part) -> None:
    seen = {}
    call_openrouter_responses(
        client_for(capture(seen, httpx.Response(200, json={"output": []}))),
        "or-test",
        CONTENDERS["gemini-3-5-flash"],
        part,
        ["OPERF"],
    )
    body = json.loads(seen["body"])
    assert str(seen["url"]) == "https://openrouter.ai/api/v1/responses"
    assert body["model"] == "google/gemini-3.5-flash"
    content = body["input"][0]["content"]
    assert [item["type"] for item in content] == ["input_text", "input_audio"]
    assert "OPERF" in content[0]["text"]
    assert content[1]["input_audio"]["format"] == "mp3"


def test_http_errors_raise_api_error(part: Part) -> None:
    with pytest.raises(ApiError) as exc:
        call_openai(
            client_for(lambda r: httpx.Response(400, text="bad request")),
            "sk-test",
            CONTENDERS["whisper-1"],
            part,
            [],
        )
    assert exc.value.status_code == 400 and "bad request" in exc.value.body


def test_with_retries_retries_503_then_succeeds() -> None:
    calls, sleeps = [], []

    def flaky() -> dict[str, bool]:
        calls.append(1)
        if len(calls) < 3:
            raise ApiError(503, "busy")
        return {"ok": True}

    assert with_retries(flaky, sleep=sleeps.append) == {"ok": True}
    assert sleeps == [2, 8]


def test_with_retries_does_not_retry_400_or_504() -> None:
    for status in (400, 504):
        calls: list[int] = []

        def fail(status: int = status, calls: list[int] = calls) -> Never:
            calls.append(1)
            raise ApiError(status, "no")

        with pytest.raises(ApiError):
            with_retries(fail, sleep=lambda s: None)
        assert len(calls) == 1


def test_with_retries_retries_429() -> None:
    calls, sleeps = [], []

    def limited() -> dict[str, bool]:
        calls.append(1)
        if len(calls) == 1:
            raise ApiError(429, "slow down")
        return {"ok": True}

    assert with_retries(limited, sleep=sleeps.append) == {"ok": True}
    assert sleeps == [2]


def test_with_retries_exhausts_delays_then_reraises_the_api_error() -> None:
    calls, sleeps = [], []

    def always_busy() -> Never:
        calls.append(1)
        raise ApiError(503, "busy")

    with pytest.raises(ApiError) as exc:
        with_retries(always_busy, sleep=sleeps.append)
    assert exc.value.status_code == 503 and exc.value.body == "busy"
    assert sleeps == [2, 8, 30] and len(calls) == 4


def test_with_retries_retries_transport_errors() -> None:
    calls, sleeps = [], []

    def flaky() -> dict[str, bool]:
        calls.append(1)
        if len(calls) < 2:
            msg = "reset"
            raise httpx.ConnectError(msg)
        return {"ok": True}

    assert with_retries(flaky, sleep=sleeps.append) == {"ok": True}
    assert sleeps == [2]


def test_with_retries_does_not_retry_read_timeout() -> None:
    calls = []

    def slow() -> Never:
        calls.append(1)
        msg = "slow"
        raise httpx.ReadTimeout(msg)

    with pytest.raises(httpx.ReadTimeout):
        with_retries(slow, sleep=lambda s: None)
    assert len(calls) == 1


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(200, text="<html>gateway</html>"),
        httpx.Response(200, json=["not", "an", "object"]),
        httpx.Response(200, json={"error": {"message": "model overloaded"}}),
        httpx.Response(200, json={"status": "failed", "output": []}),
        httpx.Response(200, json={"status": "incomplete", "output": []}),
    ],
)
def test_error_shaped_200_bodies_raise_api_error(
    part: Part, response: httpx.Response
) -> None:
    with pytest.raises(ApiError):
        call_openrouter_responses(
            client_for(lambda r: response),
            "or-test",
            CONTENDERS["gemini-3-5-flash"],
            part,
            [],
        )


def test_normal_success_bodies_are_unchanged(part: Part) -> None:
    body = {"status": "completed", "output": [], "usage": {"cost": 0.01}}
    raw = call_openrouter_responses(
        client_for(lambda r: httpx.Response(200, json=body)),
        "or-test",
        CONTENDERS["gemini-3-5-flash"],
        part,
        [],
    )
    assert raw == body


@pytest.mark.parametrize(
    "make_response",
    [
        lambda text: httpx.Response(200, text=text),
        lambda text: httpx.Response(200, content=json.dumps([text]).encode()),
        lambda text: httpx.Response(502, text=text),
    ],
    ids=["non-json", "non-object-json", "http-error"],
)
def test_error_bodies_keep_a_key_that_straddles_the_old_cut_whole_for_redaction(
    make_response: Callable[[str], httpx.Response],
) -> None:
    from asr_transcription.env import redact
    from asr_transcription.vendors import _check

    key = "sk-test-FAKEKEY-0123456789"
    text = (
        "x" * 190 + key + "y" * 100
    )  # the key spans offsets 190-216, across the old 200 and 400 char cuts
    with pytest.raises(ApiError) as caught:
        _check(make_response(text))
    body = caught.value.body
    assert key in body  # kept whole here ...
    shown = redact(body, [key])[:300]
    assert (
        key[:5] not in shown and "[redacted]" in shown
    )  # ... so redaction sees all of it before the display cut
    assert len(body) <= 4096 + 100


def test_error_body_is_capped_at_4_kb() -> None:
    from asr_transcription.vendors import _check

    with pytest.raises(ApiError) as caught:
        _check(httpx.Response(200, text="z" * 50_000))
    assert 4000 <= len(caught.value.body) <= 4096 + 100


def _fields(body: bytes) -> list[tuple[str, str]]:
    """(name, value) of each non-file multipart field, in order."""
    import re

    out = []
    for chunk in body.split(b"--")[1:]:
        m = re.search(
            rb'name="([^"]+)"(?!; filename)\r\n\r\n(.*?)\r\n$', chunk, re.DOTALL
        )
        if m and b"filename=" not in chunk.split(b"\r\n\r\n")[0]:
            out.append((m.group(1).decode(), m.group(2).decode()))
    return out


def test_elevenlabs_request_is_one_multipart_post_with_the_documented_fields(
    part: Part,
) -> None:
    seen = {}
    raw = call_elevenlabs(
        client_for(capture(seen, httpx.Response(200, json={"text": "x", "words": []}))),
        "xi-test",
        CONTENDERS["elevenlabs-scribe-v3-native"],
        part,
        ["OPERF", "private equity"],
    )
    assert str(seen["url"]) == "https://api.elevenlabs.io/v1/speech-to-text"
    assert seen["headers"]["xi-api-key"] == "xi-test"
    assert "authorization" not in seen["headers"]
    assert seen["headers"]["content-type"].startswith("multipart/form-data")
    fields = _fields(seen["body"])
    assert dict(fields) | {"keyterms": ""} == {
        "model_id": "scribe_v3",
        "diarize": "true",
        "timestamps_granularity": "word",
        "tag_audio_events": "true",
        "language_code": "eng",
        "infer_speaker_names": "true",
        "keyterms": "",
    }
    assert [v for k, v in fields if k == "keyterms"] == [
        "OPERF",
        "private equity",
    ]  # one repeated field per term
    assert (
        b'name="file"; filename="a.mp3"' in seen["body"] and b"ID3fake" in seen["body"]
    )
    assert raw == {"text": "x", "words": []}


def test_elevenlabs_request_never_sends_the_fields_that_were_ruled_out(
    part: Part,
) -> None:
    seen = {}
    call_elevenlabs(
        client_for(capture(seen, httpx.Response(200, json={"words": []}))),
        "xi-test",
        CONTENDERS["elevenlabs-scribe-v2-native"],
        part,
        [],
    )
    names = {k for k, _ in _fields(seen["body"])}
    for banned in (
        "num_speakers",
        "temperature",
        "seed",
        "entity_redaction",
        "use_speaker_library",
        "webhook",
        "additional_formats",
        "keyterms",
    ):
        assert banned not in names
    assert dict(_fields(seen["body"]))["model_id"] == "scribe_v2"


def test_elevenlabs_keeps_only_allow_listed_response_headers(part: Part) -> None:
    LAST_RESPONSE_INFO.clear()
    response = httpx.Response(
        200,
        json={"words": []},
        headers={
            "request-id": "req_1",
            "character-cost": "300",
            "x-ratelimit-remaining": "7",
            "current-concurrent-requests": "1",
            "set-cookie": "session=abc",
            "x-secret": "no",
        },
    )
    call_elevenlabs(
        client_for(lambda r: response),
        "xi-test",
        CONTENDERS["elevenlabs-scribe-v3-native"],
        part,
        [],
    )
    info = LAST_RESPONSE_INFO["elevenlabs-scribe-v3-native"]
    assert info["status"] == 200
    assert info["headers"] == {
        "request-id": "req_1",
        "character-cost": "300",
        "x-ratelimit-remaining": "7",
        "current-concurrent-requests": "1",
        "content-length": "12",
        "content-type": "application/json",
    }


def test_elevenlabs_error_raises_api_error_without_the_key_in_the_message(
    part: Part,
) -> None:
    with pytest.raises(ApiError) as exc:
        call_elevenlabs(
            client_for(
                lambda r: httpx.Response(
                    422, json={"detail": {"status": "invalid_parameters"}}
                )
            ),
            "xi-test",
            CONTENDERS["elevenlabs-scribe-v3-native"],
            part,
            [],
        )
    assert exc.value.status_code == 422 and "invalid_parameters" in exc.value.body
    assert "xi-test" not in str(exc.value)


def test_elevenlabs_defaults_contender_omits_tag_audio_events_and_changes_nothing_else(
    part: Part,
) -> None:
    flagged, plain = {}, {}
    call_elevenlabs(
        client_for(capture(flagged, httpx.Response(200, json={"words": []}))),
        "xi-test",
        CONTENDERS["elevenlabs-scribe-v3-native"],
        part,
        ["OPERF"],
    )
    call_elevenlabs(
        client_for(capture(plain, httpx.Response(200, json={"words": []}))),
        "xi-test",
        CONTENDERS["elevenlabs-scribe-v3-native-defaults"],
        part,
        ["OPERF"],
    )
    with_flag, without_flag = (
        dict(_fields(flagged["body"])),
        dict(_fields(plain["body"])),
    )
    assert with_flag["tag_audio_events"] == "true"
    assert "tag_audio_events" not in without_flag
    assert without_flag == {
        k: v for k, v in with_flag.items() if k != "tag_audio_events"
    }
    assert without_flag["model_id"] == "scribe_v3"


def test_elevenlabs_field_names_follow_what_is_actually_sent() -> None:
    sent = elevenlabs_field_names(CONTENDERS["elevenlabs-scribe-v3-native"])
    assert "tag_audio_events" in sent
    defaults = elevenlabs_field_names(
        CONTENDERS["elevenlabs-scribe-v3-native-defaults"]
    )
    assert "tag_audio_events" not in defaults
    assert defaults == [n for n in sent if n != "tag_audio_events"]


def test_native_elevenlabs_read_timeout_covers_a_two_hour_file(part: Part) -> None:
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["timeout"] = request.extensions["timeout"]
        return httpx.Response(200, json={"text": "x", "words": []})

    # The client default is the short vendors.TIMEOUT; the native call must override its read timeout.
    call_elevenlabs(
        client_for(handler),
        "xi-test",
        CONTENDERS["elevenlabs-scribe-v3-native"],
        part,
        [],
    )
    assert seen["timeout"]["read"] >= 3600
    assert seen["timeout"]["connect"] <= 60
