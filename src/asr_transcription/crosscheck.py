"""Cross-check two word-timed transcripts of one recording, and size review policies built on them.

What this module measures: where two vendors' transcripts agree or differ (after normalisation) and
how much audio a reviewer would listen to under a rule that combines agreement with each vendor's
word confidence. It never says which vendor is right. No ground truth is used, so nothing here is an
error rate, and confidence values are uncalibrated and differ in scale between vendors.

Pipeline: load words -> normalise to comparison tokens -> align the two token lists into positions ->
classify each position -> flag positions under a policy -> turn flagged positions into review windows
(3 positions of context each side, merged when the gap is at most 2.0 s) -> report covered seconds. The same windowing was used to size
review burden in the study, and the SELF_CHECK_EXPECTED numbers below come from that run.
"""

from __future__ import annotations

import json
import math
import re
import unicodedata
from bisect import bisect_left
from collections import Counter
from dataclasses import asdict, dataclass, field, replace
from decimal import Decimal
from difflib import SequenceMatcher
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator, Mapping, Sequence
    from pathlib import Path

    from .schema import JSON

CONTEXT_WORDS = 3
MERGE_GAP_SECONDS = 2.0
PLAYBACK_SPEED = 1.5
CUTOFFS = (0.80, 0.90, 0.95, 0.99)
Row = dict[str, Any]
CELLS: tuple[str, ...] = ("agree_high", "agree_low", "disagree_high", "disagree_low")
POLICIES = ("P1", "P2", "P2b", "P2+disagree_high", "P2+agree_low", "P3", "P4", "P5")
_EPS = 1e-9

# ----------------------------------------------------------------------------------------- words


@dataclass(frozen=True)
class Word:
    """One transcribed word with its timing and the vendor's confidence in it.

    Attributes:
        text (str): The word as the vendor wrote it, trimmed of surrounding whitespace.
        start (float): Start time in seconds from the start of the recording.
        end (float): End time in seconds from the start of the recording.
        confidence (float): The vendor's confidence for the word, between 0 and 1 (uncalibrated, vendor-specific scale).
        speaker (str | None): The vendor's speaker label, or None when it gave none.
    """

    text: str
    start: float
    end: float
    confidence: float
    speaker: str | None = None


def load_deepgram_words(raw: JSON) -> list[Word]:
    """Words of one whole-file Deepgram response (times are already global)."""
    items = raw["results"]["channels"][0]["alternatives"][0]["words"]
    out: list[Word] = []
    for w in items:
        text = str(w.get("punctuated_word") or w.get("word") or "").strip()
        if not text:
            continue
        speaker = w.get("speaker")
        out.append(
            Word(
                text,
                float(w["start"]),
                float(w["end"]),
                float(w["confidence"]),
                None if speaker is None else str(speaker),
            )
        )
    return out


def _logprob_confidence(logprob: object) -> float:
    """exp(logprob) clipped to [0, 1], as normalize.py does for the native API.

    Args:
        logprob (object): The word's log probability as the native API reports it.

    Returns:
        float: ``exp(logprob)`` limited to the range 0 to 1.

    Raises:
        ValueError: If ``logprob`` is missing, a bool, not a number, or not finite.
    """
    if (
        isinstance(logprob, bool)
        or not isinstance(logprob, (int, float))
        or not math.isfinite(logprob)
    ):
        msg = "ElevenLabs word without a usable logprob"
        raise ValueError(msg)
    return min(1.0, max(0.0, math.exp(logprob)))


def load_elevenlabs_native_words(raw: JSON) -> list[Word]:
    """Speech words of one native Scribe response; spacing tokens and audio events are left out."""
    out: list[Word] = []
    for w in raw["words"]:
        if w.get("type") != "word" or not str(w.get("text", "")).strip():
            continue
        out.append(
            Word(
                str(w["text"]).strip(),
                float(w["start"]),
                float(w["end"]),
                _logprob_confidence(w.get("logprob")),
                w.get("speaker_id"),
            )
        )
    return out


def load_openrouter_elevenlabs_words(raw_dir: Path) -> list[Word]:
    """Words of the chunked OpenRouter Scribe run: chunk-relative times plus the chunk start from the sidecar."""
    out: list[Word] = []
    for path in sorted(raw_dir.glob("part-[0-9][0-9][0-9].json")):
        meta = json.loads(path.with_suffix(".meta.json").read_text())
        offset = float(meta["start"])
        for w in json.loads(path.read_text()).get("words", []):
            if (
                w.get("type") in ("audio_event", "spacing")
                or not str(w.get("word", "")).strip()
            ):
                continue
            label = w.get("speaker_label") or w.get("speaker")
            out.append(
                Word(
                    str(w["word"]).strip(),
                    offset + float(w["start"]),
                    offset + float(w["end"]),
                    float(w["confidence"]),
                    f"{path.stem}:{label}",
                )
            )
    return out


# ------------------------------------------------------------------------------- normalisation

FILLERS = frozenset({"uh", "um", "er", "ah", "hmm", "mm", "uhm", "umm", "erm", "mhm"})
WORD_EXPANSIONS = {
    "gonna": "going to",
    "wanna": "want to",
    "gotta": "got to",
    "kinda": "kind of",
    "sorta": "sort of",
    "lemme": "let me",
    "gimme": "give me",
    "cuz": "because",
    "alright": "all right",
    "ok": "okay",
}
CONTRACTION_WORDS = {
    "can't": "can not",
    "won't": "will not",
    "shan't": "shall not",
    "ain't": "is not",
    "y'all": "you all",
    "'cause": "because",
    "let's": "let us",
}
IS_BASES = frozenset(
    {
        "it",
        "that",
        "there",
        "what",
        "he",
        "she",
        "here",
        "who",
        "where",
        "how",
        "when",
        "why",
        "everything",
        "something",
        "nothing",
        "one",
        "this",
    }
)
ROMAN = {
    "ii": 2,
    "iii": 3,
    "iv": 4,
    "vi": 6,
    "vii": 7,
    "viii": 8,
    "ix": 9,
    "xi": 11,
    "xii": 12,
}
UNIT_VALUES = {
    "zero": 0,
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
}
TEEN_VALUES = {
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
    "thirteen": 13,
    "fourteen": 14,
    "fifteen": 15,
    "sixteen": 16,
    "seventeen": 17,
    "eighteen": 18,
    "nineteen": 19,
}
TEN_VALUES = {
    "twenty": 20,
    "thirty": 30,
    "forty": 40,
    "fifty": 50,
    "sixty": 60,
    "seventy": 70,
    "eighty": 80,
    "ninety": 90,
}
SCALE_VALUES = {
    "thousand": 10**3,
    "million": 10**6,
    "billion": 10**9,
    "trillion": 10**12,
}
ORDINAL_VALUES = {
    "first": 1,
    "second": 2,
    "third": 3,
    "fourth": 4,
    "fifth": 5,
    "sixth": 6,
    "seventh": 7,
    "eighth": 8,
    "ninth": 9,
    "tenth": 10,
    "eleventh": 11,
    "twelfth": 12,
    "thirteenth": 13,
    "fourteenth": 14,
    "fifteenth": 15,
    "sixteenth": 16,
    "seventeenth": 17,
    "eighteenth": 18,
    "nineteenth": 19,
    "twentieth": 20,
    "thirtieth": 30,
    "fortieth": 40,
    "fiftieth": 50,
}
# Capitalised discourse words that are not names even in mid-sentence (vendors capitalise after a pause).
STOP_CAPS = frozenset(
    {
        "i",
        "right",
        "yeah",
        "yes",
        "no",
        "sure",
        "okay",
        "so",
        "and",
        "but",
        "the",
        "well",
        "now",
        "thanks",
        "thank",
        "all",
        "any",
        "if",
        "we",
        "it",
        "that",
        "this",
        "there",
        "what",
        "how",
        "you",
        "why",
        "when",
        "also",
        "can",
        "could",
        "would",
        "do",
        "did",
        "is",
        "are",
        "or",
    }
)

# Numbers: grouped thousands, an optional decimal part, then an optional whole-word suffix (ordinal, decade "s",
# k/m/b/bn magnitude). A suffix is taken only when no letter follows it, so "10km" is the number 10 and the word "km".
_SUFFIX_SCALE = {"k": 10**3, "m": 10**6, "b": 10**9, "bn": 10**9}
_NUMBER = re.compile(r"(\d+(?:\.\d+)?)(st|nd|rd|th|bn|k|m|b|s)?")
_SUB = re.compile(
    r"\$|%"
    r"|\d+(?:,\d{3})*(?:\.\d+)?(?:(?:st|nd|rd|th|bn|k|m|b|s)(?![^\W\d_]))?"
    r"|[^\W\d_]+(?:['\u2019][^\W\d_]+)*"
)
# "401k" names a retirement plan, written "401(k)" elsewhere: keep it as 401 and the word k, not 401 thousand.
_PLAN_NUMBERS = frozenset({"401"})
# A spoken decade is compared with its written form ("twenties" and "20s").
DECADE_WORDS = {
    "twenties": "20s",
    "thirties": "30s",
    "forties": "40s",
    "fifties": "50s",
    "sixties": "60s",
    "seventies": "70s",
    "eighties": "80s",
    "nineties": "90s",
}


@dataclass
class NormStats:
    """Counter that `normalize_words` fills while it drops filler words.

    Attributes:
        fillers (int): How many filler words (uh, um, er and the like) were dropped.
    """

    fillers: int = 0


@dataclass(frozen=True, slots=True)
class Token:
    """One comparison token: normalised text plus the timing and confidence of the words it came from."""

    text: str
    start: float
    end: float
    confidence: float  # lowest word confidence among the words it spans
    speaker: str | None
    raw: str  # the vendor's own words, joined by a space
    first: int  # index of its first word in the word list
    last: int
    index: int  # index in the token list
    capitalised: bool = False  # capitalised word in mid-sentence (a name heuristic)
    money: bool = False
    percent: bool = False


@dataclass(frozen=True, slots=True)
class _Sub:
    """A piece of one vendor word during normalisation, before pieces are merged into comparison tokens.

    Attributes:
        text (str): Normalised text of the piece.
        first (int): Index of the first source word the piece comes from.
        last (int): Index of the last source word the piece comes from.
        kind (str): "word", "num" or "marker" (the "$" symbol, which is dropped from the output).
        value (Decimal | None): Numeric value when the piece is a number that has one, otherwise None.
        lead (bool): Whether the piece starts the source word's text.
    """

    text: str
    first: int
    last: int
    kind: str  # word | num | marker
    value: Decimal | None = None
    lead: bool = True


def _canon(value: Decimal) -> str:
    """Canonical text of a number: plain decimal notation without trailing zeros.

    Args:
        value (Decimal): The number to write out.

    Returns:
        str: For example "4.7" for 4.70 and "1000" for 1E+3.
    """

    return format(value.normalize(), "f")


