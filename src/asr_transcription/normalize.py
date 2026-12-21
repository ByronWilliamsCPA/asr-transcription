"""Turn each vendor's raw JSON into the common Transcript shape."""

from __future__ import annotations

import math
import re
import string
from collections import Counter
from typing import TYPE_CHECKING, Any, cast

from .schema import JSON, Segment, Transcript

if TYPE_CHECKING:
    from .audio import Part
    from .contenders import Contender

UNSTABLE_NOTE = (
    "Speaker labels restart in each audio chunk, so a label is not consistent "
    "across the whole recording."
)

NO_TIMESTAMPS_NOTE = (
    "For some or all parts the vendor returned no timestamps; those parts are shown as one block "
    "stamped with the part start time."
)

# ElevenLabs word-level segmentation (see from_openrouter_stt): a speech run ends at a speaker change, at a
# silence of at least SPEECH_GAP_BREAK_SECONDS between words (SPEECH_GAP_EPSILON absorbs float noise in the
# comparison), or before it would pass SPEECH_MAX_SEGMENT_SECONDS from its first word.
SPEECH_GAP_BREAK_SECONDS = 2.0
SPEECH_MAX_SEGMENT_SECONDS = 60.0
SPEECH_GAP_EPSILON = 1e-6

ELEVENLABS_NO_WORDS_NOTE = (
    "ElevenLabs returned no per-word data for some or all parts; those parts use the vendor's own segments, "
    "which carry no speaker changes and can span the whole part."
)


def _json_list(value: object) -> list[object]:
    """View a decoded JSON value as a list.

    Args:
        value (object): A decoded JSON value.

    Returns:
        list[object]: The value itself if it is a list, otherwise an empty list.
    """
    return cast("list[object]", value) if isinstance(value, list) else []


def _json_dict(value: object) -> JSON | None:
    """View a decoded JSON value as an object.

    Args:
        value (object): A decoded JSON value.

    Returns:
        JSON | None: The value itself if it is a dict, otherwise None.
    """
    return cast("JSON", value) if isinstance(value, dict) else None


def speaker_label(value: object) -> str | None:
    """Turn a vendor speaker id into the label shown on the page.

    Args:
        value (object): An int, a numeric string such as "0" or "speaker_0", a letter, or None.

    Returns:
        str | None: "Speaker <n + 1>" for a number, "Speaker <text>" for other text, and None for
            None or an empty string.
    """
    # Verified in a smoke run during the study: Deepgram ids are zero-based ints (0, 1, 2 seen), shown as id + 1;
    # gpt-4o-transcribe-diarize uses letters (A to D seen), shown as "Speaker A".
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
    """Wrap text as one untimed segment that spans the part.

    Args:
        text (str): The text; surrounding whitespace is removed.
        part (Part): The part the text belongs to.

    Returns:
        list[Segment]: One untimed segment, or an empty list when the text is blank.
    """
    text = text.strip()
    return [Segment(part.start, part.end, None, text, timed=False)] if text else []


def _untimed(text: str, part: Part, notes: list[str] | None) -> list[Segment]:
    """One block for the whole part because the vendor gave no timing; note it once per transcript.

    Args:
        text (str): The part's text.
        part (Part): The part the text belongs to.
        notes (list[str] | None): Receives NO_TIMESTAMPS_NOTE once, if there is text; None to skip it.

    Returns:
        list[Segment]: One untimed segment, or an empty list when the text is blank.
    """
    segs = _single(text, part)
    if segs and notes is not None and NO_TIMESTAMPS_NOTE not in notes:
        notes.append(NO_TIMESTAMPS_NOTE)
    return segs


def from_openai_verbose(
    raw: JSON, part: Part, notes: list[str] | None = None
) -> list[Segment]:
    """Parse a whisper-1 verbose_json response.

    Uses the response's timed segments, or the whole text as one untimed block when it has none.

    Args:
        raw (JSON): The decoded vendor response for one part.
        part (Part): The part that was sent; its start time is added to chunk-relative times.
        notes (list[str] | None): Collects explanatory notes for the transcript; None to skip them.

    Returns:
        list[Segment]: The part's segments in vendor order.
    """
    # Verified in a smoke run during the study: whisper-1 segment times start near 0 within the clip, so they are
    # chunk-relative and part.start is added.
    segs = [
        Segment(part.start + s["start"], part.start + s["end"], None, s["text"].strip())
        for s in raw.get("segments", [])
        if s.get("text", "").strip()
    ]
    return segs or _untimed(raw.get("text", ""), part, notes)


