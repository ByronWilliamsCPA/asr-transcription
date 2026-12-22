"""A blinded human-review page for the passages that changed between two transcription runs.

Input: the frozen diff of a key-term run against its baseline (`diff-vs-baseline.json`) and the two
`normalized.json` transcripts. Output: one self-contained HTML page (`review.html`) and a separate
machine-readable key (`review-key.json`) that records which of "Version A" and "Version B" is which run.

The page does not say which version is better and makes no accuracy claim. It collects a person's
judgment on each passage; `review-tally` merges those judgments with the key afterwards.

Blinding, honestly:

- Version A and Version B of a passage are identical everywhere except the marked words. The context
  around the marked words is built once, from the words on which the two runs agree exactly (same
  letters, same case, same punctuation, same word boundaries). Where the runs disagree inside a context
  window, or where a neighbouring changed passage lies inside it, one neutral placeholder stands in for
  those words in both versions. That is what keeps spelling, capitalisation and punctuation in the
  surrounding text from giving the run away.
- The page carries only opaque per-passage ids, "Version A" and "Version B", and a group tag. The
  assignment of baseline and key-term run to A and B is a seeded, balanced choice (see `assign_versions`)
  and lives only in the key file. The seed is drawn at random (64 bits, `secrets`) when the page is built
  and is stored only in the key file. It is never put in the page or in the exported answers, and it is
  not a constant in the code, so the public code cannot rebuild the mapping.
- Nothing in an id, class, data attribute, title, comment or file name encodes the mapping. That is not
  proof against a determined reviewer: viewing the source next to the key file unblinds it. The folder
  that holds the page is named after the key-term run, and the group tag "contains a listed term" lets a
  reviewer who knows the key-term list guess which wording was boosted. The page limits accidental
  unblinding; it cannot prevent deliberate unblinding.
- Speaker labels are never shown (diarization labels swap between runs of the same audio) and neither are
  agenda titles (they spell listed terms the official way); only the agenda item number is.

Transcripts are untrusted data. Every transcript string goes through Jinja2 autoescaping, the script
never reads or writes transcript text, and a Content-Security-Policy meta tag allows no external
origin (`blob:` for the audio element only).
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import secrets
import stat
import unicodedata
from bisect import bisect_right
from dataclasses import asdict, dataclass
from typing import TYPE_CHECKING, cast

from jinja2 import Environment

from .config import MEETING_TITLE
from .render import fmt_clock, section_starts
from .schema import JSON, Transcript

if TYPE_CHECKING:
    from pathlib import Path

SEED_BITS = 64
MAX_JSON_BYTES = 5_000_000
MAX_NOTE_CHARS = 500
GROUP_LISTED = "listed_term"
GROUP_OTHER = "other_change"
GROUP_TEXT = {GROUP_LISTED: "contains a listed term", GROUP_OTHER: "other change"}
RUN_BASELINE = "baseline"
RUN_BOOK = "book"
MAX_CONTEXT_WORDS = 60
SENTENCES_EACH_SIDE = (
    2  # counted as sentence ends: the one that closes the focal sentence, then the next
)
PAGE_FORMAT = "asr-review-page-v2"
ANSWERS_FORMAT = "asr-review-answers-v1"
KEY_FORMAT = "asr-review-key-v1"
VERDICTS = ("a", "b", "both_wrong", "both_ok", "cannot_tell")
SPOT_TERMS_NOTE = (
    "16 of the 21 held-out spot terms were on the key-term list "
    "(12 as listed terms, 4 as surnames inside listed full names)"
)
BASELINE_DESCRIPTION = "the 7 standing key terms in config/keyterms.txt"
BOOK_DESCRIPTION = "the 69-term board-book list in config/keyterms_book.txt"

_TOKEN = re.compile(r"[a-z0-9]+")
_SENTENCE_END = re.compile(r"[.?!][\"')\]]*$")

KIND_PLAIN = "plain"
KIND_CHANGED = "chg"
KIND_MASK = "mask"
KIND_GAP = "gap"


class ReviewError(ValueError):
    """The inputs cannot be turned into a trustworthy review page or tally."""


def tokens(word: str) -> list[str]:
    """Lowercase alphanumeric tokens of one word, the same split the diff file was computed on."""
    return _TOKEN.findall(word.lower())


@dataclass(frozen=True)
class Version:
    """One version of a passage as the reviewer sees it: its text runs in order and the marked words."""

    parts: tuple[tuple[str, str], ...]  # (kind, text) runs in reading order
    changed: str  # the marked words as text; "" when this version has no word at the marked point


@dataclass(frozen=True)
class Passage:
    """One changed passage on the review page: its place, its group and its two unlabelled versions, A and B."""

    id: str
    number: int
    seconds: float
    group: str
    agenda: str  # "Agenda item N" (number only; titles spell listed terms and are never shown) or ""
    a: Version
    b: Version

    @property
    def clock(self) -> str:
        """The passage's start time as a clock string, formatted by `fmt_clock`."""
        return fmt_clock(self.seconds)

    @property
    def iso(self) -> str:
        """The passage's start as an ISO 8601 duration (hours, minutes, whole seconds), for the page's time element."""
        total = int(self.seconds)
        return f"PT{total // 3600}H{total % 3600 // 60}M{total % 60}S"


@dataclass(frozen=True)
class KeyEntry:
    """The key's record of one passage: its ids, time, group and terms, and which run is Version A and which is B."""

    id: str
    diff_id: int
    time: str
    group: str
    a: str  # RUN_BASELINE or RUN_BOOK
    b: str
    terms: tuple[str, ...]


@dataclass(frozen=True)
class ContextStats:
    """How much of one passage's context window was replaced by placeholders (for measuring, not shown)."""

    number: int
    window_words: int  # words in the window outside the marked span
    masked_words: int
    masked_tokens: int
    placeholders: int
    by_other_passage: int  # masked words that belong to another changed passage
    by_surface: int  # masked words the runs spell, case or punctuate differently
    by_other_reason: int  # zero-token words, words split differently, and similar


class _Words:
    """A transcript as one flat word list, with the token-to-word map the diff ranges refer to.

    Args:
        transcript (Transcript): The transcript whose segment texts are split on whitespace into words.
    """

    def __init__(self, transcript: Transcript) -> None:
        self.words: list[str] = [
            w for seg in transcript.segments for w in seg.text.split()
        ]
        self.tokens: list[str] = []
        self.token_word: list[int] = []
        self.first_token: list[int] = []
        self.count: list[int] = []
        for index, word in enumerate(self.words):
            found = tokens(word)
            self.first_token.append(len(self.tokens))
            self.count.append(len(found))
            self.tokens.extend(found)
            self.token_word.extend([index] * len(found))

    def words_for(self, token_range: tuple[int, int]) -> range:
        """Word indices holding the tokens in [start, end); empty when the range is empty."""
        start, end = token_range
        if not 0 <= start <= end <= len(self.token_word):
            msg = f"token range {token_range} is outside the transcript ({len(self.token_word)} tokens)"
            raise ReviewError(msg)
        if start == end:
            return range(0)
        return range(self.token_word[start], self.token_word[end - 1] + 1)

    def gap_position(self, token_index: int) -> int:
        """The word index before which an empty range at `token_index` sits."""
        if token_index >= len(self.token_word):
            return len(self.words)
        word = self.token_word[token_index]
        first_token_of_word = (
            token_index == 0 or self.token_word[token_index - 1] != word
        )
        return word if first_token_of_word else word + 1

    def word_start(self, token_index: int) -> int:
        """First token of the word that holds `token_index` (the index itself past the last token)."""
        if token_index >= len(self.token_word):
            return token_index
        return self.first_token[self.token_word[token_index]]

    def word_end(self, token_end: int) -> int:
        """One past the last token of the word that holds token `token_end - 1`."""
        if token_end <= 0:
            return token_end
        word = self.token_word[token_end - 1]
        return self.first_token[word] + self.count[word]


def _ends_sentence(word: str) -> bool:
    """Whether the word matches the sentence-end pattern."""
    return bool(_SENTENCE_END.search(word))


def _runs(items: list[tuple[str, str]]) -> tuple[tuple[str, str], ...]:
    """Merge (kind, text) items into runs: consecutive plain items are joined by one space, other kinds stay apart."""
    runs: list[tuple[str, str]] = []
    for kind, text in items:
        if runs and runs[-1][0] == kind and kind == KIND_PLAIN:
            runs[-1] = (kind, runs[-1][1] + " " + text)
        else:
            runs.append((kind, text))
    return tuple(runs)


@dataclass(frozen=True)
class _Span:
    """One passage's marked span in token coordinates: [a, b) in the baseline, [c, d) in the key-term run."""

    a: int
    b: int
    c: int
    d: int