def _ordinal_text(n: int) -> str:
    """A number written as an English ordinal.

    Args:
        n (int): The number; 10 to 20 (and 110 to 120 and so on) take "th" like every number not ending in 1, 2 or 3.

    Returns:
        str: The number followed by "st", "nd", "rd" or "th", such as "21st" or "12th".
    """

    suffix = (
        "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    )
    return f"{n}{suffix}"


def _expand_contraction(tok: str) -> list[str]:
    """A lower-case word containing an apostrophe, split into the words it stands for.

    Whole-word forms in `CONTRACTION_WORDS` come first; then "n't" (a trailing "not"), "'re", "'ve", "'ll", "'m",
    "'d" and "'s". An "'s" after a base in `IS_BASES` becomes "is"; after any other base it is kept as a plural-looking
    "s" on the base. Any other apostrophe is simply removed.

    Args:
        tok (str): One lower-case word; a curly apostrophe is treated as a straight one.

    Returns:
        list[str]: The expanded words, one item when nothing was expanded.
    """

    tok = tok.replace("\u2019", "'")
    if tok in CONTRACTION_WORDS:
        return CONTRACTION_WORDS[tok].split()
    base, _, suffix = tok.partition("'")
    if tok.endswith("n't") and len(tok) > 3:
        return [tok[:-3], "not"]
    if suffix == "re":
        return [base, "are"]
    if suffix == "ve":
        return [base, "have"]
    if suffix == "ll":
        return [base, "will"]
    if suffix == "m":
        return [base, "am"]
    if suffix == "d":
        return [base, "would"]
    if suffix == "s":
        return [base, "is"] if base in IS_BASES else [base + "s"]
    return [tok.replace("'", "")]


def _number_subs(
    digits: str, index: int, *, lead: bool, money: bool = False
) -> list[_Sub]:
    """One digit token (commas already removed) as sub-tokens: a number, an ordinal or decade, or number plus "k".

    A bare "m" is minutes or metres as often as million, so it scales the number only after a currency symbol
    (`money`): "$5m" is 5,000,000 but "5m" stays 5 and the word m.

    Args:
        digits (str): One digit token without thousands commas, such as "21st", "4.7" or "10k".
        index (int): Index of the source word in the word list; both ends of every sub-token span take it.
        lead (bool): Whether the first sub-token returned starts the source word's text.
        money (bool): Whether a currency symbol came before the token in the same word.

    Returns:
        list[_Sub]: A single number sub-token, or a number sub-token followed by a "k" or "m" word sub-token.

    Raises:
        ValueError: If ``digits`` is not a number with an optional ordinal, decade or magnitude suffix.
    """
    m = _NUMBER.fullmatch(digits)
    if m is None:  # the tokeniser only hands over digit tokens of this shape
        msg = f"not a digit token: {digits!r}"
        raise ValueError(msg)
    number, suffix = m.group(1), m.group(2)
    if suffix in (
        "st",
        "nd",
        "rd",
        "th",
        "s",
    ):  # 21st, 1990s: compared as written, no numeric value
        return [_Sub(digits, index, index, "num", lead=lead)]
    if suffix in _SUFFIX_SCALE:
        if (suffix == "k" and number in _PLAN_NUMBERS) or (suffix == "m" and not money):
            return [
                _Sub(number, index, index, "num", Decimal(number), lead),
                _Sub(suffix, index, index, "word", lead=False),
            ]
        value = Decimal(number) * _SUFFIX_SCALE[suffix]
        return [_Sub(_canon(value), index, index, "num", value, lead)]
    value = Decimal(number)
    return [_Sub(_canon(value), index, index, "num", value, lead)]


def _subtokens(text: str, index: int, stats: NormStats) -> list[_Sub]:
    """Split one vendor word into normalised pieces.

    The text is put through NFKC and lower-cased and "&" is read as "and". Dollar and percent signs, digit groups,
    decade words, Roman numerals, colloquial forms, contractions and plain words each become pieces; filler words
    produce no piece and are counted in `stats`.

    Args:
        text (str): The vendor's text for one word.
        index (int): Index of that word in the word list; every piece takes it as both ends of its span.
        stats (NormStats): Counter that receives one more filler for each filler word dropped.

    Returns:
        list[_Sub]: The pieces in reading order, possibly none.
    """

    out: list[_Sub] = []
    for m in _SUB.finditer(
        unicodedata.normalize("NFKC", text).lower().replace("&", " and ")
    ):
        tok = m.group(0)
        lead = not out
        if tok == "$":
            out.append(_Sub("$", index, index, "marker", lead=lead))
        elif tok == "%":
            out.append(_Sub("percent", index, index, "word", lead=lead))
        elif tok[0].isdigit():
            out.extend(
                _number_subs(
                    tok.replace(",", ""),
                    index,
                    lead=lead,
                    money=any(o.text == "$" for o in out),
                )
            )
        elif tok in FILLERS:
            stats.fillers += 1
        elif tok in DECADE_WORDS:
            out.append(_Sub(DECADE_WORDS[tok], index, index, "num", lead=lead))
        elif tok in ROMAN:
            out.append(
                _Sub(str(ROMAN[tok]), index, index, "num", Decimal(ROMAN[tok]), lead)
            )
        else:
            parts = (
                WORD_EXPANSIONS[tok].split()
                if tok in WORD_EXPANSIONS
                else _expand_contraction(tok)
                if ("'" in tok or "\u2019" in tok)
                else [tok]
            )
            for k, part in enumerate(parts):
                out.append(_Sub(part, index, index, "word", lead=lead and k == 0))
    return out


def _spoken_number(subs: Sequence[_Sub], i: int) -> tuple[_Sub, int] | None:
    """Parse spoken number words (and digits followed by a scale word) at i; None when there is no number."""

    def word(k: int) -> str:
        """The text of piece `k` when it is a plain word.

        Args:
            k (int): Index into the enclosing function's pieces.

        Returns:
            str: The piece's text, or the empty string when `k` is past the end or the piece is not a word.
        """

        return subs[k].text if k < len(subs) and subs[k].kind == "word" else ""

    first = subs[i]
    if first.kind == "num" and first.value is not None:
        value, j = first.value, i + 1
        while word(j) in SCALE_VALUES:
            value *= SCALE_VALUES[word(j)]
            j += 1
        return _Sub(_canon(value), first.first, subs[j - 1].last, "num", value), j
    t0 = word(i)
    if t0 in ORDINAL_VALUES:
        return _Sub(
            _ordinal_text(ORDINAL_VALUES[t0]), first.first, first.last, "num"
        ), i + 1
    if t0 in ("nineteen", "twenty") and (
        word(i + 1) in TEN_VALUES or word(i + 1) in TEEN_VALUES
    ):
        t1 = word(i + 1)
        year = (19 if t0 == "nineteen" else 20) * 100 + (
            TEN_VALUES.get(t1) or TEEN_VALUES[t1]
        )
        j = i + 2
        if t1 in TEN_VALUES and word(j) in UNIT_VALUES and word(j) != "zero":
            year += UNIT_VALUES[word(j)]
            j += 1
        return _Sub(str(year), first.first, subs[j - 1].last, "num", Decimal(year)), j
    if not (t0 in UNIT_VALUES or t0 in TEEN_VALUES or t0 in TEN_VALUES):
        return None
    total, current, state, j = 0, 0, "", i
    allowed = {"": "UTD", "U": "HS", "T": "HS", "D": "US", "H": "UTDS", "S": "UTDH"}
    ordinal: int | None = None
    while j < len(subs):
        t = word(j)
        if (
            t == "and"
            and state in ("H", "S")
            and (
                word(j + 1) in UNIT_VALUES
                or word(j + 1) in TEEN_VALUES
                or word(j + 1) in TEN_VALUES
            )
        ):
            j += 1
            continue
        if t in UNIT_VALUES and t != "zero":
            cat, val = "U", UNIT_VALUES[t]
        elif t == "zero" and not state:
            cat, val = "U", 0
        elif t in TEEN_VALUES:
            cat, val = "T", TEEN_VALUES[t]
        elif t in TEN_VALUES:
            cat, val = "D", TEN_VALUES[t]
        elif t == "hundred":
            cat, val = "H", 100
        elif t in SCALE_VALUES:
            cat, val = "S", SCALE_VALUES[t]
        elif state == "D" and t in ORDINAL_VALUES and ORDINAL_VALUES[t] < 10:
            ordinal = ORDINAL_VALUES[t]
            j += 1
            break
        else:
            break
        if cat not in allowed[state]:
            break
        if cat in "UTD":
            current += val
        elif cat == "H":
            if current == 0:
                break
            current *= 100
        else:
            if current == 0:
                break
            total += current * val
            current = 0
        state = cat
        j += 1
        if t == "zero":
            break
    if j == i:
        return None
    value = Decimal(total + current)
    if ordinal is not None:
        return _Sub(
            _ordinal_text(int(value) + ordinal), first.first, subs[j - 1].last, "num"
        ), j
    if word(j) == "point" and word(j + 1) in UNIT_VALUES:
        k, frac = j + 1, ""
        while word(k) in UNIT_VALUES:
            frac += str(UNIT_VALUES[word(k)])
            k += 1
        value += Decimal("0." + frac)
        j = k
        while word(j) in SCALE_VALUES:
            value *= SCALE_VALUES[word(j)]
            j += 1
    return _Sub(_canon(value), first.first, subs[j - 1].last, "num", value), j


def _merge_numbers(subs: list[_Sub]) -> list[_Sub]:
    """Replace every run of pieces that spells one number with a single number piece.

    Args:
        subs (list[_Sub]): Pieces of the whole transcript, in order.

    Returns:
        list[_Sub]: The pieces with spoken numbers, digit-and-scale runs and the like merged by `_spoken_number`; markers and
        everything that is not a number pass through unchanged.
    """

    out: list[_Sub] = []
    i = 0
    while i < len(subs):
        parsed = _spoken_number(subs, i) if subs[i].kind != "marker" else None
        if parsed is None:
            out.append(subs[i])
            i += 1
        else:
            out.append(parsed[0])
            i = parsed[1]
    return out


def _is_capitalised(words: Sequence[Word], index: int) -> bool:
    """Whether a word looks like a name: capitalised in the middle of a sentence.

    Args:
        words (Sequence[Word]): The transcript's words.
        index (int): Index of the word to test.

    Returns:
        bool: True when the word's first letter is upper case, it is not the first word, and the word before it (ignoring
        closing quotes and brackets) does not end with a period, question mark or exclamation mark.
    """

    letters = [c for c in words[index].text if c.isalpha()]
    if not letters or not letters[0].isupper():
        return False
    if index == 0:
        return False
    previous = words[index - 1].text.rstrip("\"')]\u201d\u2019")
    return not previous.endswith((".", "?", "!"))


def normalize_words(
    words: Sequence[Word], stats: NormStats | None = None
) -> list[Token]:
    """Comparison tokens for one transcript.

    Rules, applied identically to every vendor: Unicode NFKC and lower case; punctuation removed; hyphens and
    slashes split words; "%" becomes "percent"; "$" and the words dollar/dollars are dropped (the token keeps a
    `money` flag); commas inside numbers removed; number words, digits and scale words merge into one canonical
    number ("twenty five" and "25", "four point seven billion" and "$4.7 billion", year pairs such as
    "twenty twenty four", ordinals such as "twenty first" and "21st", Roman II to XII); contractions expand
    ("don't" to "do not", "it's" to "it is", other "'s" kept as a plural-looking "s"); colloquial forms expand
    ("gonna", "kinda", "alright", "ok"); the fillers uh, um, er, ah, hmm, mm, uhm, umm, erm, mhm are dropped and
    counted in `stats`. Written magnitudes and decades are single tokens: "10K" and "ten thousand" agree, "$1.5B"
    and "1.5 billion" agree, "1990s" stays one token ("401k" is 401 and the word k, like "401(k)"). Not handled:
    "5.08" against "5 point o 8", spoken decades ("nineteen nineties"), spelled-out letters joined by spaces (see the
    compound rule in `align`).
    """
    stats = stats if stats is not None else NormStats()
    subs: list[_Sub] = []
    for index, word in enumerate(words):
        subs.extend(_subtokens(word.text, index, stats))
    merged = _merge_numbers(subs)
    tokens: list[Token] = []
    for k, sub in enumerate(merged):
        if sub.kind == "marker" or sub.text in ("dollar", "dollars"):
            continue
        following = merged[k + 1].text if k + 1 < len(merged) else ""
        money = sub.kind == "num" and (
            (k > 0 and merged[k - 1].kind == "marker")
            or following in ("dollar", "dollars")
        )
        span = words[sub.first : sub.last + 1]
        tokens.append(
            Token(
                text=sub.text,
                start=span[0].start,
                end=max(w.end for w in span),
                confidence=min(w.confidence for w in span),
                speaker=span[0].speaker,
                raw=" ".join(w.text for w in span),
                first=sub.first,
                last=sub.last,
                index=len(tokens),
                capitalised=(
                    sub.kind == "word"
                    and sub.lead
                    and sub.text not in STOP_CAPS
                    and _is_capitalised(words, sub.first)
                ),
                money=money,
                percent=sub.kind == "num" and following == "percent",
            )
        )
    return tokens


# ---------------------------------------------------------------------------------- alignment


@dataclass(frozen=True)
class Position:
    """One aligned position: the tokens each vendor has there (match, sub) or one side empty (insert, delete)."""

    a: tuple[Token, ...]
    b: tuple[Token, ...]
    kind: str  # match | sub | a_only | b_only
    repeat: bool = (
        False  # a_only/b_only whose token repeats a neighbouring token of the same side
    )
    start: float = field(init=False)
    end: float = field(init=False)
    conf_a: float | None = field(init=False)
    conf_b: float | None = field(init=False)

    def __post_init__(self) -> None:
        """Fill in the derived fields from the tokens on both sides.

        `start` is the earliest token start and `end` the latest token end across both sides; `conf_a` and `conf_b`
        are each side's lowest token confidence, or None for an empty side. A position with no token on either side
        is not valid: taking the minimum of nothing raises ValueError.
        """

        both = self.a + self.b
        object.__setattr__(self, "start", min(t.start for t in both))
        object.__setattr__(self, "end", max(t.end for t in both))
        object.__setattr__(
            self, "conf_a", min((t.confidence for t in self.a), default=None)
        )
        object.__setattr__(
            self, "conf_b", min((t.confidence for t in self.b), default=None)
        )


_MAX_DP_CELLS = 4000
# A substitution pairs two words the two vendors placed at about the same time; the pairing pass never pairs
# words whose starts are further apart than this, whatever they look like.
MAX_SUBSTITUTION_GAP_SECONDS = 5.0


@dataclass
class AlignStats:
    """What the pairing pass did: how many differing blocks it solved exactly and how many it had to pair by index."""

    refined_blocks: int = 0
    fallback_blocks: int = 0
    fallback_tokens: int = 0  # tokens of both sides in the fallback blocks
    max_cells: int = (
        0  # the largest block, in dynamic-programming cells (len(a) * len(b))
    )

    def as_dict(self) -> dict[str, int]:
        """The counters as a plain dict, for tables.json."""
        return asdict(self)


def _similarity(x: str, y: str) -> float:
    """Letter similarity of two strings.

    Args:
        x (str): The first string.
        y (str): The second string.

    Returns:
        float: The `difflib.SequenceMatcher` ratio, from 0.0 (nothing shared) to 1.0 (identical).
    """

    return SequenceMatcher(None, x, y).ratio()


def _refine(
    a: Sequence[Token], b: Sequence[Token], stats: AlignStats | None = None
) -> list[Position]:
    """Pair up a replace block: substitutions of similar words, inserts, deletes, and joined/split compounds.

    A block over `_MAX_DP_CELLS` cells is paired by index instead (and counted in `stats`), which can only add
    substitutions and inserts, never hide a difference.

    Args:
        a (Sequence[Token]): Tokens of side A in the differing block.
        b (Sequence[Token]): Tokens of side B in the differing block.
        stats (AlignStats | None): Counters to update; a throwaway set is used when omitted.

    Returns:
        list[Position]: The positions of the block in time order.

    Raises:
        RuntimeError: If the traceback finds a cell with no recorded step (an internal invariant, not input).
    """
    n, m = len(a), len(b)
    stats = stats if stats is not None else AlignStats()
    stats.max_cells = max(stats.max_cells, n * m)
    if n * m > _MAX_DP_CELLS:
        stats.fallback_blocks += 1
        stats.fallback_tokens += n + m
        out = [Position((a[i],), (b[i],), "sub") for i in range(min(n, m))]
        out += [Position((t,), (), "a_only") for t in a[m:]]
        return out + [Position((), (t,), "b_only") for t in b[n:]]
    stats.refined_blocks += 1
    inf = float("inf")
    cost = [[inf] * (m + 1) for _ in range(n + 1)]
    move: list[list[tuple[int, int] | None]] = [[None] * (m + 1) for _ in range(n + 1)]
    cost[0][0] = 0.0
    for i in range(n + 1):
        for j in range(m + 1):
            here = cost[i][j]
            if here == inf:
                continue
            options: list[tuple[int, int, float]] = []
            if i < n:
                options.append((1, 0, 1.0))
            if j < m:
                options.append((0, 1, 1.0))
            if (
                i < n
                and j < m
                and abs(a[i].start - b[j].start) <= MAX_SUBSTITUTION_GAP_SECONDS
            ):
                x, y = a[i].text, b[j].text
                options.append(
                    (1, 1, 0.0 if x == y else 0.4 + 1.1 * (1.0 - _similarity(x, y)))
                )
            if i + 1 < n and j < m and a[i].text + a[i + 1].text == b[j].text:
                options.append((2, 1, 0.01))
            if i < n and j + 1 < m and a[i].text == b[j].text + b[j + 1].text:
                options.append((1, 2, 0.01))
            for di, dj, c in options:
                if here + c < cost[i + di][j + dj] - 1e-12:
                    cost[i + di][j + dj] = here + c
                    move[i + di][j + dj] = (di, dj)
    out: list[Position] = []
    i, j = n, m
    while i or j:
        step = move[i][j]
        if (
            step is None
        ):  # every cell but (0, 0) is reached by an insert or a delete, so this cannot happen
            msg = f"no alignment step recorded for cell ({i}, {j})"
            raise RuntimeError(msg)
        di, dj = step
        ta, tb = tuple(a[i - di : i]), tuple(b[j - dj : j])
        if di and dj:
            same = "".join(t.text for t in ta) == "".join(t.text for t in tb)
            out.append(Position(ta, tb, "match" if same else "sub"))
        elif di:
            out.append(Position(ta, (), "a_only"))
        else:
            out.append(Position((), tb, "b_only"))
        i, j = i - di, j - dj
    out.reverse()
    return out


def mark_repeats(positions: list[Position]) -> list[Position]:
    """Mark a one-sided position whose word repeats the same side's word in an adjacent position (a stutter)."""
    out = list(positions)
    for k, p in enumerate(positions):
        if p.kind not in ("a_only", "b_only"):
            continue
        side = "a" if p.kind == "a_only" else "b"
        token = (p.a if side == "a" else p.b)[0].text
        before = (
            (positions[k - 1].a if side == "a" else positions[k - 1].b) if k > 0 else ()
        )
        after = (
            (positions[k + 1].a if side == "a" else positions[k + 1].b)
            if k + 1 < len(positions)
            else ()
        )
        neighbours = [t.text for t in (before[-1:] + after[:1])]
        if token in neighbours:
            out[k] = replace(p, repeat=True)
    return out


def align(
    a: Sequence[Token], b: Sequence[Token], stats: AlignStats | None = None
) -> list[Position]:
    """Word-level alignment of two token lists into positions, in time order of the lists.

    Whole-file difflib alignment finds the long agreeing runs; every differing block is then paired by a small
    edit-distance pass in which a substitution costs less the more alike the two words are, and 2-to-1 or 1-to-2
    groups whose letters concatenate to the same string ("non core" and "noncore") count as a match. `stats`, when
    given, collects how many blocks were solved and how many fell back to index pairing.
    """
    stats = stats if stats is not None else AlignStats()
    sm = SequenceMatcher(None, [t.text for t in a], [t.text for t in b], autojunk=False)
    blocks: list[list[int | bool]] = []  # [i1, i2, j1, j2, anchored]
    ops = sm.get_opcodes()
    for n, (tag, i1, i2, j1, j2) in enumerate(ops):
        # A lone equal word squeezed between two differing blocks is too weak to anchor: let the pairing pass
        # decide, so "safe safe" against "saif safe" pairs safe/saif rather than dropping and inserting.
        weak = tag == "equal" and i2 - i1 == 1 and 0 < n < len(ops) - 1
        anchored = tag == "equal" and not weak
        if blocks and not anchored and not blocks[-1][4]:
            blocks[-1][1], blocks[-1][3] = i2, j2
        else:
            blocks.append([i1, i2, j1, j2, anchored])
    positions: list[Position] = []
    for i1, i2, j1, j2, anchored in blocks:
        if anchored:
            positions += [
                Position((a[i1 + k],), (b[j1 + k],), "match") for k in range(i2 - i1)
            ]
        elif i1 == i2:
            positions += [Position((), (t,), "b_only") for t in b[j1:j2]]
        elif j1 == j2:
            positions += [Position((t,), (), "a_only") for t in a[i1:i2]]
        else:
            positions += _refine(a[i1:i2], b[j1:j2], stats)
    return mark_repeats(positions)


# -------------------------------------------------------------------------- classification


@dataclass(frozen=True)
class Classification:
    """How the two vendors compare at one position.

    Attributes:
        agree (bool): True when the vendors agree here (identical, case or punctuation only, or formatting only).
        kind (str): "agree", "insertion_deletion", "number", "proper_name" or "word_substitution".
        detail (str): The sub-kind for "agree" and "insertion_deletion" positions, otherwise the empty string.
    """

    agree: bool
    kind: str  # agree | insertion_deletion | number | proper_name | word_substitution
    detail: str  # agree: identical | case_punct | formatting; insertion_deletion: repeat | dropped_word


def _edges(raw: str) -> str:
    """Lower-cased text with the non-word characters at both ends removed.

    Args:
        raw (str): Text as a vendor wrote it.

    Returns:
        str: The text with leading and trailing punctuation and whitespace stripped, so "Hello," and "hello" match.
    """

    return re.sub(r"^[^\w]+|[^\w]+$", "", raw.lower())


def classify(
    position: Position, name_tokens: frozenset[str] = frozenset()
) -> Classification:
    """Agree (identical, case or punctuation only, formatting) or the kind of disagreement at one position."""
    if position.kind == "match":
        raw_a = " ".join(t.raw for t in position.a)
        raw_b = " ".join(t.raw for t in position.b)
        if raw_a == raw_b:
            return Classification(agree=True, kind="agree", detail="identical")
        if _edges(raw_a) == _edges(raw_b):
            return Classification(agree=True, kind="agree", detail="case_punct")
        return Classification(agree=True, kind="agree", detail="formatting")
    if position.kind in ("a_only", "b_only"):
        return Classification(
            agree=False,
            kind="insertion_deletion",
            detail="repeat" if position.repeat else "dropped_word",
        )
    tokens = position.a + position.b
    if any(re.fullmatch(r"\d+(\.\d+)?(st|nd|rd|th|s)?", t.text) for t in tokens):
        return Classification(agree=False, kind="number", detail="")
    if any(t.capitalised for t in tokens) or any(t.text in name_tokens for t in tokens):
        return Classification(agree=False, kind="proper_name", detail="")
    return Classification(agree=False, kind="word_substitution", detail="")


def disagreement_pairs(positions: Iterable[Position]) -> Counter[tuple[str, str]]:
    """Counts of the (A text, B text) pairs at disagreeing positions; an empty side is the empty string."""
    pairs: Counter[tuple[str, str]] = Counter()
    for p in positions:
        if p.kind != "match":
            pairs[(" ".join(t.text for t in p.a), " ".join(t.text for t in p.b))] += 1
    return pairs


# ---------------------------------------------------------------------------- the 2x2 and policies


def is_high(p: Position, cutoff_a: float, cutoff_b: float) -> bool:
    """High confidence: every side that has a word here is at or above its cutoff."""
    return (p.conf_a is None or p.conf_a >= cutoff_a) and (
        p.conf_b is None or p.conf_b >= cutoff_b
    )


def cell_of(p: Position, cutoff_a: float, cutoff_b: float) -> str:
    """The 2x2 cell of a position: agree or disagree crossed with high or low confidence."""
    return f"{'agree' if p.kind == 'match' else 'disagree'}_{'high' if is_high(p, cutoff_a, cutoff_b) else 'low'}"


def cell_counts(
    positions: Iterable[Position], cutoff_a: float, cutoff_b: float
) -> dict[str, int]:
    """Positions per 2x2 cell."""
    counts = dict.fromkeys(CELLS, 0)
    for p in positions:
        counts[cell_of(p, cutoff_a, cutoff_b)] += 1
    return counts


def is_one_sided(p: Position) -> bool:
    """A word present in only one vendor's transcript here (an insertion, a deletion or a repeat)."""
    return p.kind in ("a_only", "b_only")


def cell_split(
    positions: Iterable[Position], cutoff_a: float, cutoff_b: float
) -> dict[str, dict[str, int]]:
    """The two disagree cells split into substitutions and one-sided positions (repeats counted separately too).

    A one-sided position is "high" whenever the vendor that has a word is confident, so under the owner's literal
    rule (P2) it is not mandatory; this split shows how much of each disagree cell that is. `one_sided_repeat` is
    the part of `one_sided` that repeats a neighbouring word of the same vendor.
    """
    split = {
        cell: {"substitution": 0, "one_sided": 0, "one_sided_repeat": 0}
        for cell in ("disagree_high", "disagree_low")
    }
    for p in positions:
        cell = cell_of(p, cutoff_a, cutoff_b)
        if cell not in split:
            continue
        if is_one_sided(p):
            split[cell]["one_sided"] += 1
            split[cell]["one_sided_repeat"] += int(p.repeat)
        else:
            split[cell]["substitution"] += 1
    return split


def policy_flags(
    positions: Sequence[Position], cutoff_a: float, cutoff_b: float
) -> dict[str, list[int]]:
    """Positions each review policy sends to review.

    P1 everything that is not (agree and high); P2 the owner's literal rule, disagree and low; P3 any
    disagreement; P4 any low-confidence word from either vendor; P5 where the two vendors' own low-confidence
    sets differ. P2b is P2 with every one-sided position treated as low confidence (a word one vendor has and the
    other lacks is disagree and low, so it is mandatory). P2+disagree_high and P2+agree_low add each undefined cell
    to P2 (so they equal P3 and P4).
    """
    flags: dict[str, list[int]] = {name: [] for name in POLICIES}
    for i, p in enumerate(positions):
        cell = cell_of(p, cutoff_a, cutoff_b)
        low_a = p.conf_a is not None and p.conf_a < cutoff_a
        low_b = p.conf_b is not None and p.conf_b < cutoff_b
        if cell != "agree_high":
            flags["P1"].append(i)
        if cell == "disagree_low":
            flags["P2"].append(i)
        if cell == "disagree_low" or is_one_sided(p):
            flags["P2b"].append(i)
        if cell in ("disagree_low", "disagree_high"):
            flags["P2+disagree_high"].append(i)
            flags["P3"].append(i)
        if cell in ("disagree_low", "agree_low"):
            flags["P2+agree_low"].append(i)
            flags["P4"].append(i)
        if low_a != low_b:
            flags["P5"].append(i)
    return flags


def matched_cutoff(
    conf_a: Sequence[float], cutoff_a: float, conf_b: Sequence[float]
) -> float:
    """The cutoff for B (flag below it) that flags as many B words as `cutoff_a` flags A words."""
    target = sum(1 for c in conf_a if c < cutoff_a)
    ordered = sorted(conf_b)
    if not ordered:
        return cutoff_a  # nothing to match against
    best, best_gap = ordered[0], None
    for value in sorted(set(ordered)):
        gap = abs(bisect_left(ordered, value) - target)
        if best_gap is None or gap < best_gap:
            best, best_gap = value, gap
    return best


# ---------------------------------------------------------------------------------- windows


def review_windows(
    spans: Sequence[tuple[float, float]],
    flagged: Iterable[int],
    context: int = CONTEXT_WORDS,
    gap: float = MERGE_GAP_SECONDS,
) -> list[tuple[float, float]]:
    """Merged review windows: each flagged word plus `context` words either side; merge at gaps up to `gap` s."""
    last = len(spans) - 1
    raw: list[tuple[float, float]] = []
    for i in flagged:
        start = spans[max(0, i - context)][0]
        end = max(start, spans[min(last, i + context)][1])
        raw.append((start, end))
    raw.sort()
    merged: list[tuple[float, float]] = []
    for start, end in raw:
        if merged and start - merged[-1][1] <= gap + _EPS:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


@dataclass(frozen=True)
class Surface:
    """How much audio a set of flagged positions asks a reviewer to listen to.

    Attributes:
        flagged (int): Number of distinct flagged positions.
        windows (int): Number of merged review windows.
        covered_seconds (float): Total length of those windows in seconds.
        percent (float): `covered_seconds` as a percentage of the recording length (0 when that length is not positive).
        listen_minutes (float): Minutes of listening at `PLAYBACK_SPEED`.
    """

    flagged: int
    windows: int
    covered_seconds: float
    percent: float
    listen_minutes: float


def surface(
    spans: Sequence[tuple[float, float]], flagged: Sequence[int], total_seconds: float
) -> Surface:
    """Review burden of one flagged set: its merged windows, covered seconds and listening time.

    Args:
        spans (Sequence[tuple[float, float]]): (start, end) seconds of every position.
        flagged (Sequence[int]): Indices into `spans` of the positions sent to review; repeats are counted once.
        total_seconds (float): Recording length the percentage is taken over.

    Returns:
        Surface: The counts and durations, with `percent` 0.0 when `total_seconds` is not positive.
    """

    windows = review_windows(spans, flagged)
    covered = sum(end - start for start, end in windows)
    percent = 100.0 * covered / total_seconds if total_seconds > 0 else 0.0
    return Surface(
        len(set(flagged)),
        len(windows),
        covered,
        percent,
        covered / PLAYBACK_SPEED / 60.0,
    )


def position_spans(positions: Sequence[Position]) -> list[tuple[float, float]]:
    """(start, end) of every position, the input of `review_windows`."""
    return [(p.start, p.end) for p in positions]


def window_covers(
    windows: Sequence[tuple[float, float]], start: float, end: float
) -> bool:
    """True when one merged window contains [start, end] entirely."""
    k = bisect_left(windows, (start + _EPS, math.inf)) - 1
    return k >= 0 and windows[k][0] <= start + _EPS and end <= windows[k][1] + _EPS


# ----------------------------------------------------------------------------------- terms

FUNCTION_WORDS = frozenset(
    [
        "a",
        "an",
        "the",
        "of",
        "on",
        "in",
        "to",
        "and",
        "or",
        "is",
        "it",
        "as",
        "at",
        "be",
        "by",
        "do",
        "go",
        "he",
        "i",
        "if",
        "me",
        "my",
        "no",
        "so",
        "we",
        "us",
        "up",
        "am",
        "are",
        "was",
        "were",
        "been",
        "has",
        "had",
        "have",
        "but",
        "for",
        "not",
        "you",
        "your",
        "she",
        "her",
        "his",
        "its",
        "our",
        "out",
        "can",
        "could",
        "will",
        "would",
        "shall",
        "should",
        "may",
        "might",
        "must",
        "one",
        "two",
        "this",
        "that",
        "then",
        "than",
        "them",
        "they",
        "what",
        "when",
        "who",
        "why",
        "how",
        "all",
        "any",
        "yes",
        "yeah",
        "okay",
        "right",
        "well",
        "now",
        "just",
        "from",
        "with",
        "into",
        "there",
        "here",
        "also",
        "very",
        "more",
        "most",
        "some",
        "such",
        "only",
        "over",
        "under",
        "again",
        "about",
        "after",
        "before",
        "per",
        "does",
        "did",
    ]
)
# Short list of common words that stand in for a listed term in the 2026-12 transcripts. In-sample: it was read off
# known problems in this one meeting, so it measures what a watch list could do, not how a general one would.
DEFAULT_TWINS: Mapping[str, str] = {
    "safe": "SAIF",
    "safes": "SAIF",
    "cain": "Kane",
    "kain": "Kane",
    "center": "Steiner",
}


def phonetic_key(word: str) -> str:
    """A rough consonant skeleton: sound-alikes such as safe/saif or kane/cain share a key. Not Metaphone."""
    s = re.sub(r"[^a-z]", "", word.lower())
    if not s:
        return ""
    for src, dst in (
        ("mac", "mk"),
        ("mc", "mk"),
        ("ph", "f"),
        ("ck", "k"),
        ("dg", "j"),
        ("wh", "w"),
        ("sch", "sk"),
    ):
        s = (
            s.replace(src, dst)
            if not s.startswith(src)
            else dst + s[len(src) :].replace(src, dst)
        )
    for prefix in ("kn", "gn", "wr", "pn"):
        if s.startswith(prefix):
            s = s[1:]
            break
    s = s.replace("gh", "").replace("x", "ks").replace("q", "k").replace("z", "s")
    s = re.sub(r"c(?=[eiy])", "s", s).replace("c", "k")
    head = "A" if s[0] in "aeiouy" else ""
    body = s[1:] if head else s
    first = "" if head else s[0]
    rest = re.sub(r"[aeiouyh]", "", body)
    key = head + first + rest if not head else head + rest
    return re.sub(r"(.)\1+", r"\1", key)


@dataclass(frozen=True)
class TermHit:
    """One place where a transcript matches a listed term, exactly or as a near variant.

    Attributes:
        term (str): The listed term that was searched for.
        first (int): Index of the first matching token (inclusive).
        last (int): Index of the last matching token (inclusive).
        kind (str): "exact" or "variant".
        text (str): The matching tokens' text joined by spaces.
        method (str): How the match was made: "exact", "fuzzy", "phonetic" or "fuzzy+phonetic".
        score (float): Match score between 0 and 1.
        start (float): Start time in seconds of the first matching token.
        end (float): Latest end time in seconds among the matching tokens.
        confidence (float): Lowest token confidence among the matching tokens.
    """

    term: str
    first: int  # token index range, inclusive
    last: int
    kind: str  # exact | variant
    text: str
    method: str  # exact | fuzzy | phonetic | fuzzy+phonetic
    score: float
    start: float
    end: float
    confidence: float


class TokenIndex:
    """Token list with cached n-gram lookups, shared by every term search on one transcript.

    Args:
        tokens (Sequence[Token]): The transcript's comparison tokens; the index starts with empty n-gram and
            `find_term` result caches.
    """

    def __init__(self, tokens: Sequence[Token]) -> None:

        self.tokens = tokens
        self._grams: dict[int, dict[tuple[str, ...], list[int]]] = {}
        self.found: dict[
            tuple[str, float], list[TermHit]
        ] = {}  # find_term results, by (term, fuzzy_min)

    def grams(self, n: int) -> dict[tuple[str, ...], list[int]]:
        """Where each run of `n` consecutive token texts occurs; computed once per `n` and then cached.

        Args:
            n (int): Length of the runs.

        Returns:
            dict[tuple[str, ...], list[int]]: A mapping from a tuple of `n` token texts to the ascending start indices where that run occurs.
        """

        if n not in self._grams:
            found: dict[tuple[str, ...], list[int]] = {}
            texts = [t.text for t in self.tokens]
            for i in range(len(texts) - n + 1):
                found.setdefault(tuple(texts[i : i + n]), []).append(i)
            self._grams[n] = found
        return self._grams[n]


def term_tokens(term: str) -> list[str]:
    """A term normalised exactly like transcript words."""
    return [t.text for t in normalize_words([Word(term, 0.0, 0.0, 1.0)])]


def _stem(word: str) -> str:
    """The word without a plural s (when longer than 3 letters), spelled the way it sounds for c, ck and ph."""
    base = word[:-1] if len(word) > 3 and word.endswith("s") else word
    return base.replace("ph", "f").replace("ck", "k").replace("c", "k")


def _stem_key(word: str) -> str:
    """The phonetic key of a word's stem (see `_stem` and `phonetic_key`).

    Args:
        word (str): A lower-case word.

    Returns:
        str: The consonant skeleton of the word with a plural "s" removed and c, ck and ph spelled as they sound.
    """

    return phonetic_key(_stem(word))


# Words that end a spoken phrase without belonging to a name: a split match may not stop on one of these.
CONNECTIVES = frozenset(
    [
        "and",
        "or",
        "of",
        "the",
        "a",
        "an",
        "to",
        "in",
        "on",
        "at",
        "for",
        "by",
        "so",
        "but",
        "is",
        "as",
        "it",
        "if",
        "be",
        "we",
    ]
)


def _sounds_alike(x: str, y: str, ratio: float, *, single: bool) -> bool:
    """The phonetic test: same consonant skeleton and lengths within 60%, plus, for a lone-word term, spelling
    that is close once plurals and c/k are ignored (ratio of the stems, or of the words as spoken, at least 0.6; the
    plain ratio keeps purrs and pairs for PERS, whose stem "per" would otherwise drop them).

    The skeleton alone matches keen, kin and ken to Kane, and pure to PERS; the stem ratio keeps those out while
    leaving kain, ones, pre and peer in. It cannot tell pro from pre (the same ratio to PERS), so "pro" stays a
    candidate: the precision breakdown, not this rule, shows how often such a candidate is just an English word.
    """
    if not (
        len(x) >= 3
        and len(y) >= 3
        and _stem_key(x) == _stem_key(y)
        and ratio >= 0.5
        and min(len(x), len(y)) >= 0.6 * max(len(x), len(y))
    ):
        return False
    if not single:
        return True
    return (
        max(_similarity(_stem(x), _stem(y)), ratio) >= 0.6
    )  # the unstemmed pair too: purrs for PERS


# Letters that sound alike enough to be confused (the Soundex groups); r is left out because a spoken "r" after a
# vowel is often not heard or not written (opeb for OPERF), and vowels, h, w and y carry no consonant.
_SOUND_CLASS = {
    **dict.fromkeys("bfpv", "1"),
    **dict.fromkeys("cgjkqsxz", "2"),
    **dict.fromkeys("dt", "3"),
    "l": "4",
    **dict.fromkeys("mn", "5"),
}


def _sound_classes(word: str) -> str:
    """The word's consonants as sound classes, r, vowels, h, w and y dropped, repeats collapsed (opeb and operf: 11)."""
    return re.sub(r"(.)\1+", r"\1", "".join(_SOUND_CLASS.get(ch, "") for ch in word))


def _shares_stem_prefix(x: str, y: str, ratio: float) -> bool:
    """A lone term of 5 or more letters and a word that start alike, are about as long and have the same consonant
    sound classes: opeb for OPERF. Open, larger and however (also close in spelling) have other classes and stay out."""
    return (
        len(y) >= 5
        and x[:3] == y[:3]
        and abs(len(x) - len(y)) <= 1
        and ratio >= 0.6
        and _sound_classes(x) == _sound_classes(y)
    )


def _word_alike(
    x: str, y: str, fuzzy_min: float, *, single: bool
) -> tuple[str, float] | None:
    """How a transcript word relates to a listed word: ("exact"|"fuzzy"|"phonetic"|"fuzzy+phonetic", score) or None.

    Fuzzy: difflib ratio on the letters at least `fuzzy_min`. Phonetic: see `_sounds_alike` (the same consonant
    skeleton, a ratio of at least 0.5 and the shorter word at least 60% as long as the longer; a lone-word term
    also needs close stems). A lone-word term is held to more on the fuzzy route too: the
    same first letter (or the same skeleton), a length within a quarter, and, for 4 letters or fewer, a ratio of at
    least 0.8.
    """
    if x == y:
        return "exact", 1.0
    if len(x) < 2 or len(y) < 2:
        return None
    ratio = _similarity(x, y)
    phon = _sounds_alike(x, y, ratio, single=single)
    fuzzy = ratio >= fuzzy_min
    if single and fuzzy and not phon:
        fuzzy = (
            x[0] == y[0]
            and abs(len(x) - len(y)) <= max(1, int(0.25 * len(y)))
            and (len(y) > 4 or ratio >= 0.8)
        )
    if single and not (fuzzy or phon) and _shares_stem_prefix(x, y, ratio):
        return "fuzzy", ratio
    if not (fuzzy or phon):
        return None
    return (
        "fuzzy+phonetic" if fuzzy and phon else "fuzzy" if fuzzy else "phonetic"
    ), max(ratio, 0.8 if phon else 0.0)


def _gram_matches(
    gram: Sequence[str], want: Sequence[str], fuzzy_min: float
) -> tuple[str, float] | None:
    """Whether a run of transcript words is a near variant of the term's words (None when it is not)."""
    if all(g in FUNCTION_WORDS for g in gram):
        return None
    joined, cat = "".join(gram), "".join(want)
    if len(gram) != len(want):
        # A different number of words (a split or joined compound): compare the letters, and ask for more.
        if (
            len(joined) < 3
            or joined[0] != cat[0]
            or abs(len(joined) - len(cat)) > max(2, int(0.3 * len(cat)))
        ):
            return None
        ratio = _similarity(joined, cat)
        if ratio >= max(fuzzy_min, 0.85):
            return "fuzzy", ratio
        if (
            ratio >= 0.6
            and len(cat) >= 4
            and phonetic_key(joined) == phonetic_key(cat)
            and gram[-1] not in CONNECTIVES
        ):
            return "phonetic", 0.8
        return None
    allowed = 1 if len(want) >= 4 else 0
    misses = 0
    found: list[tuple[str, float]] = []
    for g, w in zip(gram, want, strict=True):
        m = _word_alike(g, w, fuzzy_min, single=len(want) == 1)
        if m is None:
            misses += 1
            if misses > allowed:
                return None
        elif m[0] != "exact":
            found.append(m)
    if not found:
        return None
    methods = {m[0] for m in found}
    method = next(iter(methods)) if len(methods) == 1 else "fuzzy+phonetic"
    return method, min(m[1] for m in found)


def find_term(
    tokens: Sequence[Token] | TokenIndex, term: str, fuzzy_min: float = 0.75
) -> list[TermHit]:
    """Exact and near-variant occurrences of one listed term.

    Exact: the same normalised tokens, or tokens whose letters concatenate to the term's ("Wilsonbody").
    Variant: a run of the term's own length whose words are each alike the term's words (see `_word_alike`; a term
    of four or more words may miss one), or a run one word shorter or longer whose letters are at least 0.85
    similar when joined. Runs made only of function words never count. Overlapping candidates are resolved in
    favour of exact, then the higher score.
    """
    index = tokens if isinstance(tokens, TokenIndex) else TokenIndex(tokens)
    if (term, fuzzy_min) in index.found:
        return index.found[(term, fuzzy_min)]
    want = term_tokens(term)
    if not want:
        return []
    cat = "".join(want)
    candidates: list[
        tuple[int, float, int, int, str, str]
    ] = []  # exact?, score, first, last, method, text
    for n in sorted({max(1, len(want) - 1), len(want), len(want) + 1}):
        for gram, starts in index.grams(n).items():
            if list(gram) == want or "".join(gram) == cat:
                method, score, exact = "exact", 1.0, 1
            else:
                matched = _gram_matches(gram, want, fuzzy_min)
                if matched is None:
                    continue
                (method, score), exact = matched, 0
            candidates.extend(
                (exact, score, first, first + n - 1, method, " ".join(gram))
                for first in starts
            )
    candidates.sort(key=lambda c: (-c[0], -c[1], c[2], c[3] - c[2]))
    taken: set[int] = set()
    hits: list[TermHit] = []
    for exact, score, first, last, method, text in candidates:
        span = range(first, last + 1)
        if any(k in taken for k in span):
            continue
        taken.update(span)
        window = index.tokens[first : last + 1]
        hits.append(
            TermHit(
                term,
                first,
                last,
                "exact" if exact else "variant",
                text,
                method,
                score,
                window[0].start,
                max(t.end for t in window),
                min(t.confidence for t in window),
            )
        )
    index.found[(term, fuzzy_min)] = sorted(hits, key=lambda h: h.first)
    return index.found[(term, fuzzy_min)]


def load_term_groups(paths: Iterable[Path]) -> dict[str, str]:
    """Terms by group. A line `## name` starts a group (default "g"); `#` lines are comments; first file wins."""
    groups: dict[str, str] = {}
    for path in paths:
        if not path.is_file():
            continue
        group = "g"
        for raw_line in path.read_text().splitlines():
            line = raw_line.strip()
            if line.startswith("##"):
                group = line.lstrip("#").strip() or "g"
            elif line and not line.startswith("#"):
                groups.setdefault(line, group)
    return groups


# ----------------------------------------------------------------------------- term events


@dataclass(frozen=True)
class TermEvent:
    """One place where a listed term was found by either vendor, with what each vendor wrote there."""

    term: str
    lo: int  # position range, inclusive
    hi: int
    outcome: str  # both_exact | one_exact | both_same_nonterm | both_different
    exact_side: str | None
    a_render: str
    b_render: str
    a_exact: bool
    b_exact: bool
    start: float
    end: float
    n_term_tokens: int


def _position_maps(
    positions: Sequence[Position],
) -> tuple[dict[int, int], dict[int, int]]:
    """Which position holds each token.

    Args:
        positions (Sequence[Position]): The aligned positions.

    Returns:
        tuple[dict[int, int], dict[int, int]]: Two mappings, for side A and side B, from a token's index to the index of the position that holds it.
    """

    a_map: dict[int, int] = {}
    b_map: dict[int, int] = {}
    for i, p in enumerate(positions):
        for t in p.a:
            a_map[t.index] = i
        for t in p.b:
            b_map[t.index] = i
    return a_map, b_map


def term_events(
    positions: Sequence[Position],
    a_tokens: Sequence[Token],
    b_tokens: Sequence[Token],
    terms: Iterable[str],
    fuzzy_min: float = 0.75,
    indexes: tuple[TokenIndex, TokenIndex] | None = None,
) -> list[TermEvent]:
    """Term occurrences from either vendor, merged by overlapping aligned position, with each side's rendering."""
    a_map, b_map = _position_maps(positions)
    ia, ib = indexes or (TokenIndex(a_tokens), TokenIndex(b_tokens))
    events: list[TermEvent] = []
    for term in terms:
        ranges: list[tuple[int, int, str, bool]] = []
        for side, index, pmap in (("a", ia, a_map), ("b", ib, b_map)):
            ranges.extend(
                (pmap[h.first], pmap[h.last], side, h.kind == "exact")
                for h in find_term(index, term, fuzzy_min)
            )
        ranges.sort()
        clusters: list[list[tuple[int, int, str, bool]]] = []
        for r in ranges:
            if clusters and r[0] <= max(x[1] for x in clusters[-1]):
                clusters[-1].append(r)
            else:
                clusters.append([r])
        for cluster in clusters:
            lo, hi = min(x[0] for x in cluster), max(x[1] for x in cluster)
            a_exact = any(x[2] == "a" and x[3] for x in cluster)
            b_exact = any(x[2] == "b" and x[3] for x in cluster)
            a_render = " ".join(t.text for p in positions[lo : hi + 1] for t in p.a)
            b_render = " ".join(t.text for p in positions[lo : hi + 1] for t in p.b)
            if a_exact and b_exact:
                outcome = "both_exact"
            elif a_exact or b_exact:
                outcome = "one_exact"
            else:
                outcome = (
                    "both_same_nonterm" if a_render == b_render else "both_different"
                )
            events.append(
                TermEvent(
                    term,
                    lo,
                    hi,
                    outcome,
                    "a"
                    if a_exact and not b_exact
                    else "b"
                    if b_exact and not a_exact
                    else None,
                    a_render,
                    b_render,
                    a_exact,
                    b_exact,
                    min(p.start for p in positions[lo : hi + 1]),
                    max(p.end for p in positions[lo : hi + 1]),
                    len(term_tokens(term)),
                )
            )
    return sorted(events, key=lambda e: (e.lo, e.term))


def dedupe_events(events: Iterable[TermEvent]) -> list[TermEvent]:
    """One event per place: where listed terms overlap ("Wickizer" inside "Scott Wickizer") keep the longest term."""
    kept: list[TermEvent] = []
    taken: list[tuple[int, int]] = []
    for e in sorted(events, key=lambda e: (-e.n_term_tokens, e.lo, e.term)):
        if any(e.lo <= hi and lo <= e.hi for lo, hi in taken):
            continue
        taken.append((e.lo, e.hi))
        kept.append(e)
    return sorted(kept, key=lambda e: (e.lo, e.term))


def event_cell(
    positions: Sequence[Position], event: TermEvent, cutoff_a: float, cutoff_b: float
) -> str:
    """The 2x2 cell of a term event, taken over every position the event spans.

    Args:
        positions (Sequence[Position]): The aligned positions.
        event (TermEvent): The term event; its `lo` to `hi` positions are inspected.
        cutoff_a (float): Confidence cutoff for side A.
        cutoff_b (float): Confidence cutoff for side B.

    Returns:
        str: "agree" only if all spanned positions match, otherwise "disagree", then "_high" only if all are high
        confidence, otherwise "_low".
    """

    span = positions[event.lo : event.hi + 1]
    agree = all(p.kind == "match" for p in span)
    high = all(is_high(p, cutoff_a, cutoff_b) for p in span)
    return f"{'agree' if agree else 'disagree'}_{'high' if high else 'low'}"


def event_in_flagged(event: TermEvent, flagged: Sequence[int]) -> bool:
    """Whether any flagged position falls inside the event's position range.

    Args:
        event (TermEvent): The term event.
        flagged (Sequence[int]): Flagged position indices in ascending order.

    Returns:
        bool: True when some flagged index lies between `event.lo` and `event.hi`, inclusive.
    """

    k = bisect_left(flagged, event.lo)
    return k < len(flagged) and flagged[k] <= event.hi


@dataclass(frozen=True)
class TermWatch:
    """Positions a term-watch rule flags, kept in two parts that must be reported apart.

    `variants`: near-variants of a listed term found by the matcher. They are the same positions the term search
    reports as candidates, so they cannot say how many real mis-hearings the watch finds (the matcher agreeing with
    itself is not recall), and the matcher's tightening was tuned on this meeting's known confusions. Only the extra
    review seconds they cost mean anything here; recall needs a human-labelled sample. `twins`: positions holding a
    word of the twin list, which was read off known confusions in this one meeting, so any catch rate it earns is
    in-sample (circular). `union` is both.
    """

    variants: list[int]
    twins: list[int]

    @property
    def union(self) -> list[int]:
        """Positions flagged by either part."""
        return sorted(set(self.variants) | set(self.twins))


def term_watch(
    positions: Sequence[Position],
    a_tokens: Sequence[Token],
    b_tokens: Sequence[Token],
    terms: Iterable[str],
    twins: Mapping[str, str] = DEFAULT_TWINS,
    fuzzy_min: float = 0.75,
    indexes: tuple[TokenIndex, TokenIndex] | None = None,
) -> TermWatch:
    """Positions a "term watch" rule flags: near-variants of a listed term (not the exact term) and twin words."""
    a_map, b_map = _position_maps(positions)
    ia, ib = indexes or (TokenIndex(a_tokens), TokenIndex(b_tokens))
    from_variants: set[int] = set()
    for term in terms:
        for index, pmap in ((ia, a_map), (ib, b_map)):
            for h in find_term(index, term, fuzzy_min):
                if h.kind == "variant":
                    from_variants.update(pmap[k] for k in range(h.first, h.last + 1))
    from_twins = {
        i for i, p in enumerate(positions) if any(t.text in twins for t in p.a + p.b)
    }
    return TermWatch(sorted(from_variants), sorted(from_twins))


def term_watch_positions(
    positions: Sequence[Position],
    a_tokens: Sequence[Token],
    b_tokens: Sequence[Token],
    terms: Iterable[str],
    twins: Mapping[str, str] = DEFAULT_TWINS,
    fuzzy_min: float = 0.75,
    indexes: tuple[TokenIndex, TokenIndex] | None = None,
) -> list[int]:
    """The union of `term_watch` (variant part and twin part). Prefer `term_watch`, which keeps them apart."""
    return term_watch(
        positions, a_tokens, b_tokens, terms, twins, fuzzy_min, indexes
    ).union


# ------------------------------------------------------------------ risk tokens, speakers, sample


def _risk_flags(p: Position, name_vocab: frozenset[str]) -> set[str]:
    """The risk kinds present at one position.

    Args:
        p (Position): The aligned position.
        name_vocab (frozenset[str]): Lower-case words of listed people and organisations.

    Returns:
        set[str]: A subset of "proper_name" (a capitalised token or a token in `name_vocab`), "digit", "dollar" and "percent".
    """

    tokens = p.a + p.b
    flags: set[str] = set()
    if any(t.capitalised or t.text in name_vocab for t in tokens):
        flags.add("proper_name")
    if any(re.search(r"\d", t.text) for t in tokens):
        flags.add("digit")
    if any(t.money for t in tokens):
        flags.add("dollar")
    if any(t.percent for t in tokens):
        flags.add("percent")
    return flags


def risk_table(
    positions: Sequence[Position],
    name_vocab: Iterable[str],
    cutoff_a: float,
    cutoff_b: float,
    total_seconds: float,
) -> Row:
    """Disagreement rate, low-confidence rate and always-review surface for name, digit, dollar and percent tokens."""
    vocab = frozenset(name_vocab)
    members: dict[str, list[int]] = {
        "proper_name": [],
        "digit": [],
        "dollar": [],
        "percent": [],
        "any_risk": [],
    }
    for i, p in enumerate(positions):
        flags = _risk_flags(p, vocab)
        for f in flags:
            members[f].append(i)
        if flags:
            members["any_risk"].append(i)
    spans = position_spans(positions)
    out: Row = {}
    for name, idx in members.items():
        n = len(idx)
        disagree = sum(1 for i in idx if positions[i].kind != "match")
        low = sum(1 for i in idx if not is_high(positions[i], cutoff_a, cutoff_b))
        s = surface(spans, idx, total_seconds)
        out[name] = {
            "positions": n,
            "disagree": disagree,
            "disagree_rate": disagree / n if n else 0.0,
            "low": low,
            "low_rate": low / n if n else 0.0,
            "windows": s.windows,
            "covered_seconds": s.covered_seconds,
            "percent": s.percent,
            "listen_minutes": s.listen_minutes,
        }
    return out


def speaker_table(
    positions: Sequence[Position], cutoff_a: float, cutoff_b: float
) -> Row:
    """Per speaker of side A: positions, disagreement and low-confidence counts, and B's majority speaker."""
    rows: Row = {}
    b_speakers: dict[str, Counter[str]] = {}
    for p in positions:
        owner = (p.a[0].speaker if p.a else None) or "(none)"
        row = rows.setdefault(owner, {"positions": 0, "disagree": 0, "low": 0})
        row["positions"] += 1
        row["disagree"] += p.kind != "match"
        row["low"] += not is_high(p, cutoff_a, cutoff_b)
        if p.a and p.b and p.b[0].speaker is not None:
            b_speakers.setdefault(owner, Counter())[p.b[0].speaker] += 1
    for owner, row in rows.items():
        row["disagree_rate"] = row["disagree"] / row["positions"]
        row["low_rate"] = row["low"] / row["positions"]
        counter = b_speakers.get(owner)
        if counter:
            speaker, count = counter.most_common(1)[0]
            row["b_majority"], row["b_share"] = speaker, count / sum(counter.values())
        else:
            row["b_majority"], row["b_share"] = None, None
    return rows


_MT_SIZE = 624
_MT_SHIFT = 397
_MT_MASK = 0xFFFFFFFF
_MT_UPPER = 0x80000000
_MT_LOWER = 0x7FFFFFFF
_MT_MATRIX_A = 0x9908B0DF


def _mt_words(seed: int) -> Iterator[int]:
    """The 32-bit outputs of the Mersenne Twister that `random.Random(seed)` is built on, without `random`.

    The audit sample is only a reproducible selection for later human labelling, never anything secret, so it does
    not need a cryptographic generator. It does need the same sample for the same seed as earlier runs gave, which
    is what the standard library's MT19937 produces when seeded with an int (`init_by_array` over the 32-bit words
    of the absolute value, least significant first); this repeats those steps exactly.

    Args:
        seed (int): Integer seed; only its absolute value matters.

    Yields:
        int: The next tempered output, from 0 to 2**32 - 1.
    """
    state = [0] * _MT_SIZE
    state[0] = 19650218
    for k in range(1, _MT_SIZE):
        state[k] = (1812433253 * (state[k - 1] ^ (state[k - 1] >> 30)) + k) & _MT_MASK
    key: list[int] = []
    rest = abs(seed)
    while rest:
        key.append(rest & _MT_MASK)
        rest >>= 32
    key = key or [0]
    i, j = 1, 0
    for _ in range(max(_MT_SIZE, len(key))):
        mixed = state[i] ^ ((state[i - 1] ^ (state[i - 1] >> 30)) * 1664525)
        state[i] = (mixed + key[j] + j) & _MT_MASK
        i, j = i + 1, j + 1
        if i >= _MT_SIZE:
            state[0] = state[_MT_SIZE - 1]
            i = 1
        if j >= len(key):
            j = 0
    for _ in range(_MT_SIZE - 1):
        mixed = state[i] ^ ((state[i - 1] ^ (state[i - 1] >> 30)) * 1566083941)
        state[i] = (mixed - i) & _MT_MASK
        i += 1
        if i >= _MT_SIZE:
            state[0] = state[_MT_SIZE - 1]
            i = 1
    state[0] = _MT_UPPER
    while True:
        for k in range(_MT_SIZE):
            y = (state[k] & _MT_UPPER) | (state[(k + 1) % _MT_SIZE] & _MT_LOWER)
            twist = _MT_MATRIX_A if y & 1 else 0
            state[k] = state[(k + _MT_SHIFT) % _MT_SIZE] ^ (y >> 1) ^ twist
        for word in state:
            y = word ^ (word >> 11)
            y ^= (y << 7) & 0x9D2C5680
            y ^= (y << 15) & 0xEFC60000
            yield y ^ (y >> 18)


def _mt_getrandbits(words: Iterator[int], k: int) -> int:
    """An integer of `k` random bits from 32-bit outputs, the first output being the low word.

    Args:
        words (Iterator[int]): Source of 32-bit outputs, such as `_mt_words`.
        k (int): Number of bits wanted, at least 1.

    Returns:
        int: An integer from 0 to 2**k - 1; a final partial word keeps its top bits.
    """
    value, shift = 0, 0
    while k > 0:
        word = next(words)
        if k < 32:
            word >>= 32 - k
        value |= word << shift
        shift += 32
        k -= 32
    return value


def _mt_shuffle(words: Iterator[int], items: list[int]) -> None:
    """Shuffle `items` in place, last index first (Fisher-Yates), as `random.Random.shuffle` does.

    Each swap partner is drawn by rejection sampling on the bit length of the bound, as the standard library does.

    Args:
        words (Iterator[int]): Source of 32-bit outputs, such as `_mt_words`; consumed as the shuffle draws.
        items (list[int]): The list to reorder.
    """
    for i in reversed(range(1, len(items))):
        bound = i + 1
        k = bound.bit_length()
        j = _mt_getrandbits(words, k)
        while j >= bound:
            j = _mt_getrandbits(words, k)
        items[i], items[j] = items[j], items[i]


def audit_sample(
    positions: Sequence[Position],
    cutoff_a: float,
    cutoff_b: float,
    per_cell: int = 10,
    seed: int = 20261220,
) -> dict[str, list[Row]]:
    """A seeded stratified sample: `per_cell` non-overlapping windows for each cell, for later human labelling.

    Only transcript text (the vendors' own words) and numbers are written. Rarer cells choose first, so they
    are not starved by windows already taken for the larger cells.
    """
    words = _mt_words(seed)
    by_cell: dict[str, list[int]] = {c: [] for c in CELLS}
    for i, p in enumerate(positions):
        by_cell[cell_of(p, cutoff_a, cutoff_b)].append(i)
    taken: list[tuple[float, float]] = []
    chosen: dict[str, list[Row]] = {c: [] for c in CELLS}
    last = len(positions) - 1
    for cell in sorted(CELLS, key=lambda c: len(by_cell[c])):
        pool = list(by_cell[cell])
        _mt_shuffle(words, pool)
        for i in pool:
            if len(chosen[cell]) >= per_cell:
                break
            lo, hi = max(0, i - CONTEXT_WORDS), min(last, i + CONTEXT_WORDS)
            start, end = (
                positions[lo].start,
                max(positions[lo].start, positions[hi].end),
            )
            if any(
                start < t_end + MERGE_GAP_SECONDS and t_start < end + MERGE_GAP_SECONDS
                for t_start, t_end in taken
            ):
                continue
            taken.append((start, end))
            window = positions[lo : hi + 1]
            chosen[cell].append(
                {
                    "start": round(start, 3),
                    "end": round(end, 3),
                    "a_text": " ".join(t.raw for q in window for t in q.a),
                    "b_text": " ".join(t.raw for q in window for t in q.b),
                }
            )
        chosen[cell].sort(key=lambda r: r["start"])
    return chosen


# ------------------------------------------------------------------------------ the analysis

DEFAULT_EL = "elevenlabs-scribe-v3-native"
DEFAULT_OPENROUTER = "elevenlabs-scribe-v2"
DEFAULT_DG_RUNS = ("deepgram-nova-3", "deepgram-nova-3-book")
DEFAULT_DURATION = 7224.372
# Review windows (count, covered seconds) measured on the study recording by an earlier standalone analysis
# of the same windows-and-merge method: one vendor alone, flagged below 0.90 confidence.
# #ASSUME: those figures are right for the study recording only. #VERIFY: the self-check compares them
# against this module's output on that recording; do not expect them to hold for any other audio.
SELF_CHECK_EXPECTED = {
    DEFAULT_OPENROUTER: (265, 978.0),
    "deepgram-nova-3": (464, 2414.5),
    DEFAULT_EL: (326, 1157.2),
}
TWIN_SECTION_LIMIT = 3


def resolve_duration(
    requested: float | None, last_end: float
) -> tuple[float, str, list[str]]:
    """The recording length the percentages are taken over: (seconds, where it came from, warnings).

    An explicit request wins. Otherwise the 2026-12 meeting's length is used when the last word ends within 5% of
    it (so the percentages stay comparable with the earlier analysis), and a warning says so, because a different
    recording of about that length would silently take the same denominator; any other recording takes the end of
    its last word.
    """
    if requested is not None:
        warnings = (
            [
                (
                    f"duration {requested:g} s is shorter than the last word ({last_end:.1f} s); "
                    "percentages can exceed 100"
                )
            ]
            if requested < last_end
            else []
        )
        return requested, "argument", warnings
    if 0.95 * DEFAULT_DURATION <= last_end <= DEFAULT_DURATION:
        source = (
            f"default for the 2026-12 meeting ({DEFAULT_DURATION} s); last word ends at "
            f"{last_end:.1f} s"
        )
        warning = (
            f"duration defaulted to the 2026-12 meeting's {DEFAULT_DURATION} s because the last word ends at "
            f"{last_end:.1f} s ({100 * last_end / DEFAULT_DURATION:.1f}% of it); if this is a different "
            "recording, pass --duration"
        )
        return DEFAULT_DURATION, source, [warning]
    return last_end, f"derived from last word end ({last_end:.1f} s)", []


def _read_json(path: Path) -> JSON:
    """Read and parse a JSON file.

    Args:
        path (Path): The file to read.

    Returns:
        JSON: The parsed JSON value.
    """

    return json.loads(path.read_text())


def load_run_words(root: Path, run_id: str) -> list[Word]:
    """Words of a full run under results/full/<run_id>/raw (read only); format chosen by the run id.

    Args:
        root (Path): Directory that holds ``results/full``.
        run_id (str): Name of the run; ``deepgram*`` is read as Deepgram, ``*-native`` as native ElevenLabs Scribe, and
            anything else as the chunked OpenRouter Scribe run.

    Returns:
        list[Word]: The words of the run, in the order the vendor gave them.

    Raises:
        FileNotFoundError: If the run's ``raw`` directory does not exist.
    """
    raw_dir = root / "results" / "full" / run_id / "raw"
    if not raw_dir.is_dir():
        msg = f"no results for {run_id} under {raw_dir}"
        raise FileNotFoundError(msg)
    if run_id.startswith("deepgram"):
        return load_deepgram_words(_read_json(raw_dir / "part-000.json"))
    if run_id.endswith("-native"):
        return load_elevenlabs_native_words(_read_json(raw_dir / "part-000.json"))
    return load_openrouter_elevenlabs_words(raw_dir)


def self_check(
    words_by_run: Mapping[str, Sequence[Word]], cutoff: float = 0.90
) -> list[Row]:
    """One vendor alone: windows and covered seconds for words below `cutoff`, against the earlier analysis."""
    rows: list[Row] = []
    for run_id, words in words_by_run.items():
        spans = [(w.start, w.end) for w in words]
        flagged = [i for i, w in enumerate(words) if w.confidence < cutoff]
        windows = review_windows(spans, flagged)
        covered = sum(e - s for s, e in windows)
        expected = SELF_CHECK_EXPECTED.get(run_id)
        rows.append(
            {
                "run": run_id,
                "words": len(words),
                "flagged": len(flagged),
                "windows": len(windows),
                "covered_seconds": round(covered, 1),
                "expected_windows": expected[0] if expected else None,
                "expected_seconds": expected[1] if expected else None,
                "reproduced": bool(
                    expected
                    and expected[0] == len(windows)
                    and abs(expected[1] - covered) < 0.06
                ),
            }
        )
    return rows


def name_vocab(groups: Mapping[str, str]) -> frozenset[str]:
    """Lower-case words of the listed people and organisations, used to tell a proper-name disagreement."""
    vocab: set[str] = set()
    for term, group in groups.items():
        if group in ("people", "organisations"):
            vocab.update(t for t in term_tokens(term) if len(t) > 2)
    return frozenset(vocab)


def _surface_dict(s: Surface) -> Row:
    """A `Surface` as a plain dict for tables.json.

    Args:
        s (Surface): The surface to convert.

    Returns:
        Row: The five fields, with covered seconds and listening minutes rounded to 0.1 and the percentage to 0.01.
    """

    return {
        "flagged": s.flagged,
        "windows": s.windows,
        "covered_seconds": round(s.covered_seconds, 1),
        "percent": round(s.percent, 2),
        "listen_minutes": round(s.listen_minutes, 1),
    }


def _watched(
    base: Row,
    spans: Sequence[tuple[float, float]],
    flagged: Sequence[int],
    extra: Sequence[int],
    total: float,
) -> Row:
    """The surface of a policy's flagged positions together with extra watched positions, and the cost of the extras.

    Args:
        base (Row): The policy's own surface dict (from `_surface_dict`), the reference for the extra cost.
        spans (Sequence[tuple[float, float]]): (start, end) seconds of every position.
        flagged (Sequence[int]): Position indices the policy flags.
        extra (Sequence[int]): Further position indices from a term watch.
        total (float): Recording length the percentage is taken over.

    Returns:
        Row: The surface dict of the union of `flagged` and `extra`, plus `extra_windows` and `extra_seconds`: how many
        more windows and seconds the union covers than `base`.
    """

    s = surface(spans, sorted(set(flagged) | set(extra)), total)
    return {
        **_surface_dict(s),
        "extra_windows": s.windows - int(base["windows"]),
        "extra_seconds": round(s.covered_seconds - float(base["covered_seconds"]), 1),
    }


def _scheme(
    positions: Sequence[Position],
    cut_a: float,
    cut_b: float,
    total: float,
    watch: TermWatch,
) -> Row:
    """Every table for one pair of confidence cutoffs.

    Args:
        positions (Sequence[Position]): The aligned positions.
        cut_a (float): Confidence cutoff for side A.
        cut_b (float): Confidence cutoff for side B.
        total (float): Recording length the percentages are taken over.
        watch (TermWatch): The term-watch positions to add to policies P1, P2 and P2b.

    Returns:
        Row: A dict with the rounded cutoffs, the 2x2 cell counts and their split, the words each side has per cell, the
        surface of every policy, and the surface of P1, P2 and P2b with each part of the term watch added.
    """

    spans = position_spans(positions)
    flags = policy_flags(positions, cut_a, cut_b)
    cells = cell_counts(positions, cut_a, cut_b)
    words_a = dict.fromkeys(CELLS, 0)
    words_b = dict.fromkeys(CELLS, 0)
    for p in positions:
        cell = cell_of(p, cut_a, cut_b)
        words_a[cell] += len(p.a)
        words_b[cell] += len(p.b)
    surfaces = {
        name: _surface_dict(surface(spans, flags[name], total)) for name in POLICIES
    }
    watched: Row = {}
    for name in ("P1", "P2", "P2b"):
        base = surfaces[name]
        watched[name] = {
            "variant_watch": _watched(base, spans, flags[name], watch.variants, total),
            "twin_watch_in_sample": _watched(
                base, spans, flags[name], watch.twins, total
            ),
            "union": _watched(base, spans, flags[name], watch.union, total),
        }
    return {
        "cut_a": round(cut_a, 4),
        "cut_b": round(cut_b, 6),
        "cells": cells,
        "disagree_split": cell_split(positions, cut_a, cut_b),
        "cell_words_a": words_a,
        "cell_words_b": words_b,
        "policies": surfaces,
        "with_term_watch": watched,
    }


def _hit_record(hit: TermHit) -> Row:
    """A term hit as a plain dict.

    Args:
        hit (TermHit): The hit to convert.

    Returns:
        Row: The hit's text and method, its score and confidence rounded to 3 places and its start time to 0.1 s.
    """

    return {
        "text": hit.text,
        "method": hit.method,
        "score": round(hit.score, 3),
        "start": round(hit.start, 1),
        "conf": round(hit.confidence, 3),
    }


def _variant_summary(hits: Iterable[TermHit]) -> list[Row]:
    """Near-variant hits grouped by the text that matched.

    Args:
        hits (Iterable[TermHit]): Hits for one term; exact hits are ignored.

    Returns:
        list[Row]: One row per distinct variant text, most frequent first, with its count, the method of its first hit and the
        start times (rounded to 0.1 s) of up to `TWIN_SECTION_LIMIT` hits.
    """

    grouped: dict[str, list[TermHit]] = {}
    for h in hits:
        if h.kind == "variant":
            grouped.setdefault(h.text, []).append(h)
    rows = []
    for text, items in sorted(grouped.items(), key=lambda kv: -len(kv[1])):
        rows.append(
            {
                "text": text,
                "count": len(items),
                "method": items[0].method,
                "times": [round(h.start, 1) for h in items[:TWIN_SECTION_LIMIT]],
            }
        )
    return rows


_OUTCOMES = ("both_exact", "one_exact", "both_same_nonterm", "both_different")


def _term_analysis(
    positions: Sequence[Position],
    a_tokens: Sequence[Token],
    b_tokens: Sequence[Token],
    indexes: tuple[TokenIndex, TokenIndex, TokenIndex | None],
    groups: Mapping[str, str],
    sent: Mapping[str, set[str]],
    cut_a: float,
    cut_b: float,
    fuzzy_min: float,
    watch: TermWatch,
) -> Row:
    """Per-term occurrences, and for every place where a vendor did not write the exact term a *candidate*.

    A candidate is a place where a listed term was searched for and something near it was found. Nothing here
    shows the candidate is an error: the precision of the search is unmeasured, and many candidates are ordinary
    words. The breakdown says how much agreement there is at each one: `cand_one_exact` (one vendor wrote the term),
    `cand_agree_same_high` and `cand_agree_same_low` (both wrote the same non-term word, both confident or not) and
    `cand_differ` (the vendors wrote different words).
    """
    ia, ib, it = indexes
    terms = list(groups)
    raw_events = term_events(positions, a_tokens, b_tokens, terms, fuzzy_min, (ia, ib))
    events = dedupe_events(raw_events)
    flags = policy_flags(positions, cut_a, cut_b)
    spans = position_spans(positions)
    names = ("P1", "P2", "P2b", "P3", "P4", "P5")
    windows = {name: review_windows(spans, flags[name]) for name in names}
    per_term: dict[str, Row] = {}
    for term in terms:
        hits_a, hits_b = find_term(ia, term, fuzzy_min), find_term(ib, term, fuzzy_min)
        row: Row = {
            "group": groups[term],
            "exact_a": sum(h.kind == "exact" for h in hits_a),
            "exact_b": sum(h.kind == "exact" for h in hits_b),
            "variants_a": _variant_summary(hits_a)[:6],
            "variants_b": _variant_summary(hits_b)[:6],
            "in_keyterms": sorted(
                run for run, listed in sent.items() if term.lower() in listed
            ),
            "events": 0,
            "candidates": 0,
            "cand_one_exact": 0,
            "cand_agree_same_high": 0,
            "cand_agree_same_low": 0,
            "cand_differ": 0,
            **dict.fromkeys(_OUTCOMES, 0),
        }
        if it is not None:
            hits_t = find_term(it, term, fuzzy_min)
            row["exact_third"] = sum(h.kind == "exact" for h in hits_t)
            row["variants_third"] = _variant_summary(hits_t)[:3]
        per_term[term] = row
    variant_set, twin_set = set(watch.variants), set(watch.twins)
    event_rows: list[Row] = []
    for e in events:
        cell = event_cell(positions, e, cut_a, cut_b)
        row = {
            "term": e.term,
            "start": round(e.start, 1),
            "outcome": e.outcome,
            "a": e.a_render,
            "b": e.b_render,
            "exact_side": e.exact_side,
            "cell": cell,
        }
        for name in names:
            row[name] = event_in_flagged(e, flags[name])
            row[f"{name}_window"] = window_covers(windows[name], e.start, e.end)
        span = range(e.lo, e.hi + 1)
        row["watch_variant"] = any(k in variant_set for k in span)
        row["watch_twin_in_sample"] = any(k in twin_set for k in span)
        row["watch_union"] = row["watch_variant"] or row["watch_twin_in_sample"]
        event_rows.append(row)
        pt = per_term[e.term]
        pt["events"] += 1
        pt[e.outcome] += 1
        if e.outcome == "both_exact":
            continue
        pt["candidates"] += 1
        if e.outcome == "one_exact":
            pt["cand_one_exact"] += 1
        elif e.outcome == "both_different":
            pt["cand_differ"] += 1
        else:
            pt[
                "cand_agree_same_high"
                if cell.endswith("_high")
                else "cand_agree_same_low"
            ] += 1
    return {
        "terms": per_term,
        "events": event_rows,
        "watch_positions": {
            "variants": len(watch.variants),
            "twins_in_sample": len(watch.twins),
            "union": len(watch.union),
        },
    }


def _warnings(
    n_a: int, n_b: int, n_positions: int, total: float, align_stats: AlignStats | None
) -> list[str]:
    """Messages about inputs that make the tables degenerate or approximate.

    Args:
        n_a (int): Number of tokens on side A.
        n_b (int): Number of tokens on side B.
        n_positions (int): Number of aligned positions.
        total (float): Recording length in seconds.
        align_stats (AlignStats | None): Alignment counters, or None when the alignment was not instrumented.

    Returns:
        list[str]: One message per problem: an empty transcript, no positions, a non-positive duration, or blocks paired by
        index because they were over the dynamic-programming limit. Empty when there is nothing to warn about.
    """

    out: list[str] = []
    for side, n, other_n in (("A", n_a, n_b), ("B", n_b, n_a)):
        if n == 0:
            out.append(
                f"transcript {side} is empty: every position is one-sided, nothing was compared"
                if other_n > 0
                else f"transcript {side} is empty"
            )
    if n_positions == 0:
        out.append("no aligned positions: every rate and surface below is zero")
    if total <= 0:
        out.append("recording duration is not positive: percentages are reported as 0")
    if align_stats is not None and align_stats.fallback_blocks:
        out.append(
            f"{align_stats.fallback_blocks} block(s) of differing words ({align_stats.fallback_tokens} tokens "
            f"in all) were over {_MAX_DP_CELLS} cells and were paired by index instead of exactly: the "
            "substitution/one-sided split is approximate inside them"
        )
    return out


def analyse_variant(
    positions: Sequence[Position],
    a_tokens: Sequence[Token],
    b_tokens: Sequence[Token],
    third: Sequence[Token] | None,
    groups: Mapping[str, str],
    sent: Mapping[str, set[str]],
    total: float,
    fuzzy_min: float = 0.75,
    a_stats: NormStats | None = None,
    b_stats: NormStats | None = None,
    index_a: TokenIndex | None = None,
    align_stats: AlignStats | None = None,
) -> Row:
    """Every table for one pair of transcripts (A = ElevenLabs native, B = Deepgram).

    Empty or tiny input gives zeros and a warning, never an error. `align_stats` (from `align`) adds the
    fallback counters and, if any block was paired by index, a warning.
    """
    vocab = name_vocab(groups)
    classes = [classify(p, vocab) for p in positions]
    kinds: Counter[str] = Counter()
    details: Counter[str] = Counter()
    for c in classes:
        kinds[c.kind] += 1
        details[f"{c.kind}:{c.detail}" if c.detail else c.kind] += 1
    agree = sum(c.agree for c in classes)
    conf_a = [t.confidence for t in a_tokens]
    conf_b = [t.confidence for t in b_tokens]
    cut_b_for = {c: matched_cutoff(conf_a, c, conf_b) for c in CUTOFFS}
    terms = list(groups)
    ia = index_a if index_a is not None else TokenIndex(a_tokens)
    ib = TokenIndex(b_tokens)
    it = TokenIndex(third) if third is not None else None
    watch = term_watch(
        positions, a_tokens, b_tokens, terms, indexes=(ia, ib), fuzzy_min=fuzzy_min
    )
    sweep: Row = {}
    for c in CUTOFFS:
        sweep[f"{c:.2f}"] = _scheme(positions, c, c, total, watch)
        sweep[f"{c:.2f}-matched"] = _scheme(positions, c, cut_b_for[c], total, watch)
    pairs = disagreement_pairs(
        p for p, c in zip(positions, classes, strict=True) if not c.agree
    )
    main_cut = 0.90
    return {
        "tokens_a": len(a_tokens),
        "tokens_b": len(b_tokens),
        "positions": len(positions),
        "fillers_dropped": {
            "a": a_stats.fillers if a_stats else None,
            "b": b_stats.fillers if b_stats else None,
        },
        "agree_positions": agree,
        "agree_share": agree / len(positions) if positions else 0.0,
        "formatting_only_positions": sum(
            1 for c in classes if c.agree and c.detail == "formatting"
        ),
        "disagree_kinds": dict(kinds),
        "disagree_details": dict(details),
        "top_pairs": [
            {"a": a, "b": b, "count": n} for (a, b), n in pairs.most_common(40)
        ],
        "sweep": sweep,
        "risk": risk_table(positions, vocab, main_cut, main_cut, total),
        "speakers": speaker_table(positions, main_cut, main_cut),
        "terms": _term_analysis(
            positions,
            a_tokens,
            b_tokens,
            (ia, ib, it),
            groups,
            sent,
            main_cut,
            main_cut,
            fuzzy_min,
            watch,
        ),
        "twins": {"words": dict(DEFAULT_TWINS), "in_sample": True},
        "term_watch_positions": {
            "variants": len(watch.variants),
            "twins_in_sample": len(watch.twins),
            "union": len(watch.union),
        },
        "alignment": align_stats.as_dict() if align_stats is not None else None,
        "warnings": _warnings(
            len(a_tokens), len(b_tokens), len(positions), total, align_stats
        ),
    }


def alignment_rows(
    positions: Sequence[Position], vocab: frozenset[str], cutoff: float
) -> list[Row]:
    """One row per aligned position (text, raw text, confidences, class, kind, 2x2 cell) for alignment.json."""
    rows = []
    for p in positions:
        c = classify(p, vocab)
        rows.append(
            {
                "start": round(p.start, 3),
                "end": round(p.end, 3),
                "a_text": " ".join(t.text for t in p.a),
                "b_text": " ".join(t.text for t in p.b),
                "a_raw": " ".join(t.raw for t in p.a),
                "b_raw": " ".join(t.raw for t in p.b),
                "a_conf": None if p.conf_a is None else round(p.conf_a, 4),
                "b_conf": None if p.conf_b is None else round(p.conf_b, 4),
                "class": "agree" if c.agree else "disagree",
                "kind": c.kind,
                "detail": c.detail,
                "cell": cell_of(p, cutoff, cutoff),
            }
        )
    return rows


def _watch_line(label: str, block: Mapping[str, Any]) -> str:
    """One row of the term-watch markdown table.

    Args:
        label (str): The row label.
        block (Mapping[str, Any]): A surface dict that also has `extra_windows` and `extra_seconds` (from `_watched`).

    Returns:
        str: The row: windows, covered seconds, percent of audio, and the windows and seconds the watch added.
    """

    return (
        f"| {label} | {block['windows']} | {block['covered_seconds']} | {block['percent']} | "
        f"+{block['extra_windows']} windows, +{block['extra_seconds']} s |"
    )


def tables_markdown(result: Mapping[str, Any]) -> str:
    """A short readable summary of tables.json (the report takes the numbers from the JSON)."""
    twins: Mapping[str, Any] = result.get("twins") or {}
    lines = [
        "# Cross-check tables",
        "",
        (
            "Review surface = merged windows (3 positions of context each side, gaps up to 2.0 s merge) over "
            f"{result['duration']} s ({result.get('duration_source', 'given')}). Listening minutes assume 1.5x "
            "playback. Nothing here is an error rate."
        ),
        "",
    ]
    if twins:
        lines += [
            (
                "Term watch is shown in two parts. The variant part is matcher-based: it flags the positions the "
                "term search calls candidates, so it has no recall estimate (that needs a human-labelled sample) "
                f"and only its extra review seconds are meaningful. The twin list ({', '.join(sorted(twins['words']))})"
                " was read off this meeting's known confusions, so every catch rate it earns is in-sample "
                "(circular)."
            ),
            "",
        ]
    if result.get("duration_warnings"):
        lines += [
            "Duration warnings:",
            "",
            *[f"- {w}" for w in result["duration_warnings"]],
            "",
        ]
    sc = result.get("self_check") or []
    if sc:
        lines += [
            "## Self-check: one vendor alone, words below 0.90",
            "",
            "| Run | Words | Flagged | Windows | Seconds | Expected windows | Expected seconds | Reproduced |",
            "|---|---|---|---|---|---|---|---|",
        ]
        for r in sc:
            has_expected = r["expected_windows"] is not None
            lines.append(
                f"| {r['run']} | {r['words']} | {r['flagged']} | {r['windows']} | {r['covered_seconds']} | "
                f"{r['expected_windows'] if has_expected else 'n/a'} | "
                f"{r['expected_seconds'] if has_expected else 'n/a'} | "
                f"{r['reproduced'] if has_expected else 'n/a'} |"
            )
        lines.append("")
    for run, v in result["variants"].items():
        lines += [
            f"## {run} against the ElevenLabs native run",
            "",
            f"Positions {v['positions']}; agree {v['agree_share']:.2%}.",
            "",
        ]
        if v.get("warnings"):
            lines += ["Warnings:", "", *[f"- {w}" for w in v["warnings"]], ""]
        if v.get("alignment"):
            al = v["alignment"]
            lines += [
                (
                    f"Alignment: {al['refined_blocks']} differing blocks solved exactly, {al['fallback_blocks']} "
                    f"paired by index (largest block {al['max_cells']} cells)."
                ),
                "",
            ]
        for scheme, s in v["sweep"].items():
            split = s["disagree_split"]
            lines += [
                f"### Cutoff {scheme} (EL {s['cut_a']}, DG {s['cut_b']})",
                "",
                "| Cell | Positions |",
                "|---|---|",
            ]
            lines += [f"| {c} | {n} |" for c, n in s["cells"].items()]
            lines += [
                "",
                "| Disagree cell | Substitution | One-sided | of which repeats |",
                "|---|---|---|---|",
            ]
            lines += [
                f"| {c} | {d['substitution']} | {d['one_sided']} | {d['one_sided_repeat']} |"
                for c, d in split.items()
            ]
            lines += [
                "",
                "| Policy | Windows | Seconds | % of audio | Minutes at 1.5x |",
                "|---|---|---|---|---|",
            ]
            for name, m in s["policies"].items():
                lines.append(
                    f"| {name} | {m['windows']} | {m['covered_seconds']} | {m['percent']} | "
                    f"{m['listen_minutes']} |"
                )
            lines += [
                "",
                "| Plus term watch | Windows | Seconds | % of audio | Added |",
                "|---|---|---|---|---|",
            ]
            for name, parts in s["with_term_watch"].items():
                lines += [
                    _watch_line(
                        f"{name} + variants (matcher-based)", parts["variant_watch"]
                    ),
                    _watch_line(
                        f"{name} + twins (in-sample, circular)",
                        parts["twin_watch_in_sample"],
                    ),
                    _watch_line(f"{name} + both", parts["union"]),
                ]
            lines.append("")
    return "\n".join(lines) + "\n"