def from_openai_json(
    raw: JSON, part: Part, notes: list[str] | None = None
) -> list[Segment]:
    """Parse a gpt-transcribe response, which carries text and no timing.

    Args:
        raw (JSON): The decoded vendor response for one part.
        part (Part): The part that was sent; its start time is added to chunk-relative times.
        notes (list[str] | None): Collects explanatory notes for the transcript; None to skip them.

    Returns:
        list[Segment]: The part's segments in vendor order.
    """
    # Verified in a smoke run during the study: gpt-transcribe returns text, languages and usage only, no timing.
    return _untimed(raw.get("text", ""), part, notes)


def from_openai_diarized(
    raw: JSON, part: Part, notes: list[str] | None = None
) -> list[Segment]:
    """Parse a gpt-4o-transcribe-diarize response: timed segments with speaker letters.

    Falls back to the whole text as one untimed block when there are no segments.

    Args:
        raw (JSON): The decoded vendor response for one part.
        part (Part): The part that was sent; its start time is added to chunk-relative times.
        notes (list[str] | None): Collects explanatory notes for the transcript; None to skip them.

    Returns:
        list[Segment]: The part's segments in vendor order.
    """
    # Verified in a smoke run during the study: times are chunk-relative and speakers are letters.
    segs = [
        Segment(
            part.start + s["start"],
            part.start + s["end"],
            speaker_label(s.get("speaker")),
            s["text"].strip(),
        )
        for s in raw.get("segments", [])
        if s.get("text", "").strip()
    ]
    return segs or _untimed(raw.get("text", ""), part, notes)


def from_deepgram(
    raw: JSON, part: Part, notes: list[str] | None = None
) -> list[Segment]:
    """Parse a Deepgram response into one segment per utterance, with zero-based speaker ids.

    Falls back to the first channel's transcript as one untimed block when there are no utterances.

    Args:
        raw (JSON): The decoded vendor response for one part.
        part (Part): The part that was sent; its start time is added to chunk-relative times.
        notes (list[str] | None): Collects explanatory notes for the transcript; None to skip them.

    Returns:
        list[Segment]: The part's segments in vendor order.
    """
    # Verified in a smoke run during the study: utterance times are chunk-relative and speaker ids zero-based.
    # The last utterance end can overshoot the audio by about 2 s (301.99 against 300.06 in the smoke clip).
    results = raw.get("results", {})
    segs = [
        Segment(
            part.start + u["start"],
            part.start + u["end"],
            speaker_label(u.get("speaker")),
            u["transcript"].strip(),
        )
        for u in results.get("utterances", [])
        if u.get("transcript", "").strip()
    ]
    if segs:
        return segs
    channels = results.get("channels", [])
    text = channels[0]["alternatives"][0].get("transcript", "") if channels else ""
    return _untimed(text, part, notes)


def _cue_text(word: str) -> str:
    """The text of a sound cue: the word without whitespace or surrounding round and square brackets.

    Args:
        word (str): A word or bracketed token such as "[clears throat]".

    Returns:
        str: The cleaned text, for example "clears throat".
    """
    return word.strip().strip("()[]").strip()


_KEY_EDGE_CHARS = string.whitespace + ".,!?;:"


def _cue_key(cue: str) -> str:
    """The matching key of a cue text: case-folded, inner whitespace collapsed, edge punctuation removed.

    Only the key is normalized; the emitted cue segment keeps the vendor's text. The counter of cue words and
    the token stripper both compare through this one function, so they cannot disagree about a match.

    Args:
        cue (str): The cue text.

    Returns:
        str: The matching key.
    """
    return " ".join(cue.split()).casefold().strip(_KEY_EDGE_CHARS)


_EVENT_TOKEN = re.compile(r"\[[^\[\]]*\]")
_WHOLE_EVENT_TOKEN = re.compile(r"\[[^\[\]]+\]")
_MAX_BRACKET_DEPTH = 8  # each pass removes the innermost tokens, so this bounds the nesting that is undone


def _strip_event_tokens(text: str) -> str:
    """Remove every bracketed event token (nested ones too) and collapse whitespace.

    Args:
        text (str): The text to clean.

    Returns:
        str: The text without bracket tokens, nested up to _MAX_BRACKET_DEPTH deep.
    """
    for _ in range(_MAX_BRACKET_DEPTH):
        stripped = _EVENT_TOKEN.sub(" ", text)
        if stripped == text:
            break
        text = stripped
    return " ".join(text.split())


def _scribe_number(value: object) -> bool:
    """A real, finite int or float; bool, NaN, inf and an int too large for a float are all rejected.

    Args:
        value (object): The value to test.

    Returns:
        bool: True for a finite int or float.
    """
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:  # an int such as 10**400 cannot be converted to a float
        return False