def _extend_span(base: _Words, book: _Words, span: _Span, number: int) -> _Span:
    """Grow a span until both ends sit on word boundaries in both transcripts.

    The diff works on tokens, so a changed token can be one piece of a longer word ("NFI Odyssey" against
    "NFI-ODCEY": the changed token is "odcey" but its word is "NFI-ODCEY"). Marking only whole words in one
    version and part of the same words in the other would leave a sliver of unmarked, version-specific
    context. Both versions therefore mark the same token extent, rounded out to whole words on both sides.
    """
    a, b, c, d = span.a, span.b, span.c, span.d
    while True:
        need_left = max(a - base.word_start(a), c - book.word_start(c))
        need_right = max(base.word_end(b) - b, book.word_end(d) - d)
        if not need_left and not need_right:
            break
        a, c, b, d = a - need_left, c - need_left, b + need_right, d + need_right
        if a < 0 or c < 0 or b > len(base.tokens) or d > len(book.tokens):
            msg = (
                f"passage {number}: its words run past the start or end of a transcript"
            )
            raise ReviewError(msg)
    return _Span(a, b, c, d)


class _Alignment:
    """Where the two transcripts agree: the extended marked spans and the token offset between them.

    The spans are put in position order, the token offsets between the transcripts are worked out, and
    `_check` then raises a ReviewError if spans overlap or the transcripts differ outside the spans.

    Args:
        base (_Words): The baseline transcript's words.
        book (_Words): The key-term run's words.
        spans (list[_Span]): The marked spans, one per passage, in any order.
        numbers (list[int]): The passage number of each span, in the same order as `spans`.
    """

    def __init__(
        self, base: _Words, book: _Words, spans: list[_Span], numbers: list[int]
    ) -> None:
        self.base, self.book = base, book
        order = sorted(
            range(len(spans)), key=lambda i: (spans[i].a, spans[i].b, spans[i].c)
        )
        self.spans = [spans[i] for i in order]
        self.numbers = [numbers[i] for i in order]
        self._ends = [s.b for s in self.spans]
        self._offsets = [0]
        for s in self.spans:
            self._offsets.append(self._offsets[-1] + (s.d - s.c) - (s.b - s.a))
        self._check()
        # words owned by a passage span, and the word position of each empty (insertion) span
        self.owner: dict[int, int] = {}
        self.gaps: dict[int, list[int]] = {}
        for index, s in enumerate(self.spans):
            words = base.words_for((s.a, s.b))
            if words:
                self.owner.update(dict.fromkeys(words, index))
            else:
                self.gaps.setdefault(base.gap_position(s.a), []).append(index)

    def _check(self) -> None:
        """Check that the spans do not overlap and that the transcripts agree everywhere outside them.

        Raises:
            ReviewError: If two spans share tokens, if a token outside every span differs between the
                transcripts, or if their lengths do not fit the spans' offsets.
        """
        previous = _Span(0, 0, 0, 0)
        for number, s in zip(self.numbers, self.spans, strict=True):
            if s.a < previous.b or s.c < previous.d:
                msg = (
                    f"passage {number} shares words with the passage before it; the diff file's passages are "
                    "too close together to be marked separately"
                )
                raise ReviewError(msg)
            previous = s
        position = 0
        for s in [
            *self.spans,
            _Span(
                len(self.base.tokens),
                len(self.base.tokens),
                len(self.book.tokens),
                len(self.book.tokens),
            ),
        ]:
            for t in range(position, s.a):
                other = t + self.offset(t)
                if (
                    other >= len(self.book.tokens)
                    or self.base.tokens[t] != self.book.tokens[other]
                ):
                    msg = (
                        f"the two transcripts differ outside the changed passages (baseline token {t}); "
                        "the diff file does not belong to these transcripts"
                    )
                    raise ReviewError(msg)
            position = s.b
        if self.offset(position) + position != len(self.book.tokens):
            msg = "the two transcripts differ outside the changed passages (their lengths disagree)"
            raise ReviewError(msg)

    def offset(self, token: int) -> int:
        """book token index minus baseline token index, for a baseline token outside every span."""
        return self._offsets[bisect_right(self._ends, token)]

    def classify(self, word: int) -> str:
        """For a baseline word outside the focal span: "agree", or why it cannot be shown as it is."""
        if word in self.owner:
            return "other"
        base, book = self.base, self.book
        count = base.count[word]
        if count == 0:
            return "split"
        first = base.first_token[word]
        last = first + count - 1
        if self.offset(first) != self.offset(last):
            return "split"
        start, stop = first + self.offset(first), last + self.offset(last) + 1
        other = book.token_word[start]
        if (
            book.first_token[other] != start
            or book.first_token[other] + book.count[other] != stop
        ):
            return "split"
        return "agree" if base.words[word] == book.words[other] else "surface"


def _gap_numbers(align: _Alignment, position: int, skip: int) -> list[int]:
    """Numbers of the passages whose empty span sits at the word position, leaving out the span index `skip`."""
    return [align.numbers[i] for i in align.gaps.get(position, []) if i != skip]


def _placeholder(numbers: set[int]) -> str:
    """Placeholder text naming the passages: "passage 3", "passages 1, 2 and 5", or "" when there are none."""
    if not numbers:
        return ""
    ordered = sorted(numbers)
    if len(ordered) == 1:
        return f"passage {ordered[0]}"
    return "passages " + ", ".join(str(n) for n in ordered[:-1]) + f" and {ordered[-1]}"


_NONE: frozenset[int] = frozenset()
_FOCAL = ("focal", "", _NONE)


def _context_items(
    align: _Alignment, own: int, first: int, last_plus_one: int
) -> tuple[list[tuple[str, str]], list[tuple[str, str]], ContextStats]:
    """The shared context before and after the marked span (baseline words [first, last_plus_one)).

    Only words on which the runs agree are shown. Everything else inside the window, including a
    neighbouring changed passage, becomes one placeholder, the same in both versions.
    """
    words = align.base.words
    status: dict[int, str] = {}

    def state(i: int) -> str:
        """The class of baseline word `i` from `align.classify`, computed once and kept."""
        if i not in status:
            status[i] = align.classify(i)
        return status[i]

    def closes_sentence(i: int) -> bool:
        """Whether word `i` agrees in both runs and ends a sentence."""
        return state(i) == "agree" and _ends_sentence(words[i])

    start, ends = 0, 0
    for i in range(first - 1, -1, -1):
        if closes_sentence(i):
            ends += 1
            if ends == SENTENCES_EACH_SIDE:
                start = i + 1
                break
    end, ends = len(words), 0
    for i in range(last_plus_one, len(words)):
        if closes_sentence(i):
            ends += 1
            if ends == SENTENCES_EACH_SIDE:
                end = i + 1
                break
    cut_before = start < first - MAX_CONTEXT_WORDS
    cut_after = end > last_plus_one + MAX_CONTEXT_WORDS
    start, end = (
        max(start, first - MAX_CONTEXT_WORDS),
        min(end, last_plus_one + MAX_CONTEXT_WORDS),
    )

    sequence: list[tuple[str, str, frozenset[int]]] = []
    counts = {"other": 0, "surface": 0, "split": 0}
    masked_tokens = 0

    def add_gaps(position: int) -> None:
        """Add one mask for the other passages whose empty span sits at the word position, if there are any."""
        numbers = _gap_numbers(align, position, own)
        if numbers:
            sequence.append((KIND_MASK, "", frozenset(numbers)))

    def add_word(i: int) -> None:
        """Add word `i` as plain text if the runs agree on it, else as a mask, and count why it was masked."""
        nonlocal masked_tokens
        kind = state(i)
        if kind == "agree":
            sequence.append((KIND_PLAIN, words[i], _NONE))
            return
        counts[kind] += 1
        masked_tokens += align.base.count[i]
        owner = align.owner.get(i)
        sequence.append(
            (
                KIND_MASK,
                "",
                frozenset({align.numbers[owner]}) if owner is not None else _NONE,
            )
        )

    for i in range(start, first):
        add_gaps(i)
        add_word(i)
    add_gaps(first)
    sequence.append(_FOCAL)
    if last_plus_one > first:
        add_gaps(last_plus_one)
    for i in range(last_plus_one, end):
        if i > last_plus_one:
            add_gaps(i)
        add_word(i)

    def finish(
        items: list[tuple[str, str, frozenset[int]]], *, cut: bool, before_side: bool
    ) -> list[tuple[str, str]]:
        """Merge neighbouring masks, turn masks into placeholder text and, if `cut`, add an ellipsis on the cut side."""
        merged: list[tuple[str, str, frozenset[int]]] = []
        for kind, text, numbers in items:
            if kind == KIND_MASK and merged and merged[-1][0] == KIND_MASK:
                merged[-1] = (KIND_MASK, "", merged[-1][2] | numbers)
            else:
                merged.append((kind, text, numbers))
        flat = [
            (k, _placeholder(set(n)) if k == KIND_MASK else t) for k, t, n in merged
        ]
        if cut:
            flat = (
                [(KIND_PLAIN, "\u2026"), *flat]
                if before_side
                else [*flat, (KIND_PLAIN, "\u2026")]
            )
        return flat

    cut_at = sequence.index(_FOCAL)
    left = finish(sequence[:cut_at], cut=cut_before, before_side=True)
    right = finish(sequence[cut_at + 1 :], cut=cut_after, before_side=False)
    stats = ContextStats(
        number=align.numbers[own],
        window_words=end - start - (last_plus_one - first),
        masked_words=sum(counts.values()),
        masked_tokens=masked_tokens,
        placeholders=sum(1 for k, _ in left + right if k == KIND_MASK),
        by_other_passage=counts["other"],
        by_surface=counts["surface"],
        by_other_reason=counts["split"],
    )
    return left, right, stats


