"""HTTP calls to each transcription API. One function per API shape."""

from __future__ import annotations

import base64
import time
from typing import TYPE_CHECKING

import httpx

if TYPE_CHECKING:
    from collections.abc import Callable

    from .audio import Part
    from .contenders import Contender
    from .schema import JSON

OPENAI_URL = "https://api.openai.com/v1/audio/transcriptions"
DEEPGRAM_URL = "https://api.deepgram.com/v1/listen"
OPENROUTER_STT_URL = "https://openrouter.ai/api/v1/audio/transcriptions"
OPENROUTER_RESPONSES_URL = "https://openrouter.ai/api/v1/responses"
ELEVENLABS_URL = "https://api.elevenlabs.io/v1/speech-to-text"
TIMEOUT = httpx.Timeout(1500.0, connect=30.0)
# Native ElevenLabs: a 2-hour file is processed before the answer comes back, so the read timeout must outlast it.
# #ASSUME: one hour is longer than the vendor takes for 2 h of audio. #VERIFY: wall time in run.log after the full run.
ELEVENLABS_TIMEOUT = httpx.Timeout(3600.0, connect=30.0)
RETRYABLE = {429, 500, 502, 503}

GEMINI_PROMPT = """You are producing an accessible, verbatim transcript of a public meeting recording.
Rules:
- Transcribe every spoken word faithfully. Do not summarize or paraphrase.
- Start every speaker turn on a new line as: [MM:SS] Speaker Name: text
- Use the speaker's real name or role (for example "Chair Smith") when it is said aloud; otherwise use "Speaker 1", "Speaker 2" and keep the numbering consistent.
- MM:SS is the time from the start of THIS audio clip.
- Put significant non-speech sounds on their own line as: [MM:SS] [applause] (also laughter, gavel, silence, inaudible).
- Output only the transcript lines and nothing else.
Names and terms that may appear: {HINTS}"""


# Whole error bodies are kept (capped here) and only cut for display, after key redaction, by the
# caller; cutting first could leave a prefix of a key that straddles the cut.
BODY_CAP = 4096


class ApiError(RuntimeError):
    """A vendor call that failed: an HTTP error or a body that cannot be used.

    The message is only "HTTP <status>"; the vendor's text stays on `body`, which callers must redact
    before showing.

    Args:
        status_code (int): The HTTP status code of the response.
        body (str): The response text, cut to BODY_CAP characters, or a description of the bad body.
    """

    def __init__(self, status_code: int, body: str) -> None:
        super().__init__(f"HTTP {status_code}")
        self.status_code = status_code
        self.body = body


def _check(response: httpx.Response) -> JSON:
    """Return the JSON object body, or raise ApiError for HTTP errors and error-shaped 200 bodies.

    Args:
        response (httpx.Response): The vendor's response.

    Returns:
        JSON: The decoded body.

    Raises:
        ApiError: If the status is 400 or above, the body is not JSON or not an object, or it is an
            error-shaped body (a top-level "error" object, or a status of "failed" or "incomplete").
    """
    if response.status_code >= 400:
        raise ApiError(response.status_code, response.text[:BODY_CAP])
    try:
        body = response.json()
    except ValueError:
        raise ApiError(
            response.status_code, f"non-JSON response body: {response.text[:BODY_CAP]}"
        ) from None
    if not isinstance(body, dict):
        raise ApiError(
            response.status_code,
            f"response body is not a JSON object: {response.text[:BODY_CAP]}",
        )
    # A failed generation can arrive as HTTP 200 with a top-level "error" object or a Responses API
    # "status" of failed/incomplete. Real OpenAI and Deepgram success bodies carry neither (live smoke run).
    # OpenRouter calls were first refused with HTTP 402 (account balance) until credit was added; after that
    # both OpenRouter contenders completed the full run through this check (REPORT.md), so their success
    # bodies carry neither either.
    if isinstance(body.get("error"), dict) or body.get("status") in {
        "failed",
        "incomplete",
    }:
        raise ApiError(
            response.status_code,
            f"error-shaped response body: {response.text[:BODY_CAP]}",
        )
    return body


def _b64(part: Part) -> str:
    """Base64-encode a part's audio file.

    Args:
        part (Part): The part to read.

    Returns:
        str: The file bytes as base64 text.
    """
    return base64.b64encode(part.path.read_bytes()).decode()