def _strip_matching_event_tokens(text: str, cues: Counter[str]) -> str:
    """Fallback text: drop a bracket token only when a cue segment is emitted for it, else keep it verbatim.

    A token is dropped when the matching key of its inner text (_cue_key) equals the key of a not-yet-used cue
    in `cues` (consumed as tokens are stripped, so a token repeated more often than its cue stays once per
    unmatched copy).
    Text with nothing dropped is returned exactly as the vendor wrote it, apart from the outer strip.

    Args:
        text (str): The vendor text.
        cues (Counter[str]): How many cue segments are emitted per matching key; decremented as tokens
            are dropped.

    Returns:
        str: The text with matched tokens removed and whitespace collapsed, or the stripped original
            when nothing was dropped.
    """
    dropped = False

    def drop(m: re.Match[str]) -> str:
        """Replace one matched bracket token with a space when a cue segment covers it.

        Args:
            m (re.Match[str]): The bracket token match.

        Returns:
            str: A space if the token is dropped, otherwise the token unchanged.
        """
        nonlocal dropped
        inner = _cue_text(m.group(0))
        key = _cue_key(inner)
        if inner and cues[key] > 0:
            cues[key] -= 1
            dropped = True
            return " "
        return m.group(0)

    out = _EVENT_TOKEN.sub(drop, text)
    return " ".join(out.split()) if dropped else text.strip()


def _scribe_speaker(word: JSON) -> str | None:
    """The display speaker of an ElevenLabs word, the one place both representations are normalized.

    Source order: the int `speaker`, else the "speaker_<n>" `speaker_label`; speaker_label() turns both
    into the same "Speaker <n + 1>", so 0 and "speaker_0" are the same speaker. None means no speaker info.

    Args:
        word (JSON): One ElevenLabs word or segment.

    Returns:
        str | None: The speaker label, or None when there is no usable speaker.
    """
    # A bool is an int in Python, so speaker=True would render as "Speaker 2"; it is not speaker info.
    for key in ("speaker", "speaker_label"):
        value = word.get(key)
        if value is not None and not isinstance(value, bool):
            return speaker_label(value)
    return None


def _scribe_is_cue(word: JSON, text: str) -> bool:
    """Whether an ElevenLabs word is a sound cue rather than speech.

    Args:
        word (JSON): The word.
        text (str): Its stripped text.

    Returns:
        bool: True for an `audio_event` word or text that is wholly one bracket token.
    """
    return word.get("type") == "audio_event" or bool(_WHOLE_EVENT_TOKEN.fullmatch(text))


def _scribe_cue_texts(words: list[JSON]) -> Counter[str]:
    """How many cue segments words[] yields per matching key (_cue_key of each cue segment's text).

    Args:
        words (list[JSON]): The cleaned words.

    Returns:
        Counter[str]: The count of cue segments per matching key.
    """
    return Counter(
        _cue_key(cue)
        for w in words
        if _scribe_is_cue(w, w["word"].strip()) and (cue := _cue_text(w["word"]))
    )


def _scribe_clean_words(
    raw_words: object, notes: list[str] | None
) -> tuple[list[JSON], bool]:
    """Usable words sorted by start, and whether any word was skipped as malformed.

    A word without finite numeric start and end, or without text, is skipped. An end before its start is
    raised to the start, so no segment ends before it starts. One note per part says how many were skipped,
    so the loss is visible and never aborts a paid response.

    Args:
        raw_words (object): The response's `words` value; anything but a list counts as no words.
        notes (list[str] | None): Receives the skipped-words note; None to skip it.

    Returns:
        tuple[list[JSON], bool]: The kept words sorted by start, and whether any word was skipped.
    """
    kept: list[JSON] = []
    bad_time = bad_text = 0
    for entry in _json_list(raw_words):
        w = _json_dict(entry)
        if w is None or w.get("type") == "spacing":
            continue
        if not (_scribe_number(w.get("start")) and _scribe_number(w.get("end"))):
            bad_time += 1
        elif not isinstance(w.get("word"), str):
            bad_text += 1
        else:
            kept.append({**w, "end": max(w["end"], w["start"])})
    if notes is not None and (bad_time or bad_text):
        what = "missing timestamps" if not bad_text else "missing timestamps or text"
        notes.append(f"ElevenLabs: skipped {bad_time + bad_text} words with {what}")
    return sorted(kept, key=lambda w: w["start"]), bool(bad_time or bad_text)