def _digest(text: str) -> str:
    """The hex SHA-256 digest of the text's UTF-8 bytes."""
    return hashlib.sha256(text.encode()).hexdigest()


def opaque_id(seed: int, diff_id: int) -> str:
    """The reviewer-facing id of a passage: "r" and eight hex digits of a seeded hash of the diff file's id.

    Args:
        seed (int): The review's seed.
        diff_id (int): The passage's id in the diff file.

    Returns:
        str: The opaque id, which does not reveal the passage's order or time.
    """
    return "r" + _digest(f"id:{seed}:{diff_id}")[:8]


def assign_versions(passages: list[JSON], seed: int) -> dict[int, tuple[str, str]]:
    """Which run is Version A for each passage: balanced within each group, ordered by a seeded hash.

    Inside a group the passages are sorted by sha256("order:<seed>:<id>") and the first run alternates
    along that order, so the split is exact (or off by one) and has no relation to the passage's time,
    kind or id. A hash is used instead of the random module so the result does not depend on the Python
    version. The starting run of each group is itself a hash of the seed.
    """
    out: dict[int, tuple[str, str]] = {}
    for group in (GROUP_LISTED, GROUP_OTHER):
        members = [p for p in passages if _group_of(p) == group]
        members.sort(key=lambda p: _digest(f"order:{seed}:{p['id']}"))
        flip = int(_digest(f"start:{seed}:{group}"), 16) & 1
        for rank, p in enumerate(members):
            baseline_first = (rank + flip) % 2 == 0
            out[p["id"]] = (
                (RUN_BASELINE, RUN_BOOK) if baseline_first else (RUN_BOOK, RUN_BASELINE)
            )
    return out


def _group_of(passage: JSON) -> str:
    """GROUP_LISTED when the diff row involves a listed term, otherwise GROUP_OTHER."""
    return GROUP_LISTED if passage["involves_listed_term"] else GROUP_OTHER


def _check_text(words: list[str], expected: str, passage_id: int, label: str) -> None:
    """Check that the words a token range points at match the diff file's text for the passage.

    Args:
        words (list[str]): The transcript words the passage's token range points at.
        expected (str): The passage text recorded in the diff file.
        passage_id (int): The passage's id in the diff file, used in the error message.
        label (str): Which run the words come from, used in the error message.

    Raises:
        ReviewError: If the two texts differ once words without a letter or digit are left out.
    """
    # A word with no letter or digit (for example "&") carries no token, so the diff file leaves it out.
    actual = " ".join(w for w in words if tokens(w))
    if actual != " ".join(w for w in expected.split() if tokens(w)):
        msg = (
            f"passage {passage_id}: the {label} words found by token range ({' '.join(words)!r}) "
            f"do not match the diff file ({expected!r}); the files may not belong together"
        )
        raise ReviewError(msg)


def _agenda_label(title: str) -> str:
    """ "Agenda item N" from a title such as "5. SAIF Annual Review"; never the title itself."""
    found = re.match(r"\s*(\d{1,3})\b", title)
    return f"Agenda item {found.group(1)}" if found else ""


def _focal(index: _Words, token_range: tuple[int, int]) -> tuple[int, int, str]:
    """First word, one past the last word and the text of the marked span (a gap position if empty)."""
    words = index.words_for(token_range)
    if words:
        return words.start, words.stop, " ".join(index.words[i] for i in words)
    position = index.gap_position(token_range[0])
    return position, position, ""


def build_passages(
    diff: JSON, baseline: Transcript, book: Transcript, agenda: list[JSON], seed: int
) -> tuple[list[Passage], list[KeyEntry]]:
    """The reviewer-facing passages (in time order) and the key that resolves A and B."""
    passages, key, _ = build_with_stats(diff, baseline, book, agenda, seed)
    return passages, key


def build_with_stats(
    diff: JSON, baseline: Transcript, book: Transcript, agenda: list[JSON], seed: int
) -> tuple[list[Passage], list[KeyEntry], list[ContextStats]]:
    """`build_passages` plus, for each passage, how much of its context was replaced by placeholders."""
    found = diff.get("passages")
    if not isinstance(found, list) or not found:
        msg = "the diff file has no passages"
        raise ReviewError(msg)
    raw = cast("list[JSON]", found)
    ids = [p["id"] for p in raw]
    if len(set(ids)) != len(ids):
        msg = "the diff file repeats a passage id"
        raise ReviewError(msg)
    base_index, book_index = _Words(baseline), _Words(book)
    ordered = sorted(raw, key=lambda p: (p["start"], p["id"]))
    number_of = {p["id"]: n for n, p in enumerate(ordered, start=1)}
    for (
        p
    ) in ordered:  # the diff's own text must match the words its token ranges point at
        _check_text(
            [
                base_index.words[i]
                for i in base_index.words_for(tuple(p["baseline_token_range"]))
            ],
            p["baseline_text"],
            p["id"],
            "baseline",
        )
        _check_text(
            [
                book_index.words[i]
                for i in book_index.words_for(tuple(p["book_token_range"]))
            ],
            p["book_text"],
            p["id"],
            "key-term run",
        )
    spans = [
        _extend_span(
            base_index,
            book_index,
            _Span(*p["baseline_token_range"], *p["book_token_range"]),
            number_of[p["id"]],
        )
        for p in ordered
    ]
    align = _Alignment(
        base_index, book_index, spans, [number_of[p["id"]] for p in ordered]
    )
    rank = {number: i for i, number in enumerate(align.numbers)}
    mapping = assign_versions(raw, seed)
    starts, titles = section_starts(0.0, agenda) if agenda else ([], [])
    passages: list[Passage] = []
    key: list[KeyEntry] = []
    stats: list[ContextStats] = []
    for number, p in enumerate(ordered, start=1):
        span = align.spans[rank[number]]
        b_first, b_stop, b_text = _focal(base_index, (span.a, span.b))
        _, _, k_text = _focal(book_index, (span.c, span.d))
        left, right, stat = _context_items(align, rank[number], b_first, b_stop)
        # The same `left` and `right` go into both versions; only the marked span can differ.
        by_run = {
            RUN_BASELINE: Version(_runs([*left, _marked(b_text), *right]), b_text),
            RUN_BOOK: Version(_runs([*left, _marked(k_text), *right]), k_text),
        }
        first, second = mapping[p["id"]]
        pid = opaque_id(seed, p["id"])
        title = titles[max(0, bisect_right(starts, p["start"]) - 1)] if starts else ""
        passages.append(
            Passage(
                pid,
                number,
                float(p["start"]),
                _group_of(p),
                _agenda_label(title),
                by_run[first],
                by_run[second],
            )
        )
        key.append(
            KeyEntry(
                pid,
                p["id"],
                fmt_clock(p["start"]),
                _group_of(p),
                first,
                second,
                tuple(sorted(p.get("terms", {}))),
            )
        )
        stats.append(stat)
    if len({k.id for k in key}) != len(key):
        msg = "opaque id collision; choose another seed"
        raise ReviewError(msg)
    return passages, key, stats


def _marked(text: str) -> tuple[str, str]:
    """The marked span as a (kind, text) item: the changed words, or the gap marker when the run has none."""
    return (KIND_CHANGED, text) if text else (KIND_GAP, "")


def page_hash(passages: list[Passage]) -> str:
    """A hash of everything the reviewer sees, including which text is A and which is B."""
    payload = json.dumps(
        [asdict(p) for p in passages], sort_keys=True, ensure_ascii=True
    )
    return _digest(f"{PAGE_FORMAT}:{payload}")[:16]