def openai_form(c: Contender, hints: list[str]) -> JSON:
    """Build the form fields of an OpenAI transcription request for the contender's model.

    Args:
        c (Contender): The contender; its model picks the response format and how hints are sent.
        hints (list[str]): The hint terms; sent as a prompt (whisper-1) or keywords (gpt-transcribe).

    Returns:
        JSON: The form fields.

    Raises:
        ValueError: If the model is not one of the three OpenAI models this project uses.
    """
    # Verified in a smoke run during the study: OpenAI accepts "keywords[]" and "timestamp_granularities[]".
    # gpt-transcribe supports response_format "json" only, so it returns text without timestamps.
    data: JSON = {"model": c.model}
    if c.model == "whisper-1":
        data.update(
            {
                "response_format": "verbose_json",
                "timestamp_granularities[]": "segment",
                "language": "en",
            }
        )
        if hints:
            data["prompt"] = "Names and terms: " + ", ".join(hints) + "."
    elif c.model == "gpt-transcribe":
        data["response_format"] = "json"
        if hints:
            data["keywords[]"] = hints
    elif c.model == "gpt-4o-transcribe-diarize":
        # Verified in a smoke run during the study: diarized_json plus chunking_strategy=auto is accepted.
        data.update({"response_format": "diarized_json", "chunking_strategy": "auto"})
    else:
        msg = f"unknown OpenAI model {c.model}"
        raise ValueError(msg)
    return data


def call_openai(
    client: httpx.Client, key: str, c: Contender, part: Part, hints: list[str]
) -> JSON:
    """Send a part to the OpenAI transcription endpoint as a multipart upload.

    Args:
        client (httpx.Client): The HTTP client to post with.
        key (str): The vendor API key.
        c (Contender): The contender to call.
        part (Part): The audio part to send.
        hints (list[str]): The hint terms to send.

    Returns:
        JSON: The decoded response body. A failed call or an unusable body raises the ApiError
            from `_check`.
    """
    with part.path.open("rb") as fh:
        response = client.post(
            OPENAI_URL,
            headers={"Authorization": f"Bearer {key}"},
            data=openai_form(c, hints),
            files={"file": (part.path.name, fh, "audio/mpeg")},
        )
    return _check(response)


# httpx types a params list as list[tuple[str, PrimitiveData]]; list is invariant, so match it exactly.
QueryItem = tuple[str, str | int | float | bool | None]


def deepgram_params(hints: list[str]) -> list[QueryItem]:
    """Build the query parameters of a Deepgram Nova-3 request.

    Args:
        hints (list[str]): The hint terms; each becomes one repeated "keyterm" parameter.

    Returns:
        list[QueryItem]: The fixed model and formatting flags, then the key terms.
    """
    # Verified in a smoke run during the study: Nova-3 accepts repeated "keyterm" params and these flags.
    params: list[QueryItem] = [
        ("model", "nova-3"),
        ("smart_format", "true"),
        ("punctuate", "true"),
        ("diarize", "true"),
        ("utterances", "true"),
        ("paragraphs", "true"),
        ("language", "en"),
    ]
    return params + [("keyterm", h) for h in hints]


def call_deepgram(
    client: httpx.Client, key: str, c: Contender, part: Part, hints: list[str]
) -> JSON:
    """Send a part to Deepgram's listen endpoint as the raw request body.

    Args:
        client (httpx.Client): The HTTP client to post with.
        key (str): The vendor API key.
        c (Contender): The contender to call.
        part (Part): The audio part to send.
        hints (list[str]): The hint terms to send.

    Returns:
        JSON: The decoded response body. A failed call or an unusable body raises the ApiError
            from `_check`.
    """
    # Verified in a full run during the study (2026-12-17): the whole 7224 s file (43.3 MB) was accepted in one
    # request and answered in 17 s with no 504, so summary.json shows fallback false. The chunk fallback in
    # runner.py stays as a safety net for other files.
    response = client.post(
        DEEPGRAM_URL,
        params=deepgram_params(hints),
        headers={"Authorization": f"Token {key}", "Content-Type": "audio/mpeg"},
        content=part.path.read_bytes(),
    )
    return _check(response)


