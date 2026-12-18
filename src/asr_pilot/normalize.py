"""Turn each vendor's raw JSON into the common Transcript shape."""

from __future__ import annotations

import re

from .audio import Part
from .contenders import Contender
from .schema import Segment, Transcript

UNSTABLE_NOTE = (
    "Speaker labels restart in each audio chunk, so a label is not consistent "
    "across the whole recording."
)


def speaker_label(value) -> str | None:
    if value is None or value == "":
        return None
    if isinstance(value, int):
        return f"Speaker {value + 1}"
    text = str(value)
    m = re.fullmatch(r"(?:speaker[_ ]?)?(\d+)", text, re.IGNORECASE)
    if m:
        return f"Speaker {int(m.group(1)) + 1}"
    return f"Speaker {text}"


def _single(text: str, part: Part) -> list[Segment]:
    text = text.strip()
    return [Segment(part.start, part.end, None, text)] if text else []


def from_openai_verbose(raw: dict, part: Part) -> list[Segment]:
    segs = [
        Segment(part.start + s["start"], part.start + s["end"], None, s["text"].strip())
        for s in raw.get("segments", [])
        if s.get("text", "").strip()
    ]
    return segs or _single(raw.get("text", ""), part)


def from_openai_json(raw: dict, part: Part) -> list[Segment]:
    return _single(raw.get("text", ""), part)


def from_openai_diarized(raw: dict, part: Part) -> list[Segment]:
    segs = [
        Segment(part.start + s["start"], part.start + s["end"], speaker_label(s.get("speaker")), s["text"].strip())
        for s in raw.get("segments", [])
        if s.get("text", "").strip()
    ]
    return segs or _single(raw.get("text", ""), part)


def from_deepgram(raw: dict, part: Part) -> list[Segment]:
    results = raw.get("results", {})
    segs = [
        Segment(part.start + u["start"], part.start + u["end"], speaker_label(u.get("speaker")), u["transcript"].strip())
        for u in results.get("utterances", [])
        if u.get("transcript", "").strip()
    ]
    if segs:
        return segs
    channels = results.get("channels", [])
    text = channels[0]["alternatives"][0].get("transcript", "") if channels else ""
    return _single(text, part)


def _cue_text(word: str) -> str:
    return word.strip().strip("()[]").strip()


def from_openrouter_stt(raw: dict, part: Part) -> list[Segment]:
    segs = [
        Segment(part.start + s["start"], part.start + s["end"], speaker_label(s.get("speaker", s.get("speaker_label"))), s["text"].strip())
        for s in raw.get("segments", [])
        if s.get("text", "").strip()
    ]
    if not segs:
        segs = _single(raw.get("text", ""), part)
    for w in raw.get("words", []):
        if w.get("type") == "audio_event" and _cue_text(w.get("word", "")):
            segs.append(Segment(part.start + w["start"], part.start + w["end"], None, _cue_text(w["word"]), "cue"))
    return segs


def extract_response_text(raw: dict) -> str:
    """Join output_text items from an OpenRouter Responses API reply."""
    # #ASSUME: reply shape output[].content[] with type "output_text". #VERIFY: Task 8 smoke test.
    chunks = []
    for item in raw.get("output", []):
        for content in item.get("content", []) or []:
            if content.get("type") == "output_text" and content.get("text"):
                chunks.append(content["text"])
    return "\n".join(chunks)


_STAMP = re.compile(r"^\s*\[(\d{1,2}):(\d{2})(?::(\d{2}))?\]\s*(.*)$")
_CUE = re.compile(r"\[(.+?)\]")
_SPEAKER = re.compile(r"^([^:\[\]]{1,40}):\s+(.*)$")


def from_gemini_text(text: str, part: Part) -> list[Segment]:
    entries: list[list] = []  # [start_seconds, speaker, text, kind]
    for line in text.splitlines():
        m = _STAMP.match(line)
        if not m:
            if entries and line.strip():
                entries[-1][2] += " " + line.strip()
            continue
        g1, g2, g3, rest = int(m.group(1)), int(m.group(2)), m.group(3), m.group(4).strip()
        seconds = g1 * 3600 + g2 * 60 + int(g3) if g3 is not None else g1 * 60 + g2
        cue = _CUE.fullmatch(rest)
        if cue:
            entries.append([part.start + seconds, None, cue.group(1).strip(), "cue"])
            continue
        sp = _SPEAKER.match(rest)
        entries.append([part.start + seconds, sp.group(1).strip() if sp else None,
                        sp.group(2).strip() if sp else rest, "speech"])
    segs = []
    for i, (start, speaker, body, kind) in enumerate(entries):
        end = entries[i + 1][0] if i + 1 < len(entries) else part.end
        segs.append(Segment(start, min(max(end, start), max(part.end, start)), speaker, body, kind))
    return segs


def from_gemini_raw(raw: dict, part: Part) -> list[Segment]:
    return from_gemini_text(extract_response_text(raw), part)


PARSERS = {
    "whisper-1": from_openai_verbose,
    "gpt-transcribe": from_openai_json,
    "gpt-4o-transcribe-diarize": from_openai_diarized,
    "deepgram-nova-3": from_deepgram,
    "elevenlabs-scribe-v2": from_openrouter_stt,
    "gemini-3-5-flash": from_gemini_raw,
}


def normalize(contender: Contender, parts_raws: list[tuple[Part, dict]]) -> Transcript:
    parser = PARSERS[contender.id]
    segments: list[Segment] = []
    for part, raw in sorted(parts_raws, key=lambda pr: pr[0].index):
        segments.extend(parser(raw, part))
    segments.sort(key=lambda s: s.start)
    notes: list[str] = []
    has_speakers = any(s.speaker for s in segments)
    if has_speakers and len(parts_raws) > 1:
        notes.append(UNSTABLE_NOTE)
    return Transcript(contender.id, segments, notes)