# Contrast on #ffffff: #1a1a1a 17.40:1, #3d3d3d 10.86:1, #0b4f9c 8.04:1 (text and non-text); #767676 only
# for decorative rules. Same palette as the transcript pages (render.py).
CSS = """
*, *::before, *::after { box-sizing: border-box; }
html { -webkit-text-size-adjust: 100%; }
body { font-family: system-ui, sans-serif; font-size: 1.125rem; line-height: 1.6; color: #1a1a1a;
       background: #ffffff; max-width: 60rem; margin: 0 auto; padding: 1rem; overflow-wrap: anywhere; }
[hidden] { display: none !important; }
a { color: #0b4f9c; }
.skip { position: absolute; left: -999px; top: 0; }
.skip:focus { left: 1rem; top: 1rem; background: #ffffff; padding: .5rem 1rem; outline: 3px solid #0b4f9c; z-index: 10; }
.vh { position: absolute; width: 1px; height: 1px; margin: -1px; padding: 0; overflow: hidden;
      clip: rect(0 0 0 0); clip-path: inset(50%); white-space: nowrap; border: 0; }
:focus-visible { outline: 3px solid #0b4f9c; outline-offset: 2px; }
h1 { font-size: 1.75rem; line-height: 1.25; }
h2 { margin-top: 2rem; border-bottom: 1px solid #767676; }
h3 { font-size: 1.25rem; margin: 0 0 .25rem; }
h4 { font-size: 1.125rem; margin: 0 0 .25rem; }
.panel { border: 2px solid #1a1a1a; padding: .75rem 1rem; margin: 1rem 0; }
.panel ul { margin: .5rem 0; padding-left: 1.25rem; }
.passage { border-top: 3px solid #1a1a1a; margin-top: 2rem; padding-top: .75rem; }
time { font-variant-numeric: tabular-nums; }
.meta { margin: 0 0 .5rem; color: #3d3d3d; }
.tag { display: inline-block; border: 1px solid #1a1a1a; background: #f0f0f0; color: #1a1a1a;
       padding: .1rem .5rem; font-size: 1rem; margin-right: .5rem; }
.versions { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 18rem), 1fr)); gap: 1rem; }
.version { border: 2px solid #3d3d3d; padding: .5rem .75rem; min-width: 0; }
.version p { margin: .25rem 0; }
.chgd { font-size: 1rem; color: #3d3d3d; }
mark.chg { background: transparent; color: inherit; font-weight: 700; text-decoration: underline;
           text-decoration-thickness: .12em; text-underline-offset: .18em; }
.mask { color: #3d3d3d; overflow-wrap: anywhere; }
fieldset { border: 2px solid #3d3d3d; margin: 1rem 0 .5rem; padding: .5rem .75rem; min-width: 0; }
legend { font-weight: 700; padding: 0 .25rem; }
.choice { display: flex; align-items: center; gap: .5rem; min-height: 2.75rem; }
.choice input { width: 1.5rem; height: 1.5rem; margin: 0; flex: none; accent-color: #0b4f9c; }
.choice label { flex: 1; padding: .25rem 0; }
.note label { display: block; font-weight: 700; margin: .5rem 0 .25rem; }
textarea { display: block; width: 100%; min-height: 4.5rem; font: inherit; color: #1a1a1a; background: #ffffff;
           border: 2px solid #3d3d3d; padding: .4rem; }
button { font: inherit; min-height: 2.75rem; min-width: 2.75rem; padding: .4rem 1rem; color: #ffffff;
         background: #0b4f9c; border: 2px solid #0b4f9c; border-radius: .25rem; cursor: pointer; margin: .25rem .5rem .25rem 0; }
button.quiet { color: #0b4f9c; background: #ffffff; }
input[type="file"] { font: inherit; max-width: 100%; min-height: 2.75rem; }
input[type="file"]::file-selector-button { font: inherit; min-height: 2.75rem; padding: .4rem 1rem; margin-right: .75rem;
  color: #ffffff; background: #0b4f9c; border: 2px solid #0b4f9c; border-radius: .25rem; cursor: pointer; }
.audio-ctl { margin-top: .5rem; }
#audio-player { display: block; width: 100%; margin-top: .5rem; }
"""

JS = f"""
(function () {{
  "use strict";
  var main = document.getElementById("main");
  var pageHash = main.getAttribute("data-page-hash");
  var storageKey = "asr-review-answers-" + pageHash;
  var store = {{}};
  var passages = Array.prototype.slice.call(document.querySelectorAll("article.passage"));
  // Stored values are never used to build a selector: radios are found through maps made from the page.
  var radioMaps = Object.create(null);
  passages.forEach(function (p) {{
    var radios = Object.create(null);
    Array.prototype.forEach.call(p.querySelectorAll('input[type="radio"]'), function (r) {{ radios[r.value] = r; }});
    radioMaps[p.id] = radios;
  }});
  function knownVerdict(id, verdict) {{ return typeof verdict === "string" && radioMaps[id][verdict] !== undefined; }}
  var progress = document.getElementById("progress");
  var notice = document.getElementById("notice");

  function say(text) {{ notice.textContent = text; }}

  function load() {{
    try {{
      var raw = window.localStorage.getItem(storageKey);
      var parsed = raw ? JSON.parse(raw) : null;
      if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) {{ store = parsed; }}
    }} catch (e) {{ say("This browser would not let the page read saved answers. Use the download button to keep them."); }}
  }}

  function save() {{
    try {{ window.localStorage.setItem(storageKey, JSON.stringify(store)); }}
    catch (e) {{ say("This browser would not save your answers. Use the download button to keep them."); }}
  }}

  function answeredCount() {{
    return passages.filter(function (p) {{
      var e = store[p.id];
      return e && typeof e === "object" && knownVerdict(p.id, e.verdict);
    }}).length;
  }}

  function showProgress() {{
    progress.textContent = answeredCount() + " of " + passages.length + " answered";
  }}

  function restore() {{
    passages.forEach(function (p) {{
      var entry = store[p.id];
      if (!entry || typeof entry !== "object") {{ return; }}
      if (knownVerdict(p.id, entry.verdict)) {{ radioMaps[p.id][entry.verdict].checked = true; }}
      if (typeof entry.note === "string") {{ p.querySelector("textarea").value = entry.note; }}
    }});
  }}

  function entryFor(id) {{
    if (!store[id] || typeof store[id] !== "object") {{ store[id] = {{verdict: "", note: "", answered_at: ""}}; }}
    return store[id];
  }}

  document.addEventListener("change", function (ev) {{
    var t = ev.target;
    var article = t.closest("article.passage");
    if (!article || t.type !== "radio") {{ return; }}
    var entry = entryFor(article.id);
    entry.verdict = t.value;
    entry.answered_at = new Date().toISOString();
    save();
    showProgress();
  }});

  document.addEventListener("input", function (ev) {{
    var t = ev.target;
    var article = t.closest("article.passage");
    if (!article || t.tagName !== "TEXTAREA") {{ return; }}
    entryFor(article.id).note = t.value;
    save();
  }});

  function exportAnswers() {{
    var answers = [];
    passages.forEach(function (p) {{
      var e = store[p.id];
      if (e && typeof e === "object" && (e.verdict || e.note)) {{
        answers.push({{id: p.id, verdict: knownVerdict(p.id, e.verdict) ? e.verdict : "",
                      note: typeof e.note === "string" ? e.note : "",
                      answered_at: typeof e.answered_at === "string" ? e.answered_at : ""}});
      }}
    }});
    var out = {{format: "{ANSWERS_FORMAT}", page_hash: pageHash, exported_at: new Date().toISOString(), answers: answers}};
    var blob = new Blob([JSON.stringify(out, null, 2)], {{type: "application/json"}});
    var url = URL.createObjectURL(blob);
    var link = document.createElement("a");
    link.href = url;
    link.download = "review-answers-" + pageHash + ".json";
    document.body.appendChild(link);
    link.click();
    link.remove();
    window.setTimeout(function () {{ URL.revokeObjectURL(url); }}, 1000);
    say("Your answers were downloaded as a JSON file. It holds only your answers, not which version is which.");
  }}

  function clearAll() {{
    if (!window.confirm("Clear all answers on this page? This cannot be undone.")) {{ return; }}
    store = {{}};
    try {{ window.localStorage.removeItem(storageKey); }} catch (e) {{ /* nothing saved to remove */ }}
    passages.forEach(function (p) {{
      Array.prototype.forEach.call(p.querySelectorAll('input[type="radio"]'), function (r) {{ r.checked = false; }});
      p.querySelector("textarea").value = "";
    }});
    showProgress();
    say("All answers were cleared.");
  }}

  var audio = document.getElementById("audio-player");
  var fileInput = document.getElementById("audio-file");
  var objectUrl = null;

  fileInput.addEventListener("change", function () {{
    var file = fileInput.files && fileInput.files[0];
    if (!file) {{ return; }}
    if (objectUrl) {{ URL.revokeObjectURL(objectUrl); }}
    objectUrl = URL.createObjectURL(file);
    audio.src = objectUrl;
    audio.hidden = false;
    say("Audio loaded. It stays on this computer and is not uploaded.");
  }});

  document.addEventListener("click", function (ev) {{
    var button = ev.target.closest("button[data-act]");
    if (!button) {{ return; }}
    var act = button.getAttribute("data-act");
    if (act === "export") {{ exportAnswers(); return; }}
    if (act === "clear") {{ clearAll(); return; }}
    if (!audio.src) {{ say("Load the meeting audio file first (section: Audio)."); return; }}
    if (act === "stop") {{ audio.pause(); return; }}
    audio.currentTime = Math.max(0, Number(button.getAttribute("data-t")) - 5);
    var started = audio.play();
    if (started && started.catch) {{ started.catch(function () {{ say("The audio could not be played."); }}); }}
  }});

  Array.prototype.forEach.call(document.querySelectorAll("[data-js-only]"), function (el) {{ el.hidden = false; }});
  load();
  restore();
  showProgress();
  progress.setAttribute("aria-live", "polite");  // set after the first count, so it is not announced on load
}})();
"""