def call_openrouter_stt(
    client: httpx.Client, key: str, c: Contender, part: Part, hints: list[str]
) -> JSON:
    """Send a part, base64-encoded, to OpenRouter's speech-to-text endpoint with diarization on.

    Args:
        client (httpx.Client): The HTTP client to post with.
        key (str): The vendor API key.
        c (Contender): The contender to call.
        part (Part): The audio part to send.
        hints (list[str]): The hint terms to send.

    Returns:
        JSON: The decoded response body. A failed call or an unusable body raises the ApiError
            from `_check`.
    """
    # The OpenRouter API reference (checked 2026-12-17) confirms these JSON field names:
    # input_audio{data,format}, diarize (needs verbose_json), keyterms, timestamp_granularities.
    # There is no "diarization" field in the reference schema.
    # Every OpenRouter call was first refused with HTTP 402 (account balance negative) before any request
    # was processed, so it said nothing about these fields. After credit was added a live request with them
    # was accepted and the ElevenLabs Scribe v2 contender ran on the full recording (REPORT.md).
    body: JSON = {
        "model": c.model,
        "language": "en",
        "response_format": "verbose_json",
        "diarize": True,
        "timestamp_granularities": ["segment", "word"],
        "input_audio": {"data": _b64(part), "format": "mp3"},
    }
    if hints:
        body["keyterms"] = hints
    response = client.post(
        OPENROUTER_STT_URL, headers={"Authorization": f"Bearer {key}"}, json=body
    )
    return _check(response)


def call_openrouter_responses(
    client: httpx.Client, key: str, c: Contender, part: Part, hints: list[str]
) -> JSON:
    """Send a part and the transcription prompt to OpenRouter's Responses API.

    The hints are inserted into GEMINI_PROMPT; the audio goes as a base64 `input_audio` item.

    Args:
        client (httpx.Client): The HTTP client to post with.
        key (str): The vendor API key.
        c (Contender): The contender to call.
        part (Part): The audio part to send.
        hints (list[str]): The hint terms to send.

    Returns:
        JSON: The decoded response body. A failed call or an unusable body raises the ApiError
            from `_check`.
    """
    # The OpenRouter audio docs (checked 2026-12-17) show type "input_audio" with input_audio{data,format}
    # for the Responses API, "mp3" for MP3. The first calls were refused with HTTP 402 (account balance),
    # which said nothing about the request shape; after credit was added Gemini accepted this request with
    # an input_text item and ran on the full recording (REPORT.md).
    prompt = GEMINI_PROMPT.replace("{HINTS}", ", ".join(hints) if hints else "none")
    body = {
        "model": c.model,
        "input": [
            {
                "role": "user",
                "content": [
                    {"type": "input_text", "text": prompt},
                    {
                        "type": "input_audio",
                        "input_audio": {"data": _b64(part), "format": "mp3"},
                    },
                ],
            }
        ],
    }
    response = client.post(
        OPENROUTER_RESPONSES_URL, headers={"Authorization": f"Bearer {key}"}, json=body
    )
    return _check(response)


ELEVENLABS_FIXED_FIELDS: dict[str, str] = {
    "diarize": "true",
    "timestamps_granularity": "word",
    "tag_audio_events": "true",
    "language_code": "eng",  # ISO-639-3; the docs accept ISO-639-1 or ISO-639-3
    "infer_speaker_names": "true",  # experiment: the docs allow it with diarize, free "for now"
}
# Response headers worth keeping in the run log: a header is kept when its name contains one of these words
# (request id, cost, limit, concurrency, credits, quota, usage, plus length, type and date). An allow-list by
# name, so cookies and anything else that could carry a credential or account detail are never written.
ELEVENLABS_LOGGED_WORDS = (
    "request-id",
    "cost",
    "limit",
    "concurren",
    "credit",
    "quota",
    "usage",
    "retry-after",
    "content-length",
    "content-type",
    "date",
)
LAST_RESPONSE_INFO: dict[
    str, JSON
] = {}  # contender id -> {"status", "headers"} of its latest call


def _elevenlabs_fixed_fields(c: Contender) -> dict[str, str]:
    """The fixed fields this contender sends: `tag_audio_events` is dropped when the contender leaves it at the default.

    Args:
        c (Contender): The contender.

    Returns:
        dict[str, str]: The fixed multipart fields.
    """
    return {
        k: v
        for k, v in ELEVENLABS_FIXED_FIELDS.items()
        if c.tag_audio_events or k != "tag_audio_events"
    }