def _scribe_flush(
    run: list[JSON], speaker: str | None, part: Part, segs: list[Segment]
) -> None:
    """Turn the current run of words into one speech segment, then empty the run.

    The segment's confidence is the mean of the words' float confidences, when any word has one. A run
    with no text left after stripping event tokens adds nothing.

    Args:
        run (list[JSON]): The words of the run; cleared by this call.
        speaker (str | None): The run's speaker.
        part (Part): The part the words belong to.
        segs (list[Segment]): The list that receives the new segment.
    """
    text = " ".join(t for t in (_strip_event_tokens(w["word"]) for w in run) if t)
    if text:
        confs = [
            w["confidence"] for w in run if isinstance(w.get("confidence"), float)
        ]  # native API only
        confidence = round(sum(confs) / len(confs), 4) if confs else None
        segs.append(
            Segment(
                part.start + run[0]["start"],
                part.start + max(w["end"] for w in run),
                speaker,
                text,
                confidence=confidence,
            )
        )
    run.clear()


def _scribe_word_segments(words: list[JSON], part: Part) -> list[Segment]:
    """Speech segments from words[] plus one cue segment per audio_event, in time order.

    A speech run ends at a speaker change, a gap of SPEECH_GAP_BREAK_SECONDS or more (less
    SPEECH_GAP_EPSILON for float noise), a run that would pass SPEECH_MAX_SEGMENT_SECONDS, or a cue, so a cue
    splits the speech around it instead of overlapping it. A "spacing" word is dropped before this point and
    does not end a run; real silences end one through the gap rule.

    Speaker rule: a word with no speaker info continues the current run, and the run takes the FIRST known
    speaker seen in it. So a speakerless word at the start of a part, or right after a cue (which always starts
    a fresh run), adopts the next known speaker; a run in which no speaker ever appears has speaker None.

    Args:
        words (list[JSON]): The cleaned words, sorted by start.
        part (Part): The part the words belong to.

    Returns:
        list[Segment]: The speech and cue segments in time order.
    """
    segs: list[Segment] = []
    run: list[JSON] = []
    run_speaker: str | None = None
    for w in words:
        text = w["word"].strip()
        if not text:
            continue
        if _scribe_is_cue(w, text):
            _scribe_flush(run, run_speaker, part, segs)
            run_speaker = None
            cue = _cue_text(text)
            if cue:
                segs.append(
                    Segment(
                        part.start + w["start"], part.start + w["end"], None, cue, "cue"
                    )
                )
            continue
        if not _strip_event_tokens(
            text
        ):  # only bracketed tokens inside a word: nothing left to say
            continue
        speaker = _scribe_speaker(w)
        if run and (
            (speaker is not None and run_speaker is not None and speaker != run_speaker)
            or w["start"] - run[-1]["end"]
            >= SPEECH_GAP_BREAK_SECONDS - SPEECH_GAP_EPSILON
            or w["end"] - run[0]["start"] > SPEECH_MAX_SEGMENT_SECONDS
        ):
            _scribe_flush(run, run_speaker, part, segs)
            run_speaker = None
        run_speaker = run_speaker or speaker
        run.append(w)
    _scribe_flush(run, run_speaker, part, segs)
    return segs


def _has_speech_word(words: list[JSON]) -> bool:
    """Whether any word is non-blank speech rather than a cue.

    Args:
        words (list[JSON]): The cleaned words.

    Returns:
        bool: True if at least one word is speech.
    """
    return any(
        w["word"].strip() and not _scribe_is_cue(w, w["word"].strip()) for w in words
    )


def _scribe_fallback_segments(
    raw: JSON, part: Part, cues: Counter[str], notes: list[str] | None
) -> list[Segment]:
    """The vendor's own segments (else its top-level text), used when words[] holds no speech.

    Bracket tokens stay in the vendor text unless a cue segment is emitted for them (see
    _strip_matching_event_tokens). A segment that is not a dict, has no finite numeric start and end, or whose
    text is not a string is skipped, and one note per part says how many; "segments": None means no segments.

    Args:
        raw (JSON): The decoded response.
        part (Part): The part that was sent.
        cues (Counter[str]): The cue segments that words[] yields, per matching key.
        notes (list[str] | None): Receives the skipped-segments note; None to skip it.

    Returns:
        list[Segment]: The vendor's segments, or its top-level text as one untimed block.
    """
    raw_segments = raw.get("segments")
    segment_cues = Counter(
        cues
    )  # the top-level text is a separate pass and starts from the full set again
    segs: list[Segment] = []
    bad = 0
    for entry in _json_list(raw_segments):
        s = _json_dict(entry)
        text = s.get("text") if s is not None else 0
        if text is None or (isinstance(text, str) and not text.strip()):
            continue  # nothing was said, so nothing is lost
        if not (
            s is not None
            and isinstance(text, str)
            and _scribe_number(s.get("start"))
            and _scribe_number(s.get("end"))
        ):
            bad += 1
            continue
        if kept := _strip_matching_event_tokens(text, segment_cues):
            start, end = part.start + s["start"], part.start + s["end"]
            segs.append(Segment(start, max(end, start), _scribe_speaker(s), kept))
    if bad and notes is not None:
        notes.append(
            f"ElevenLabs: skipped {bad} segments with missing timestamps or text"
        )
    if segs:
        return segs
    blob = raw.get("text")
    return _untimed(
        _strip_matching_event_tokens(blob, Counter(cues))
        if isinstance(blob, str)
        else "",
        part,
        notes,
    )