_BODY = """<a class="skip" href="#passages">Skip to the passages</a>
<header>
<h1>Review of changed passages</h1>
<p>{{ meeting }}</p>
</header>
<main id="main" tabindex="-1" data-page-hash="{{ page_hash }}">
<noscript><p class="panel">JavaScript is off. You can still read every passage and pick answers, but saving your answers, the download button, the progress count and the audio player all need JavaScript.</p></noscript>
<section aria-labelledby="how">
<h2 id="how">How this works</h2>
<div class="panel">
<p>The {{ passages|length }} passages below are places where two automatic transcripts of the same meeting differ. For each one you see Version A and Version B. Which transcript produced which version is hidden on purpose, and neither version is assumed to be better. Please judge each passage by what was actually said, and listen to the audio if you can.</p>
<ul>
<li>The time is where the passage starts in the recording (hours:minutes:seconds). Speaker labels are not shown, because the speaker labels in automatic transcripts are not reliable.</li>
<li>The only words that differ between Version A and Version B are the <mark class="chg">bold and underlined</mark> ones, and they are also written out under each version as "Changed words". Everything else in the passage is identical in both versions. A word is marked as a whole word, even when only part of it differs. Where one version has no word at the marked point, it says so.</li>
<li>A muted <span class="mask">[ ... ]</span> stands in for surrounding words that the two transcripts write differently (for example capital letters, punctuation or how a word is split) or that belong to another changed passage. It is the same in both versions, so it does not tell the versions apart; the other passage is named when there is one ("see passage 7"). Judge that other passage there.</li>
<li>The tag "contains a listed term" or "other change" only groups the passages. It says nothing about which version is right.</li>
<li>Choose one answer per passage. The note box is optional.</li>
<li>Saved answers are kept in this browser on this computer. Other pages opened from your computer in the same browser may be able to read them, so download your answers when you finish and clear them if the computer is shared.</li>
</ul>
</div>
<h3>Keeping the review blind</h3>
<div class="panel">
<p>To keep this review blind, copy this file (review.html) on its own into a separate, empty folder and open it from there. Please do not open other files from the results folder until you have finished. The key file (review-key.json) says which version is which and should be kept away from the reviewer.</p>
<p>Judge each passage by listening to the audio, not by spelling patterns, and do not try to work out which version is which.</p>
</div>
</section>
<section aria-labelledby="audio" data-js-only hidden>
<h2 id="audio">Audio (optional)</h2>
<p><label for="audio-file">Load the meeting audio file from your computer</label></p>
<p><input type="file" id="audio-file" accept="audio/*,.mp3,.m4a,.wav,.mp4"></p>
<p>The file is played in this page from your own computer. It is not uploaded, and this page makes no network requests. Without it, use the times to find each passage.</p>
<audio id="audio-player" controls hidden></audio>
</section>
<section aria-labelledby="progress-heading">
<h2 id="progress-heading">Your progress</h2>
<p id="progress">{{ passages|length }} passages to review</p>
<p id="notice" role="status"></p>
<p data-js-only hidden>
<button type="button" data-act="export">Download my answers (JSON)</button>
<button type="button" class="quiet" data-act="clear">Clear all answers</button>
</p>
</section>
<section aria-labelledby="passages">
<h2 id="passages">Passages</h2>
{% for p in passages %}<article class="passage" id="{{ p.id }}" aria-labelledby="{{ p.id }}-h">
<h3 id="{{ p.id }}-h">Passage {{ p.number }} of {{ passages|length }}, at <time datetime="{{ p.iso }}">{{ p.clock }}</time></h3>
<p class="meta"><span class="tag">Group: {{ group_text[p.group] }}</span>{% if p.agenda %} {{ p.agenda }}{% endif %}</p>
<div class="versions">
{% for label, v in (("A", p.a), ("B", p.b)) %}<div class="version" role="group" aria-labelledby="{{ p.id }}-{{ label|lower }}">
<h4 id="{{ p.id }}-{{ label|lower }}">Version {{ label }}</h4>
<p>{% for kind, text in v.parts %}{% if not loop.first %} {% endif %}{% if kind == "chg" %}<mark class="chg"><span class="vh">[changed words: </span>{{ text }}<span class="vh">]</span></mark>{% elif kind == "mask" %}<span class="mask"><span aria-hidden="true">[ ... {% if text %}see {{ text }} {% endif %}]</span><span class="vh">[some words are left out here because the two source transcripts disagree about them{% if text %}; see {{ text }}{% endif %}]</span></span>{% elif kind == "gap" %}<mark class="chg"><span class="vh">[changed: </span>(no word here)<span class="vh">]</span></mark>{% else %}{{ text }}{% endif %}{% endfor %}</p>
<p class="chgd">{% if v.changed %}Changed words: &ldquo;{{ v.changed }}&rdquo;{% else %}Changed words: none; this version has no word at the marked point{% endif %}</p>
</div>
{% endfor %}</div>
<fieldset>
<legend>Which version is right? Passage {{ p.number }}</legend>
{% for value, text in verdicts %}<div class="choice"><input type="radio" name="{{ p.id }}-verdict" id="{{ p.id }}-v-{{ value }}" value="{{ value }}"><label for="{{ p.id }}-v-{{ value }}">{{ text }}</label></div>
{% endfor %}</fieldset>
<div class="note">
<label for="{{ p.id }}-note">Correct wording or note (optional)<span class="vh"> for passage {{ p.number }}</span></label>
<textarea id="{{ p.id }}-note" name="{{ p.id }}-note" rows="3"></textarea>
</div>
<p class="audio-ctl" data-js-only hidden>
<button type="button" class="quiet" data-act="play" data-t="{{ p.seconds }}">Play from 5 seconds before<span class="vh"> passage {{ p.number }}</span></button>
<button type="button" class="quiet" data-act="stop">Stop<span class="vh"> audio</span></button>
</p>
</article>
{% endfor %}</section>
</main>
<footer>
<p>This page was generated from local files and makes no network requests. Answers stay in this browser until you download them.</p>
</footer>
"""

_VERDICT_LABELS = (
    ("a", "Version A is right"),
    ("b", "Version B is right"),
    ("both_wrong", "Both are wrong (type the correct wording below)"),
    ("both_ok", "Both are acceptable"),
    ("cannot_tell", "Cannot tell from the audio"),
)

_ENV = Environment(autoescape=True)
_BODY_TEMPLATE = _ENV.from_string(_BODY)


def _csp_hash(text: str) -> str:
    """The Content-Security-Policy source for inline text: 'sha256-' and the base64 SHA-256 digest, in quotes."""
    return (
        "'sha256-"
        + base64.b64encode(hashlib.sha256(text.encode()).digest()).decode()
        + "'"
    )


def content_security_policy() -> str:
    """No external origin anywhere; inline CSS and JS are allowed by hash only; blob: for audio only."""
    return (
        f"default-src 'none'; script-src {_csp_hash(JS)}; style-src {_csp_hash(CSS)}; "
        "media-src blob:; base-uri 'none'; form-action 'none'"
    )


def render_review_page(passages: list[Passage]) -> str:
    """Render the complete review page with its CSS and JS inline and a hash-only Content-Security-Policy.

    Args:
        passages (list[Passage]): The passages to show, in time order.

    Returns:
        str: The HTML document.
    """
    body = _BODY_TEMPLATE.render(
        passages=passages,
        meeting=MEETING_TITLE,
        page_hash=page_hash(passages),
        group_text=GROUP_TEXT,
        verdicts=_VERDICT_LABELS,
    )
    title = _ENV.from_string("{{ t }}").render(
        t=f"Review of changed passages: {MEETING_TITLE}"
    )
    return (
        '<!DOCTYPE html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f'<meta http-equiv="Content-Security-Policy" content="{content_security_policy()}">\n'
        f"<title>{title}</title>\n<style>{CSS}</style>\n</head>\n<body>\n{body}"
        f"<script>{JS}</script>\n</body>\n</html>\n"
    )


def key_document(
    key: list[KeyEntry], passages: list[Passage], seed: int, runs: dict[str, str]
) -> JSON:
    """The key file's content: format, page hash, seed, run names and the key entries.

    Args:
        key (list[KeyEntry]): The key entries, one per passage.
        passages (list[Passage]): The passages on the page, hashed so the key can be matched to the page.
        seed (int): The review's seed.
        runs (dict[str, str]): The folder names of the baseline and key-term runs, by run role.

    Returns:
        JSON: The document to write as the key file.
    """
    return {
        "format": KEY_FORMAT,
        "page_hash": page_hash(passages),
        "seed": seed,
        "runs": runs,
        "passages": [asdict(k) for k in key],
    }


def _load_transcript(path: Path) -> Transcript:
    """The transcript stored as JSON at `path`."""
    return Transcript.from_dict(json.loads(path.read_text(encoding="utf-8")))