def elevenlabs_field_names(c: Contender) -> list[str]:
    """The multipart field names a request can carry (names only), recorded in the sidecar.

    "keyterms" is listed although it is left out when the hints file has no terms: the sidecar describes the
    request shape, and `build` does not load the hints for a contender that uses the default file.

    Args:
        c (Contender): The contender.

    Returns:
        list[str]: The sorted field names.
    """
    return sorted(["model_id", *_elevenlabs_fixed_fields(c), "keyterms"])


def elevenlabs_form(c: Contender, hints: list[str]) -> JSON:
    """Build the multipart form fields of a native ElevenLabs request.

    Args:
        c (Contender): The contender; sets the model and whether audio events are tagged.
        hints (list[str]): The hint terms; a list value becomes one repeated "keyterms" field per term.

    Returns:
        JSON: The form fields.
    """
    # Deliberately NOT sent: num_speakers, temperature, seed, entity_redaction, use_speaker_library, webhook,
    # additional_formats. A list value becomes one repeated "keyterms" multipart field per term.
    data: JSON = {"model_id": c.model, **_elevenlabs_fixed_fields(c)}
    if hints:
        data["keyterms"] = hints
    return data


def call_elevenlabs(
    client: httpx.Client, key: str, c: Contender, part: Part, hints: list[str]
) -> JSON:
    """Send a part to the native ElevenLabs Speech to Text endpoint as one multipart upload.

    The status and allow-listed response headers are stored in LAST_RESPONSE_INFO under the
    contender id, even when the call then fails.

    Args:
        client (httpx.Client): The HTTP client to post with.
        key (str): The vendor API key.
        c (Contender): The contender to call.
        part (Part): The audio part to send.
        hints (list[str]): The hint terms to send.

    Returns:
        JSON: The decoded response body. A failed call or an unusable body raises the ApiError
            from `_check`.
    """
    # Native Speech to Text takes the whole file in one request (limit 5 GB / 15 h per the docs).
    # #ASSUME: the request fields above are accepted together. #VERIFY: run a native smoke call
    # (`run <elevenlabs contender id> --smoke`) and confirm the vendor accepts the request.
    with part.path.open("rb") as fh:
        response = client.post(
            ELEVENLABS_URL,
            headers={"xi-api-key": key},
            data=elevenlabs_form(c, hints),
            files={"file": (part.path.name, fh, "audio/mpeg")},
            timeout=ELEVENLABS_TIMEOUT,
        )
    LAST_RESPONSE_INFO[c.id] = {
        "status": response.status_code,
        "headers": {
            n: v
            for n, v in response.headers.items()
            if any(w in n.lower() for w in ELEVENLABS_LOGGED_WORDS)
        },
    }
    return _check(response)


CALLERS: dict[str, Callable[..., JSON]] = {
    "openai_transcriptions": call_openai,
    "deepgram_listen": call_deepgram,
    "openrouter_stt": call_openrouter_stt,
    "openrouter_responses": call_openrouter_responses,
    "elevenlabs_stt": call_elevenlabs,
}


def with_retries(
    fn: Callable[[], JSON],
    sleep: Callable[[float], None] = time.sleep,
    delays: tuple[float, ...] = (2, 8, 30),
) -> JSON:
    """Call `fn`, retrying after a pause on a retryable HTTP status or a transport error.

    A read timeout is never retried. The last attempt's error is raised as it is.

    Args:
        fn (Callable[[], JSON]): The call to make.
        sleep (Callable[[float], None]): The pause function, replaceable in tests.
        delays (tuple[float, ...]): The pause in seconds before each retry; its length sets the
            number of retries.

    Returns:
        JSON: The result of the first successful call.

    Raises:
        ApiError: If the status is not in RETRYABLE, or the retries are used up.
        httpx.ReadTimeout: On any read timeout.
        httpx.TransportError: If the retries are used up.
        AssertionError: If the loop ends without a result, which cannot happen.
    """
    for attempt in range(len(delays) + 1):
        try:
            return fn()
        except ApiError as exc:
            if exc.status_code not in RETRYABLE or attempt == len(delays):
                raise
        except httpx.ReadTimeout:
            raise  # a 25-minute wait must not be repeated blindly
        except httpx.TransportError:
            if attempt == len(delays):
                raise
        sleep(delays[attempt])
    msg = "unreachable"
    raise AssertionError(msg)
