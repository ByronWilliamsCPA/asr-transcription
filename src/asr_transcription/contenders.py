"""The contenders and which API key each vendor needs."""

from __future__ import annotations

from dataclasses import dataclass

from .config import MAX_HINTS

DEFAULT_HINTS_FILE = "config/keyterms.txt"
BOOK_HINTS_FILE = "config/keyterms_book.txt"
BOOK_MAX_HINTS = 100  # Deepgram nova-3: at most 100 keyterms and 500 tokens in total

KEY_FOR_VENDOR = {
    "openai": "OPENAI_API_KEY",
    "deepgram": "DEEPGRAM_API_KEY",
    "openrouter": "OPENROUTER_API_KEY",
    "elevenlabs": "ELEVENLABS_API_KEY",
}


@dataclass(frozen=True)
class Contender:
    """One speech-to-text model setup to compare: the vendor, the API call, the model and its price."""

    id: str
    label: str
    vendor: str  # openai | deepgram | openrouter | elevenlabs
    api: str  # openai_transcriptions | deepgram_listen | openrouter_stt | openrouter_responses | elevenlabs_stt
    model: str
    mode: str  # chunks | whole
    price_per_min: float | None  # estimate in USD; None when unknown
    hints_file: str = DEFAULT_HINTS_FILE  # relative to the project root
    max_hints: int = MAX_HINTS
    # True: `run all` skips it, so a paid call needs its id typed (`build all` and `audit all` still cover it).
    explicit_only: bool = False
    # ElevenLabs native only: False leaves the `tag_audio_events` field out of the request, so the vendor default applies.
    tag_audio_events: bool = True

    @property
    def single_attempt(self) -> bool:
        """True when a call may already be billed once the request is sent, so it is never retried or chunked.

        #CRITICAL: the native ElevenLabs call is one paid whole-file request whose speaker labels only
        mean something over the whole file; a retry would bill it twice and chunking would restart the labels.
        #VERIFY: tests/test_runner.py::test_native_elevenlabs_failure_makes_one_attempt_and_never_chunks.
        """
        return self.api == "elevenlabs_stt"


_ALL = [
    Contender(
        "whisper-1",
        "OpenAI whisper-1",
        "openai",
        "openai_transcriptions",
        "whisper-1",
        "chunks",
        0.006,
    ),
    Contender(
        "gpt-transcribe",
        "OpenAI gpt-transcribe",
        "openai",
        "openai_transcriptions",
        "gpt-transcribe",
        "chunks",
        0.0045,
    ),
    Contender(
        "gpt-4o-transcribe-diarize",
        "OpenAI gpt-4o-transcribe-diarize",
        "openai",
        "openai_transcriptions",
        "gpt-4o-transcribe-diarize",
        "chunks",
        0.006,
    ),
    Contender(
        "deepgram-nova-3",
        "Deepgram Nova-3",
        "deepgram",
        "deepgram_listen",
        "nova-3",
        "whole",
        0.0056,
    ),
    # Gemini is billed per token, not per audio minute, and price_per_min is the only form the cost estimate
    # takes. 0.0194 is an empirical effective rate: reported cost 0.097 USD for 300 s of audio in the single
    # 2026-12-19 smoke run (0.097 / 5 min). Most of that cost is reasoning tokens, so it moves with the audio;
    # compare it with reported_cost_usd in summary.json, which stays the authoritative figure.
    Contender(
        "gemini-3-5-flash",
        "Google Gemini 3.5 Flash (via OpenRouter)",
        "openrouter",
        "openrouter_responses",
        "google/gemini-3.5-flash",
        "chunks",
        0.0194,
    ),
    Contender(
        "elevenlabs-scribe-v2",
        "ElevenLabs Scribe v2 (via OpenRouter)",
        "openrouter",
        "openrouter_stt",
        "elevenlabs/scribe-v2",
        "chunks",
        0.0037,
    ),
    # Same call as deepgram-nova-3; only the key terms differ (board-book list, up to 100 terms).
    Contender(
        "deepgram-nova-3-book",
        "Deepgram Nova-3 (board-book key terms)",
        "deepgram",
        "deepgram_listen",
        "nova-3",
        "whole",
        0.0056,
        BOOK_HINTS_FILE,
        BOOK_MAX_HINTS,
    ),
    # Native ElevenLabs Speech to Text: the whole file in one request (the OpenRouter route above needs 12 chunks).
    # List price 0.20 USD per hour for Scribe; keyterms add a surcharge (docs disagree: 20% or 0.05 USD per hour),
    # so the estimate is a floor. Experimental: id required for `run`, never part of `run all`.
    Contender(
        "elevenlabs-scribe-v3-native",
        "ElevenLabs Scribe v3 (native API)",
        "elevenlabs",
        "elevenlabs_stt",
        "scribe_v3",
        "whole",
        0.20 / 60,
        explicit_only=True,
    ),
    Contender(
        "elevenlabs-scribe-v2-native",
        "ElevenLabs Scribe v2 (native API)",
        "elevenlabs",
        "elevenlabs_stt",
        "scribe_v2",
        "whole",
        0.20 / 60,
        explicit_only=True,
    ),
    # Isolation experiment: identical to elevenlabs-scribe-v3-native except `tag_audio_events` is not sent
    # (the OpenRouter request never sent it either, and returned `[clears throat]` audio events).
    Contender(
        "elevenlabs-scribe-v3-native-defaults",
        "ElevenLabs Scribe v3 (native API, vendor-default audio events)",
        "elevenlabs",
        "elevenlabs_stt",
        "scribe_v3",
        "whole",
        0.20 / 60,
        explicit_only=True,
        tag_audio_events=False,
    ),
]

CONTENDERS: dict[str, Contender] = {c.id: c for c in _ALL}