def _existing_key(key_path: Path) -> JSON | None:
    """The key file already on disk as a dict, None if there is none; anything else is an error."""
    if not key_path.exists():
        return None
    try:
        found = json.loads(key_path.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError) as exc:
        msg = (
            f"{key_path} exists but cannot be read ({type(exc).__name__}); pass --replace to "
            "overwrite both files"
        )
        raise ReviewError(msg) from exc
    if not isinstance(found, dict):
        msg = f"{key_path} exists but is not a review key; pass --replace to overwrite both files"
        raise ReviewError(msg)
    return cast("JSON", found)


_TEMPORARY_TRIES = 20
_PAGE_MODE = 0o666  # before the umask: the usual file mode
_KEY_MODE = 0o600  # the key unblinds the review


def _create_temporary(target: Path, mode: int) -> tuple[int, Path]:
    """A new file next to `target`, created with `mode` (the kernel applies the umask; the process-wide
    umask is never touched). O_EXCL means an existing file is never reused or followed."""
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_CLOEXEC", 0)
    for _ in range(_TEMPORARY_TRIES):
        name = target.parent / f".{target.name}.{secrets.token_hex(6)}.tmp"
        try:
            return os.open(name, flags, mode), name
        except FileExistsError:
            continue
    msg = f"cannot create a temporary file next to {target}"
    raise ReviewError(msg)