def from_openrouter_stt(
    raw: JSON, part: Part, notes: list[str] | None = None
) -> list[Segment]:
    """Parse an ElevenLabs Scribe response that came through OpenRouter.

    Speech is built from the per-word data, grouped by speaker and by gaps, with one cue segment per
    sound cue. With no speech word, the vendor's own segments or text are used instead.

    Args:
        raw (JSON): The decoded vendor response for one part.
        part (Part): The part that was sent; its start time is added to chunk-relative times.
        notes (list[str] | None): Collects explanatory notes for the transcript; None to skip them.

    Returns:
        list[Segment]: The part's segments in vendor order.
    """
    # Verified in the 2026-12-19 smoke run (ElevenLabs Scribe v2, 300 s clip): segments[] holds ONE entry
    # spanning the whole clip with no speaker, so it cannot carry turns. words[] (676 entries) carries start,
    # end, word, speaker (zero-based int, 0 to 3 seen) and speaker_label ("speaker_<n>"); a regular word has
    # no "type" key and only the sound cues have type "audio_event". The cue text ("[clears throat]") also
    # appears inside segments[].text, so speech is built from words[] and each cue is emitted once.
    # Speaker ids follow from_deepgram: zero-based, shown as "Speaker <id + 1>" through speaker_label().
    # #ASSUME: other clips keep this shape, and "spacing" words (documented, not seen) are not speech.
    # #VERIFY: tests/test_normalize.py::test_scribe_words_group_by_speaker_break_on_gap_and_emit_the_cue_once;
    # re-check one full-run response for words with an unexpected type or no speaker.
    words, skipped = _scribe_clean_words(raw.get("words"), notes)
    if _has_speech_word(words):
        return _scribe_word_segments(words, part)
    # Fallback: no speech word. The vendor's own text is kept verbatim; a bracket token is removed only when
    # words[] yields a cue segment with the same text (each cue must appear exactly once), otherwise no cue
    # segment would carry it and removing it would lose the cue. Each cue is counted per part and consumed
    # as its token is stripped, so a repeated token is stripped no more often than its cue is emitted.
    cues = _scribe_cue_texts(words)
    segs = _scribe_fallback_segments(raw, part, cues, notes)
    # The no-words note only applies when words[] carried no usable text (empty, or only blank words): not when
    # it held cues (the cue words are usable data) and not when a word was skipped (the skip note explains that).
    has_word_text = any(w["word"].strip() for w in words)
    if (
        segs
        and not has_word_text
        and not skipped
        and notes is not None
        and ELEVENLABS_NO_WORDS_NOTE not in notes
    ):
        notes.append(ELEVENLABS_NO_WORDS_NOTE)
    for w in words:
        cue = _cue_text(w["word"]) if _scribe_is_cue(w, w["word"].strip()) else ""
        if cue:
            segs.append(
                Segment(
                    part.start + w["start"], part.start + w["end"], None, cue, "cue"
                )
            )
    return segs


SPEAKER_NAMES_MAX = 32
SPEAKER_NAME_CHARS = 60


def _plain(text: object, limit: int) -> str:
    """Vendor text for a note: printable characters only, whitespace collapsed, cut to `limit`.

    Args:
        text (object): The value to show; converted with str().
        limit (int): The most characters to keep.

    Returns:
        str: The cleaned text.
    """
    return " ".join(
        "".join(ch if ch.isprintable() else " " for ch in str(text)).split()
    )[:limit]


