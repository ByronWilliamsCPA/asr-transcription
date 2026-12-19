"""The six contenders and which API key each vendor needs."""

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
}


@dataclass(frozen=True)
class Contender:
    id: str
    label: str
    vendor: str  # openai | deepgram | openrouter
    api: str  # openai_transcriptions | deepgram_listen | openrouter_stt | openrouter_responses
    model: str
    mode: str  # chunks | whole
    price_per_min: float | None  # estimate in USD; None when unknown
    hints_file: str = DEFAULT_HINTS_FILE  # relative to the project root
    max_hints: int = MAX_HINTS


_ALL = [
    Contender("whisper-1", "OpenAI whisper-1", "openai", "openai_transcriptions", "whisper-1", "chunks", 0.006),
    Contender("gpt-transcribe", "OpenAI gpt-transcribe", "openai", "openai_transcriptions", "gpt-transcribe", "chunks", 0.0045),
    Contender("gpt-4o-transcribe-diarize", "OpenAI gpt-4o-transcribe-diarize", "openai", "openai_transcriptions", "gpt-4o-transcribe-diarize", "chunks", 0.006),
    Contender("deepgram-nova-3", "Deepgram Nova-3", "deepgram", "deepgram_listen", "nova-3", "whole", 0.0056),
    Contender("gemini-3-5-flash", "Google Gemini 3.5 Flash (via OpenRouter)", "openrouter", "openrouter_responses", "google/gemini-3.5-flash", "chunks", None),
    Contender("elevenlabs-scribe-v2", "ElevenLabs Scribe v2 (via OpenRouter)", "openrouter", "openrouter_stt", "elevenlabs/scribe-v2", "chunks", 0.0037),
    # Same call as deepgram-nova-3; only the key terms differ (board-book list, up to 100 terms).
    Contender("deepgram-nova-3-book", "Deepgram Nova-3 (board-book key terms)", "deepgram", "deepgram_listen", "nova-3", "whole", 0.0056,
              BOOK_HINTS_FILE, BOOK_MAX_HINTS),
]

CONTENDERS: dict[str, Contender] = {c.id: c for c in _ALL}