def _sync_folder(folder: Path) -> None:
    """Flush the folder entry of a rename to disk, where the platform allows opening a folder."""
    try:
        handle = os.open(folder, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    except OSError:
        return  # not supported here (for example on Windows); the files themselves are already synced
    try:
        os.fsync(handle)
    except OSError:
        pass  # some filesystems refuse to sync a folder; the renames still happened
    finally:
        os.close(handle)


def _write_atomically(files: list[tuple[Path, str, int]]) -> None:
    """Write each (path, text, mode) to a temporary name in its own folder, then rename them in order.

    Every temporary file is written and synced before the first rename, so a crash while rendering or
    writing leaves the old files untouched. The page is renamed first and the key last, and the folder is
    synced after the last rename. A crash between the two renames leaves the new page next to the old key
    (on a first build: a page with no key); it never leaves a key whose page is missing. That state is not
    repaired automatically: the tally refuses answers whose page_hash differs from the key's, and running
    review-page again rewrites both files from the old key's seed, or refuses if the passages changed.
    """
    temporaries: list[tuple[Path, Path]] = []
    try:
        for target, text, mode in files:
            handle, name = _create_temporary(target, mode)
            with os.fdopen(handle, "w", encoding="utf-8") as out:
                temporaries.append((name, target))
                out.write(text)
                out.flush()
                os.fsync(out.fileno())
        for temporary, target in temporaries:
            os.replace(temporary, target)
        done = {target.parent for _, target in temporaries}
        temporaries.clear()
        for folder in done:
            _sync_folder(folder)
    finally:
        for temporary, _ in temporaries:
            temporary.unlink(missing_ok=True)


def write_review(
    run_dir: Path,
    baseline_dir: Path,
    agenda: list[JSON],
    seed: int | None = None,
    *,
    replace: bool = False,
) -> tuple[Path, Path, int]:
    """Write review.html and review-key.json next to the key-term run's files; never touches the rest.

    `seed` None draws a fresh 64-bit seed. An existing key file for the same passages keeps its own seed, so
    rebuilding is idempotent; with --replace (or a different passage set) a fresh seed is drawn.
    """
    diff = json.loads((run_dir / "diff-vs-baseline.json").read_text(encoding="utf-8"))
    base, book = (
        _load_transcript(baseline_dir / "normalized.json"),
        _load_transcript(run_dir / "normalized.json"),
    )
    key_path, html_path = run_dir / "review-key.json", run_dir / "review.html"
    existing = _existing_key(key_path)
    if (
        seed is None
        and existing is not None
        and not replace
        and isinstance(existing.get("seed"), int)
    ):
        seed = existing["seed"]
    if seed is None:
        seed = secrets.randbits(SEED_BITS)
    passages, key = build_passages(diff, base, book, agenda, seed)
    document = key_document(
        key, passages, seed, {RUN_BASELINE: baseline_dir.name, RUN_BOOK: run_dir.name}
    )
    if (
        existing is not None
        and not replace
        and existing.get("page_hash") != document["page_hash"]
    ):
        msg = (
            f"{key_path} belongs to a different page (hash {existing.get('page_hash')}); answers saved for it "
            "would no longer tally. Pass --replace to overwrite both files."
        )
        raise ReviewError(msg)
    _write_atomically(
        [
            (html_path, render_review_page(passages), _PAGE_MODE),
            (key_path, json.dumps(document, indent=2) + "\n", _KEY_MODE),
        ]
    )
    return html_path, key_path, len(passages)


# ---------------------------------------------------------------------------------------------------
# What the review cannot hide (for the organiser: printed by review-page and at the top of review-tally,
# never put on the page, because it describes how a version can be identified)

_TERM_STOPWORDS = frozenset({"the", "and", "for"})
DIFF_FILE = "diff-vs-baseline.json"
BASELINE_RUN_TEXT = "7-term run"
BOOK_RUN_TEXT = "69-term run"


def _optional_diff(folder: Path) -> JSON | None:
    """The diff file next to the key, or None if it is missing or unusable (the counts are then skipped)."""
    try:
        return _read_json(folder / DIFF_FILE, "comparison")
    except ReviewError:
        return None


def _residual_counts(
    diff: JSON | None, terms: list[str] | None
) -> dict[str, int] | None:
    """Count the diff file's passages by which run holds a listed term and by empty marked points.

    The keys are "listed", "listed_book_only", "listed_baseline_only", "other", "empty_baseline" and
    "empty_book"; "other_book_word" is added when a term list is given.

    Args:
        diff (JSON | None): The decoded diff file, or None if it was not found.
        terms (list[str] | None): The key-term list, or None if it was not found.

    Returns:
        dict[str, int] | None: The counts, or None when the diff file has no list of passages.
    """
    found = diff.get("passages") if isinstance(diff, dict) else None
    if not isinstance(found, list):
        return None
    rows = [cast("JSON", p) for p in cast("list[object]", found) if isinstance(p, dict)]

    def text(row: JSON, name: str) -> str:
        """The row's field `name` if it is text, otherwise an empty string."""
        value = row.get(name)
        return value if isinstance(value, str) else ""

    def runs_with_a_listed_term(row: JSON) -> set[str]:
        """The run names that appear in the row's `terms` mapping."""
        found_terms = row.get("terms")
        if not isinstance(found_terms, dict):
            return set()
        return {
            run
            for value in cast("JSON", found_terms).values()
            if isinstance(value, list)
            for run in cast("list[object]", value)
            if isinstance(run, str)
        }

    listed = [r for r in rows if r.get("involves_listed_term") is True]
    other = [r for r in rows if r.get("involves_listed_term") is not True]
    counts = {
        "listed": len(listed),
        "listed_book_only": sum(
            1 for r in listed if runs_with_a_listed_term(r) == {RUN_BOOK}
        ),
        "listed_baseline_only": sum(
            1 for r in listed if runs_with_a_listed_term(r) == {RUN_BASELINE}
        ),
        "other": len(other),
        "empty_baseline": sum(1 for r in rows if not text(r, "baseline_text").strip()),
        "empty_book": sum(1 for r in rows if not text(r, "book_text").strip()),
    }
    if terms is not None:
        vocabulary = {
            t
            for term in terms
            for t in tokens(term)
            if len(t) > 2 and t not in _TERM_STOPWORDS
        }
        counts["other_book_word"] = sum(
            1
            for r in other
            if set(tokens(text(r, "book_text"))) & vocabulary
            and not set(tokens(text(r, "baseline_text"))) & vocabulary
        )
    return counts


def _balance(key: JSON) -> dict[str, tuple[int, int]]:
    """group -> (passages where Version A is the baseline, passages), from the key."""
    out = {GROUP_LISTED: [0, 0], GROUP_OTHER: [0, 0]}
    entries = key.get("passages")
    for candidate in cast("list[object]", entries) if isinstance(entries, list) else []:
        entry = _as_json(candidate)
        if entry is not None and entry.get("group") in out:
            out[entry["group"]][1] += 1
            out[entry["group"]][0] += entry.get("a") == RUN_BASELINE
    return {group: (a, n) for group, (a, n) in out.items()}


def limits_text(key: JSON, diff: JSON | None, terms: list[str] | None) -> str:
    """The honest list of what a reader of the page, or a person with the repository, can still work out.

    Counts come from the diff file (and the term list, for the other-change group) and from the key, never
    from constants, so they stay true for another meeting. Without the diff file they are marked "not computed".
    """
    counts = _residual_counts(diff, terms)
    balance = _balance(key)
    runs = "the baseline run was given the 7 standing terms in config/keyterms.txt"
    lines = [
        (
            "Limits of this review (read before the numbers). They bound what a blinded result can show: the "
            "tally below is one reviewer's judgments, not an accuracy rate."
        ),
        (
            f"- Runs: {runs}; the key-term run was given the 69-term list (the {BOOK_RUN_TEXT}). The baseline is "
            f"the {BASELINE_RUN_TEXT}."
        ),
        (
            "- Files: the key file and the other files in the run folder (diff-vs-baseline.json, transcript.html, "
            "normalized.json, raw/, summary.json and the folder names) name the runs and both wordings. For a "
            "blinded review, copy review.html alone into an empty folder and keep review-key.json out of the "
            "reviewer's reach."
        ),
        (
            "- Earlier judgments of these passages, with both runs' wording at these timestamps, are recorded in the "
            "repository history."
        ),
    ]
    if counts is None:
        lines += [
            (
                f"- Counts of which run holds a listed term, and of empty marked points: not computed "
                f"(the comparison file {DIFF_FILE} was not found next to the key, or could not be read)."
            )
        ]
    else:
        n, book, base = (
            counts["listed"],
            counts["listed_book_only"],
            counts["listed_baseline_only"],
        )
        lines += [
            (
                f"- 'Contains a listed term' group ({_passages(n)}): the listed term appears only in the {BOOK_RUN_TEXT}'s "
                f"version in {book} and only in the {BASELINE_RUN_TEXT}'s in {base} (the rest: {n - book - base}). A "
                f"reviewer who knows or guesses the 69-term list can pick out the {BOOK_RUN_TEXT}'s version in about "
                f"{book} of {_passages(n)}, so read this group's results with that limit in mind."
            ),
        ]
        if "other_book_word" in counts:
            lines += [
                (
                    f"- 'Other change' group ({_passages(counts['other'])}): the {BOOK_RUN_TEXT}'s changed words "
                    f"share a word with the list, and the {BASELINE_RUN_TEXT}'s do not, in up to "
                    f"{counts['other_book_word']} of {_passages(counts['other'])}."
                )
            ]
        else:
            lines += [
                (
                    "- 'Other change' group: the count of passages that share a word with the 69-term list "
                    "is not computed (the term list was not found)."
                )
            ]
        empty = counts["empty_baseline"]
        lines += [
            (
                f"- Run style: {_passages(empty)} {'has' if empty == 1 else 'have'} no word at the marked point in "
                f"the {BASELINE_RUN_TEXT} and {counts['empty_book']} in the {BOOK_RUN_TEXT}; an empty marked "
                "point can point to a run."
            )
        ]
    lines += [
        (
            "- The agenda item numbers can be matched against the public agenda, which hints at the topic and the "
            "spelling."
        ),
        "- Spelling consistency: once one passage is settled, a consistent spelling elsewhere settles others.",
        (
            f"- Balance: Version A is the baseline in {balance[GROUP_LISTED][0]} of {balance[GROUP_LISTED][1]} "
            f"listed-term passages and {balance[GROUP_OTHER][0]} of {balance[GROUP_OTHER][1]} other-change passages. "
            "The split is balanced within each group, so once most of a group is settled the rest is constrained."
        ),
        (
            "- Saved answers sit in the browser's local storage, shared by pages opened from file:// (verdicts and "
            "notes only, never which run is which)."
        ),
    ]
    return "\n".join(lines)


def organiser_limits(run_dir: Path, terms: list[str] | None) -> str:
    """limits_text for the files review-page just wrote."""
    return limits_text(
        _read_json(run_dir / "review-key.json", "key"), _optional_diff(run_dir), terms
    )


# ---------------------------------------------------------------------------------------------------
# Tally

OUTCOMES = (
    ("book_right", "book run right"),
    ("baseline_right", "baseline right"),
    ("both_wrong", "both wrong"),
    ("both_ok", "both acceptable"),
    ("cannot_tell", "cannot tell"),
    ("unanswered", "unanswered"),
)


@dataclass(frozen=True)
class Correction:
    """A note the reviewer typed on one passage, with the passage's time, group and verdict."""

    time: str
    group: str
    verdict: str
    note: str


@dataclass(frozen=True)
class Tally:
    """The result of tallying the answers against the key: counts and totals per group, notes and run names."""

    counts: dict[str, dict[str, int]]  # group -> outcome -> count
    totals: dict[str, int]  # group -> passages
    corrections: list[Correction]
    runs: dict[str, str]


def resolve_outcome(verdict: str, entry: JSON) -> str:
    """The outcome of one answer once Version A and B are resolved to runs."""
    if verdict in ("a", "b"):
        return "baseline_right" if entry[verdict] == RUN_BASELINE else "book_right"
    if verdict in ("both_wrong", "both_ok", "cannot_tell"):
        return verdict
    return "unanswered"


_BIDI = {
    chr(c)
    for c in (0x061C, 0x200E, 0x200F, *range(0x202A, 0x202F), *range(0x2066, 0x206A))
}


def clean_text(text: str, limit: int | None = None) -> str:
    """Printable text only: control characters (C0, C1, ESC, DEL), bidi marks and overrides and lone surrogates go."""
    text = text.encode("utf-8", "replace").decode("utf-8")
    text = "".join(c for c in text if c not in _BIDI)
    text = "".join(" " if unicodedata.category(c) == "Cc" else c for c in text)
    text = " ".join(text.split())
    if limit is not None and len(text) > limit:
        text = text[:limit].rstrip() + "\u2026"
    return text


def _as_json(value: object) -> JSON | None:
    """The value itself if it is a decoded JSON object (a dict), else None.

    Args:
        value (object): Any value taken from a decoded document.

    Returns:
        JSON | None: The same dict typed as a JSON object, or None when the value is not a dict.
    """
    return cast("JSON", value) if isinstance(value, dict) else None


def _short(value: object) -> str:
    """The value's repr, cleaned and cut to 60 characters, for an error message."""
    return clean_text(repr(value), 60)


_ANSWER_KEYS = {"format", "page_hash", "exported_at", "answers"}
_ITEM_KEYS = {"id", "verdict", "note", "answered_at"}
_ENTRY_RUNS = (RUN_BASELINE, RUN_BOOK)


def _check_key(key: JSON) -> dict[str, JSON]:
    """The key's passages by id, after checking every field the tally reads."""
    if key.get("format") != KEY_FORMAT:
        msg = f"the key file is not an {KEY_FORMAT} file"
        raise ReviewError(msg)
    if not isinstance(key.get("page_hash"), str):
        msg = "the key file has no page_hash text"
        raise ReviewError(msg)
    if "runs" in key and not (
        isinstance(key["runs"], dict)
        and all(
            isinstance(k, str) and isinstance(v, str)
            for k, v in cast("dict[object, object]", key["runs"]).items()
        )
    ):
        msg = "the key file's 'runs' is not a mapping of text to text"
        raise ReviewError(msg)
    entries = key.get("passages")
    if not isinstance(entries, list):
        msg = "the key file has no 'passages' list"
        raise ReviewError(msg)
    by_id: dict[str, JSON] = {}
    for candidate in cast("list[object]", entries):
        entry = _as_json(candidate)
        if entry is None or not isinstance(entry.get("id"), str):
            msg = f"the key file has a passage without a text id: {_short(candidate)}"
            raise ReviewError(msg)
        sides = (entry.get("a"), entry.get("b"))
        if (
            entry.get("group") not in (GROUP_LISTED, GROUP_OTHER)
            or not isinstance(entry.get("time"), str)
            or not all(isinstance(side, str) for side in sides)
            or set(sides) != set(_ENTRY_RUNS)
        ):
            msg = (
                f"the key file's passage {_short(entry['id'])} has a bad group, time, or a/b value "
                "(a and b must be the two runs, one each)"
            )
            raise ReviewError(msg)
        if entry["id"] in by_id:
            msg = f"the key file repeats passage id {_short(entry['id'])}"
            raise ReviewError(msg)
        by_id[entry["id"]] = entry
    return by_id


def _parse_answers(answers: JSON, key: JSON) -> dict[str, tuple[str, str]]:
    """Check an answers export against the key and return each answered passage's verdict and note.

    Args:
        answers (JSON): The decoded answers export.
        key (JSON): The decoded key file, which must belong to the same page.

    Returns:
        dict[str, tuple[str, str]]: The passage id mapped to its (verdict, note); a missing verdict or note
            is an empty string.

    Raises:
        ReviewError: If the export is not in the expected format, was saved for another page, has keys,
            ids, verdicts, notes or timestamps it should not have, or answers a passage twice.
    """
    known = _check_key(key)
    extra = set(answers) - _ANSWER_KEYS
    if answers.get("format") != ANSWERS_FORMAT:
        msg = f"the answers file is not an {ANSWERS_FORMAT} export"
        raise ReviewError(msg)
    if extra:
        msg = f"the answers file has keys an export never has: {_short(sorted(extra, key=str))}"
        raise ReviewError(msg)
    if answers.get("page_hash") != key.get("page_hash"):
        msg = (
            f"refusing to tally: the answers were saved for page {_short(answers.get('page_hash'))} but the key "
            f"is for page {_short(key.get('page_hash'))}. Use the key file generated together with that page."
        )
        raise ReviewError(msg)
    entries = answers.get("answers")
    if not isinstance(entries, list):
        msg = "the answers file has no 'answers' list"
        raise ReviewError(msg)
    parsed: dict[str, tuple[str, str]] = {}
    for candidate in cast("list[object]", entries):
        item = _as_json(candidate)
        if (
            item is None
            or not isinstance(item.get("id"), str)
            or item["id"] not in known
        ):
            msg = f"answer for an id that is not in the key: {_short(candidate)}"
            raise ReviewError(msg)
        if set(item) - _ITEM_KEYS:
            msg = f"an answer has keys an export never has: {_short(sorted(set(item) - _ITEM_KEYS, key=str))}"
            raise ReviewError(msg)
        if item["id"] in parsed:
            msg = f"two answers for the same passage id {item['id']}"
            raise ReviewError(msg)
        verdict, note = item.get("verdict"), item.get("note")
        if verdict is None:
            verdict = ""
        if not isinstance(verdict, str) or (verdict and verdict not in VERDICTS):
            msg = f"unknown verdict {_short(verdict)} for passage id {item['id']}"
            raise ReviewError(msg)
        if note is not None and not isinstance(note, str):
            msg = f"the note for passage id {item['id']} is not text"
            raise ReviewError(msg)
        if item.get("answered_at") is not None and not isinstance(
            item["answered_at"], str
        ):
            msg = f"answered_at for passage id {item['id']} is not text"
            raise ReviewError(msg)
        parsed[item["id"]] = (verdict, note or "")
    return parsed


def tally(answers: JSON, key: JSON) -> Tally:
    """Resolve each answer to a run through the key and count the outcomes per group.

    Passages without an answer count as unanswered. A ReviewError from the checks on the key or the
    answers is passed on.

    Args:
        answers (JSON): The decoded answers export.
        key (JSON): The decoded key file.

    Returns:
        Tally: The counts, totals, typed notes and run names.
    """
    given = _parse_answers(answers, key)
    counts = {
        g: dict.fromkeys((o for o, _ in OUTCOMES), 0)
        for g in (GROUP_LISTED, GROUP_OTHER)
    }
    totals = dict.fromkeys(counts, 0)
    corrections: list[Correction] = []
    for entry in key["passages"]:
        group = entry["group"]
        verdict, note = given.get(entry["id"], ("", ""))
        totals[group] += 1
        counts[group][resolve_outcome(verdict, entry)] += 1
        if note.strip():
            corrections.append(
                Correction(
                    clean_text(entry["time"], 20),
                    group,
                    verdict,
                    clean_text(note, MAX_NOTE_CHARS),
                )
            )
    corrections.sort(key=lambda c: c.time)
    runs = {k: clean_text(v, 80) for k, v in dict(key.get("runs", {})).items()}
    return Tally(counts, totals, corrections, runs)


def _line(counts: dict[str, int]) -> str:
    """The counts as "label: n" pairs, in OUTCOMES order, joined by commas."""
    return ", ".join(f"{label}: {counts[name]}" for name, label in OUTCOMES)


def _passages(n: int) -> str:
    """ "1 passage" or "n passages"."""
    return f"{n} passage" if n == 1 else f"{n} passages"


def format_tally(result: Tally, limits: str = "") -> str:
    """Format the tally as plain text: counts per group and overall, then the reviewer's notes.

    Args:
        result (Tally): The tally to format.
        limits (str): Text for the top of the report, such as the limits of the review; left out when empty.

    Returns:
        str: The report.
    """
    total = sum(result.totals.values())
    unanswered = sum(c["unanswered"] for c in result.counts.values())
    overall = {
        name: sum(c[name] for c in result.counts.values()) for name, _ in OUTCOMES
    }
    runs = result.runs
    lines = [
        *([limits, ""] if limits else []),
        f"Review tally: {total - unanswered} of {_passages(total)} answered.",
        (
            f"These are one reviewer's judgments on {_passages(total)} where two runs differ. They are not an "
            f"accuracy rate over the transcript, and no improvement is claimed. {SPOT_TERMS_NOTE}, so the "
            "spot-term results are partly in-sample."
        ),
        (
            f"baseline = {runs.get(RUN_BASELINE, 'the baseline run')} ({BASELINE_DESCRIPTION}); "
            f"book run = {runs.get(RUN_BOOK, 'the key-term run')} ({BOOK_DESCRIPTION})."
        ),
        "",
    ]
    for group in (GROUP_LISTED, GROUP_OTHER):
        lines += [
            f"{GROUP_TEXT[group].capitalize()} ({_passages(result.totals[group])}):",
            f"  {_line(result.counts[group])}",
        ]
    lines += [f"All passages ({total}):", f"  {_line(overall)}", ""]
    if result.corrections:
        lines.append(
            f"Notes and corrections typed by the reviewer ({len(result.corrections)}):"
        )
        for c in result.corrections:
            kind = "correction" if c.verdict == "both_wrong" else "note"
            lines.append(f"  {c.time} [{GROUP_TEXT[c.group]}] {kind}: {c.note}")
    else:
        lines.append("No notes or corrections were typed.")
    return "\n".join(lines)


def _read_capped(path: Path, label: str) -> bytes:
    """The raw bytes of a regular file, capped at MAX_JSON_BYTES.

    The file is opened without blocking (a named pipe with no writer would otherwise hang the open) and
    checked on the open handle, so a pipe, a device or a folder is refused instead of read, with no gap
    between the check and the read. At most MAX_JSON_BYTES + 1 bytes are read, whatever the size says.
    A folder is also refused up front, before opening: Windows raises PermissionError when a folder is
    opened as a file, which would hide the real reason behind an unrelated error.

    Args:
        path (Path): The file to read.
        label (str): A short name for the file, used in error messages ("key" or "answers").

    Returns:
        bytes: The file's bytes, at most MAX_JSON_BYTES long.

    Raises:
        ReviewError: If the file is not a regular file, or is longer than MAX_JSON_BYTES.
        OSError: If the file cannot be opened or read.
    """
    not_regular = f"the {label} file is not a regular file; not reading it"
    # #ASSUME: opening a folder fails with PermissionError on Windows, before any type check can run.
    # #VERIFY: the folder case in test_a_regular_file_is_read_and_a_pipe_with_no_writer_or_a_folder_is_refused
    # must report "not a regular file" on every OS. The fstat check below stays: it is the race-free one.
    if path.is_dir():
        raise ReviewError(not_regular)
    fd = os.open(
        path,
        os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_CLOEXEC", 0),
    )
    try:
        regular = stat.S_ISREG(os.fstat(fd).st_mode)
    except OSError:
        os.close(fd)
        raise
    if not regular:
        os.close(fd)
        raise ReviewError(not_regular)
    with os.fdopen(fd, "rb") as stream:
        raw = stream.read(MAX_JSON_BYTES + 1)
    if len(raw) > MAX_JSON_BYTES:
        msg = f"the {label} file is too large (over {MAX_JSON_BYTES} bytes); not reading it"
        raise ReviewError(msg)
    return raw


def _read_json(path: Path, label: str) -> JSON:
    """A JSON object from a regular file, or a ReviewError; never an uncaught exception on hostile input.

    The bytes come from _read_capped, so a pipe, a device, a folder or an oversized file is refused instead of
    read. Any read, decode or parse failure is reported as a ReviewError.

    Args:
        path (Path): The file to read.
        label (str): A short name for the file, used in error messages ("key" or "answers").

    Returns:
        JSON: The parsed top-level JSON object.

    Raises:
        ReviewError: If the file cannot be read, is not a regular file, is too large, is not valid UTF-8 JSON,
            or does not hold a JSON object.
    """
    try:
        raw = _read_capped(path, label)
        data = json.loads(raw.decode("utf-8"))
    except ReviewError:
        raise
    except (
        OSError,
        ValueError,
        RecursionError,
    ) as exc:  # includes UnicodeDecodeError and JSONDecodeError
        msg = f"cannot read the {label} file: {type(exc).__name__}"
        raise ReviewError(msg) from exc
    if not isinstance(data, dict):
        msg = f"the {label} file is not a JSON object"
        raise ReviewError(msg)
    return cast("JSON", data)


def tally_files(
    answers_path: Path, key_path: Path, terms: list[str] | None = None
) -> str:
    """Read the answers and key files and return the formatted tally with the review's limits.

    The comparison file is looked for next to the key file; without it the counts that need it are marked
    as not computed. A ReviewError from reading or checking the files is passed on.

    Args:
        answers_path (Path): The answers export.
        key_path (Path): The key file written with the page.
        terms (list[str] | None): The key-term list, or None if it is not available.

    Returns:
        str: The report, starting with the limits.
    """
    key = _read_json(key_path, "key")
    result = tally(_read_json(answers_path, "answers"), key)
    return format_tally(
        result, limits_text(key, _optional_diff(key_path.parent), terms)
    )