def _elevenlabs_confidence(logprob: object) -> float | None:
    """exp(logprob) clipped to [0, 1]; None when the vendor gave no usable number.

    #ASSUME: logprob is a natural log (the docs say only "in [-infinity, 0]; higher means more confident"),
    and exp() of it is a probability. #VERIFY: compare the converted values with the audio on a smoke
    run of the native endpoint; correlate with human-corrected errors before
    using it to prioritise review.

    Args:
        logprob (object): The vendor's log probability for a word.

    Returns:
        float | None: The probability between 0 and 1, or None for anything but a number. Minus
            infinity gives 0.0.
    """
    if (
        isinstance(logprob, bool)
        or not isinstance(logprob, (int, float))
        or math.isnan(logprob)
    ):
        return None
    if logprob == -math.inf:
        return 0.0
    if not _scribe_number(logprob):
        return None
    return min(1.0, max(0.0, math.exp(logprob)))


def _elevenlabs_words(raw_words: object) -> list[JSON]:
    """Native Speech to Text words in the shape the shared segmenter reads (text under "word").

    Spacing tokens are dropped. A speaker_id such as "speaker_0" goes to speaker_label, which
    speaker_label() turns into "Speaker 1" like every other contender.

    Args:
        raw_words (object): The response's `words` value; anything but a list counts as no words.

    Returns:
        list[JSON]: The words with `word`, `start`, `end`, `type`, and where present `speaker_label` and
            `confidence`.
    """
    out: list[JSON] = []
    for entry in _json_list(raw_words):
        w = _json_dict(entry)
        if (
            w is None
            or w.get("type") == "spacing"
            or not isinstance(w.get("text"), str)
        ):
            continue
        item: JSON = {
            "word": w["text"],
            "start": w.get("start"),
            "end": w.get("end"),
            "type": w.get("type"),
        }
        if isinstance(w.get("speaker_id"), str):
            item["speaker_label"] = w["speaker_id"]
        if w.get("type") == "word":
            confidence = _elevenlabs_confidence(w.get("logprob"))
            if confidence is not None:
                item["confidence"] = confidence
        out.append(item)
    return out


def from_elevenlabs_native(
    raw: JSON, part: Part, notes: list[str] | None = None
) -> list[Segment]:
    """Parse a response from the native ElevenLabs Speech to Text API.

    Speech comes from the per-word data (with a word confidence), plus one cue segment per sound cue.
    When there is no speech word, the top-level text becomes one untimed block. Speaker names that the
    vendor inferred are noted but never used as labels.

    Args:
        raw (JSON): The decoded vendor response for one part.
        part (Part): The part that was sent; its start time is added to chunk-relative times.
        notes (list[str] | None): Collects explanatory notes for the transcript; None to skip them.

    Returns:
        list[Segment]: The part's segments in vendor order.
    """
    # Request and response follow the official docs (research 2026-12-20): words[] holds text, start, end,
    # type (word | spacing | audio_event), speaker_id and logprob. There is no segments[] in the response.
    # #ASSUME: words with a null start or end are rare (the schema allows null); they are skipped with a note.
    # #VERIFY: inspect the raw response of a native smoke run for words with a null start or end.
    # No claim is made here that speaker ids are consistent across the file: that is for the run to show.
    words, _ = _scribe_clean_words(_elevenlabs_words(raw.get("words")), notes)
    names = _json_dict(raw.get("speaker_names"))
    if notes is not None and names:
        # Keyed by the label the page shows ("Speaker 4" for speaker_3), so the note matches the transcript.
        shown = [
            f"{speaker_label(_plain(k, SPEAKER_NAME_CHARS)) or _plain(k, SPEAKER_NAME_CHARS)} = "
            f"{_plain(v, SPEAKER_NAME_CHARS)}"
            for k, v in list(names.items())[:SPEAKER_NAMES_MAX]
        ]
        notes.append(
            "ElevenLabs inferred speaker names (a guess by the vendor, not checked, not used as labels): "
            + "; ".join(shown)
        )
    if _has_speech_word(words):
        return _scribe_word_segments(words, part)
    blob = raw.get("text")
    segs = _untimed(blob if isinstance(blob, str) else "", part, notes)
    for w in words:
        cue = _cue_text(w["word"]) if _scribe_is_cue(w, w["word"].strip()) else ""
        if cue:
            segs.append(
                Segment(
                    part.start + w["start"], part.start + w["end"], None, cue, "cue"
                )
            )
    return segs


class VendorResponseError(ValueError):
    """A vendor reply that carried an error. The vendor's own text stays in `.detail`, off the message.

    #CRITICAL: vendor error text can echo account details, so str() is a fixed line that CLI failure
    output may print by default. #VERIFY: tests/test_cli.py::test_build_does_not_print_vendor_error_text_by_default.

    Args:
        detail (str): The vendor's error text, kept on the `detail` attribute and out of the message.
    """

    def __init__(self, detail: str) -> None:
        super().__init__("response carried an error (vendor text withheld)")
        self.detail = detail


def extract_response_text(raw: JSON) -> str:
    """Join output_text items from an OpenRouter Responses API reply.

    Raises ValueError (naming the status or error message, never a key or header)
    when the reply is an error body, is not completed, or has no output.

    Args:
        raw (JSON): The decoded Responses API reply.

    Returns:
        str: The text of every `output_text` item joined by newlines, or the top-level `output_text`
            when the items give none.

    Raises:
        VendorResponseError: If the reply carries an `error`; the vendor text is kept on `.detail`.
        ValueError: If the reply is not completed, or has no output.
    """
    # Reply shape output[].content[] with type "output_text", as the OpenRouter docs describe it. Before the
    # account had credit every OpenRouter call was refused with HTTP 402 (account balance); once credit was
    # added the Gemini contender ran on the full recording and parsed through this function (REPORT.md).
    error = raw.get("error")
    if error:
        message = error.get("message") if isinstance(error, dict) else error
        raise VendorResponseError(str(message)[:300])
    status = raw.get("status", "completed")
    if status != "completed":
        details = raw.get("incomplete_details")
        reason = details.get("reason") if isinstance(details, dict) else None
        msg = f"response status is {status!r}" + (f" ({reason})" if reason else "")
        raise ValueError(msg)
    output = raw.get("output")
    top_level = raw.get("output_text")
    if not isinstance(output, list):
        if isinstance(top_level, str):
            return top_level
        msg = "response has no output"
        raise ValueError(msg)
    chunks = []
    for item in output:
        if not isinstance(item, dict):
            continue
        content_items = item.get("content")
        for content in content_items if isinstance(content_items, list) else []:
            if not isinstance(content, dict):
                continue
            if content.get("type") == "output_text" and content.get("text"):
                chunks.append(content["text"])
    if not chunks and isinstance(top_level, str):
        return top_level
    return "\n".join(chunks)


_TIME = r"\d+:\d{2}(?::\d{2})?"
# [MM:SS], [H:MM:SS] or a range such as [00:05 - 00:09] (only the first time is used).
_STAMP = re.compile(
    rf"^\s*\[\s*(\d+):(\d{{2}})(?::(\d{{2}}))?\s*(?:[-\u2013\u2014]\s*{_TIME}\s*)?\]\s*(.*)$"
)
_CUES = re.compile(r"(?:\s*\[[^\[\]]+\])+\s*")
_CUE = re.compile(r"\[([^\[\]]+)\]")
_SPEAKER = re.compile(r"^([^:\[\]]{1,40}):(?:\s+(.*))?$")
_FENCE = re.compile(r"^\s*```[\w+-]*\s*$")


def _looks_like_name(label: str) -> bool:
    """A speaker label is at most 4 words, starts upper-case or a digit, and has no comma.

    Args:
        label (str): The text before the colon of a transcript line.

    Returns:
        bool: True if it looks like a name rather than a sentence.
    """
    label = label.strip()
    return (
        bool(label)
        and (label[0].isupper() or label[0].isdigit())
        and "," not in label
        and len(label.split()) <= 4
    )


def _gemini_note(part: Part, what: str) -> str:
    """Format a per-part note about the Gemini output.

    Args:
        part (Part): The part the note is about.
        what (str): What happened.

    Returns:
        str: The note, starting with the one-based part number.
    """
    return f"Part {part.index + 1}: {what}"


def from_gemini_text(
    text: str, part: Part, notes: list[str] | None = None
) -> list[Segment]:
    """Parse '[MM:SS] Speaker: text' lines. Never drops text.

    Output with no usable timestamps becomes one untimed segment for the whole part;
    text before the first timestamp is kept as untimed text at part start. Either
    case appends an explanatory note to `notes` when a list is given.

    Args:
        text (str): The model's reply.
        part (Part): The part that was sent; its start time is added to the chunk-relative stamps.
        notes (list[str] | None): Receives notes about dropped labels or unparsed text; None to skip them.

    Returns:
        list[Segment]: Speech and cue segments; each ends where the next one starts, and the last at
            the part end.
    """
    # #ASSUME: [MM:SS] stamps are relative to the chunk, so part.start is added. #VERIFY: not run yet,
    # HTTP 402 (account balance); spot-check the first minute against the clip when Gemini can run.
    lines = [ln for ln in text.splitlines() if not _FENCE.match(ln)]
    preamble: list[str] = []
    entries: list[list[Any]] = []  # [start_seconds, speaker, text, kind, line_number]
    for number, line in enumerate(lines):
        m = _STAMP.match(line)
        if not m:
            body = line.strip()
            if not body:
                continue
            if entries:
                entries[-1][2] = f"{entries[-1][2]} {body}".strip()
            else:
                preamble.append(body)
            continue
        g1, g2, g3, rest = (
            int(m.group(1)),
            int(m.group(2)),
            m.group(3),
            m.group(4).strip(),
        )
        seconds = g1 * 3600 + g2 * 60 + int(g3) if g3 is not None else g1 * 60 + g2
        start = part.start + seconds
        if rest and _CUES.fullmatch(rest):
            entries.extend(
                [start, None, c.strip(), "cue", number] for c in _CUE.findall(rest)
            )
            continue
        sp = _SPEAKER.match(rest)
        if sp and _looks_like_name(sp.group(1)):
            entries.append(
                [
                    start,
                    sp.group(1).strip(),
                    (sp.group(2) or "").strip(),
                    "speech",
                    number,
                ]
            )
        else:
            entries.append([start, None, rest, "speech", number])
    if notes is not None:
        for e in entries:
            if not e[2] and e[1]:
                notes.append(
                    _gemini_note(
                        part, f"speaker label {e[1]!r} had no text and was dropped."
                    )
                )
    entries = [e for e in entries if e[2]]
    if not entries:
        if notes is not None:
            what = (
                "timestamps could not be parsed; text kept as one untimed segment."
                if preamble
                else "no transcript text returned."
            )
            notes.append(_gemini_note(part, what))
        return _single("\n".join(preamble), part)
    segs = []
    if preamble:
        if notes is not None:
            notes.append(
                _gemini_note(
                    part,
                    "text before the first timestamp kept as untimed text at part start.",
                )
            )
        first = entries[0][0]
        segs.append(
            Segment(
                part.start,
                min(max(first, part.start), max(part.end, part.start)),
                None,
                "\n".join(preamble),
            )
        )
    for i, (start, speaker, body, kind, number) in enumerate(entries):
        # The last segment ends at part.end because the model gives no end time (by design, not a guess).
        following = [e[0] for e in entries[i + 1 :] if e[4] != number]
        end = following[0] if following else part.end
        segs.append(
            Segment(
                start, min(max(end, start), max(part.end, start)), speaker, body, kind
            )
        )
    return segs


def from_gemini_raw(
    raw: JSON, part: Part, notes: list[str] | None = None
) -> list[Segment]:
    """Parse an OpenRouter Responses API reply that holds Gemini's timestamped transcript.

    Args:
        raw (JSON): The decoded vendor response for one part.
        part (Part): The part that was sent; its start time is added to chunk-relative times.
        notes (list[str] | None): Collects explanatory notes for the transcript; None to skip them.

    Returns:
        list[Segment]: The part's segments in vendor order.
    """
    return from_gemini_text(extract_response_text(raw), part, notes)


PARSERS = {
    "whisper-1": from_openai_verbose,
    "gpt-transcribe": from_openai_json,
    "gpt-4o-transcribe-diarize": from_openai_diarized,
    "deepgram-nova-3": from_deepgram,
    "deepgram-nova-3-book": from_deepgram,  # same call and response shape; only the key terms differ
    "elevenlabs-scribe-v2": from_openrouter_stt,
    "elevenlabs-scribe-v3-native": from_elevenlabs_native,
    "elevenlabs-scribe-v2-native": from_elevenlabs_native,
    "elevenlabs-scribe-v3-native-defaults": from_elevenlabs_native,
    "gemini-3-5-flash": from_gemini_raw,
}


def normalize(contender: Contender, parts_raws: list[tuple[Part, JSON]]) -> Transcript:
    """Parse every part's raw response with the contender's parser and merge them into one transcript.

    Parts are taken in index order and the segments sorted by start. Speaker labels from several
    chunks get UNSTABLE_NOTE, since a label restarts in each chunk.

    Args:
        contender (Contender): The contender whose parser to use.
        parts_raws (list[tuple[Part, JSON]]): Each part with its raw response.

    Returns:
        Transcript: The merged transcript with its notes.
    """
    parser = PARSERS[contender.id]
    segments: list[Segment] = []
    notes: list[str] = []
    for part, raw in sorted(parts_raws, key=lambda pr: pr[0].index):
        segments.extend(parser(raw, part, notes))
    segments.sort(key=lambda s: s.start)
    has_speakers = any(s.speaker for s in segments)
    if has_speakers and len(parts_raws) > 1:
        notes.append(UNSTABLE_NOTE)
    return Transcript(contender.id, segments, notes)
