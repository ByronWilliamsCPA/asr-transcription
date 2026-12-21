"""Render a Transcript as one accessible HTML page, identical for every contender."""

from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass
from typing import TYPE_CHECKING

from jinja2 import Environment

from .config import MEETING_TITLE

if TYPE_CHECKING:
    from collections.abc import Sequence

    from .schema import JSON, Segment, Transcript

MAX_TURN_SECONDS = 120.0


def fmt_clock(seconds: float) -> str:
    """Format a time as hh:mm:ss, dropping the fraction of a second.

    Args:
        seconds (float): The time in seconds.

    Returns:
        str: The clock text, for example "01:02:03".
    """
    total = int(seconds)
    return f"{total // 3600:02d}:{total % 3600 // 60:02d}:{total % 60:02d}"


@dataclass(frozen=True)
class Turn:
    """One block of the page: a run of same-speaker speech, or a single sound cue."""

    start: float
    end: float
    speaker: str | None
    text: str
    kind: str
    timed: bool = True

    @property
    def clock(self) -> str:
        """The start time as hh:mm:ss.

        Returns:
            str: The clock text.
        """
        return fmt_clock(self.start)

    @property
    def iso(self) -> str:
        """The start time as an ISO 8601 duration for the `datetime` attribute of a time element.

        Returns:
            str: The duration, for example "PT1H2M3S".
        """
        total = int(self.start)
        return f"PT{total // 3600}H{total % 3600 // 60}M{total % 60}S"


@dataclass(frozen=True)
class Section:
    """A headed group of turns on the page."""

    id: str
    title: str
    turns: list[Turn]


def section_starts(
    last_start: float, agenda: list[JSON], block_seconds: float = 600.0
) -> tuple[list[float], list[str]]:
    """Section start times and titles, sorted by start; shared by merging and bucketing.

    Args:
        last_start (float): The latest timed start; sets how many time blocks there are without an agenda.
        agenda (list[JSON]): Agenda entries with `start` and `title`; empty for fixed time blocks.
        block_seconds (float): The length of each time block when there is no agenda.

    Returns:
        tuple[list[float], list[str]]: The section start times and the matching titles. With an agenda
            that starts after 0, an "Opening" section at 0 is added.
    """
    if agenda:
        items = sorted(
            ((float(a["start"]), a["title"]) for a in agenda), key=lambda item: item[0]
        )
        starts = [start for start, _ in items]
        titles = [title for _, title in items]
        if starts[0] > 0:
            starts.insert(0, 0.0)
            titles.insert(0, "Opening")
    else:
        count = int(last_start // block_seconds) + 1
        starts = [i * block_seconds for i in range(count)]
        titles = [f"{fmt_clock(s)} to {fmt_clock(s + block_seconds)}" for s in starts]
    return starts, titles


def merge_turns(
    segments: list[Segment],
    max_gap: float = 3.0,
    boundaries: Sequence[float] = (),
    max_turn_seconds: float = MAX_TURN_SECONDS,
) -> list[Turn]:
    """Join same-speaker speech segments, never across a boundary or beyond max_turn_seconds.

    Segments are taken in start order. Only timed speech segments with a known speaker, the same speaker
    as the turn before, and a gap of at most `max_gap` are joined.

    Args:
        segments (list[Segment]): The transcript's segments.
        max_gap (float): The longest silence, in seconds, that still joins two segments.
        boundaries (Sequence[float]): Times that a turn may not span, such as section starts.
        max_turn_seconds (float): The longest a joined turn may run from its first start.

    Returns:
        list[Turn]: The turns in start order.
    """
    cuts = sorted(boundaries)
    turns: list[Turn] = []
    for seg in sorted(segments, key=lambda s: s.start):
        prev = turns[-1] if turns else None
        if (
            prev
            and seg.kind == "speech"
            and prev.kind == "speech"
            and seg.timed
            and prev.timed
            and seg.speaker is not None
            and seg.speaker == prev.speaker
            and seg.start - prev.end <= max_gap
            and bisect_right(cuts, seg.start) == bisect_right(cuts, prev.start)
            and max(prev.end, seg.end) - prev.start <= max_turn_seconds
        ):
            turns[-1] = Turn(
                prev.start,
                max(prev.end, seg.end),
                prev.speaker,
                prev.text + " " + seg.text,
                "speech",
            )
        else:
            turns.append(
                Turn(seg.start, seg.end, seg.speaker, seg.text, seg.kind, seg.timed)
            )
    return turns


def timed_last_start(turns_or_segments: Sequence[Turn] | Sequence[Segment]) -> float:
    """Latest start among timed items; untimed blocks carry only a part start and never set the end boundary.

    Args:
        turns_or_segments (Sequence[Turn] | Sequence[Segment]): The items to look at.

    Returns:
        float: The latest start of a timed item, or 0.0 when there is none.
    """
    return max((item.start for item in turns_or_segments if item.timed), default=0.0)


def build_sections(
    turns: list[Turn], agenda: list[JSON], block_seconds: float = 600.0
) -> list[Section]:
    """Sections in chronological order of content start.

    Timed turns get agenda (or time-block) headings. An untimed turn carries only its part start, so
    an agenda heading could claim content the part does not hold: each untimed part gets a plain
    "Part starting at hh:mm:ss" heading and no agenda title. An untimed part splits the timed turns
    around it into separate runs, each bucketed by agenda as usual; an agenda heading that reappears
    after an untimed part reads "<title> (continued)".

    Args:
        turns (list[Turn]): The page's turns.
        agenda (list[JSON]): Agenda entries with `start` and `title`; empty for fixed time blocks.
        block_seconds (float): The length of each time block when there is no agenda.

    Returns:
        list[Section]: The sections, with ids s0, s1 and so on.
    """
    ordered = sorted(
        turns, key=lambda t: (t.start, not t.timed)
    )  # stable; timed first at an equal start
    starts, titles = section_starts(timed_last_start(turns), agenda, block_seconds)
    headings: list[tuple[str, list[Turn]]] = []
    seen_buckets: set[int] = set()
    run: list[Turn] = []
    part: list[Turn] = []

    def flush_run() -> None:
        """Bucket the pending timed turns by section and add one heading per bucket; then clear them."""
        buckets: dict[int, list[Turn]] = {}
        for turn in run:
            buckets.setdefault(max(0, bisect_right(starts, turn.start) - 1), []).append(
                turn
            )
        for index in sorted(buckets):
            title = titles[index] + (" (continued)" if index in seen_buckets else "")
            seen_buckets.add(index)
            headings.append((title, buckets[index]))
        run.clear()

    def flush_part() -> None:
        """Add the pending untimed turns under one "Part starting at" heading; then clear them."""
        if part:
            headings.append(
                (f"Part starting at {fmt_clock(part[0].start)}", list(part))
            )
            part.clear()

    for turn in ordered:
        if turn.timed:
            flush_part()
            run.append(turn)
        else:
            flush_run()
            if part and part[0].start != turn.start:
                flush_part()
            part.append(turn)
    flush_run()
    flush_part()
    return [Section(f"s{i}", title, group) for i, (title, group) in enumerate(headings)]


# Contrast on the #ffffff background, computed during the study and enforced by tests/test_render.py:
# #1a1a1a 17.40:1, #3d3d3d 10.86:1, #0b4f9c 8.04:1, #767676 4.54:1 (all above 4.5:1 text, 3:1 non-text).
TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{{ page_title }}</title>
<style>
  body { font-family: system-ui, sans-serif; font-size: 1.125rem; line-height: 1.6; color: #1a1a1a;
         background: #ffffff; max-width: 46rem; margin: 0 auto; padding: 1rem; overflow-wrap: anywhere; }
  a { color: #0b4f9c; }
  .skip { position: absolute; left: -999px; top: 0; }
  .skip:focus { left: 1rem; top: 1rem; background: #ffffff; padding: .5rem 1rem; outline: 3px solid #0b4f9c; z-index: 10; }
  :focus-visible { outline: 3px solid #0b4f9c; outline-offset: 2px; }
  aside { border: 2px solid #1a1a1a; padding: .75rem 1rem; margin: 1rem 0; }
  time { font-variant-numeric: tabular-nums; color: #3d3d3d; margin-right: .5rem; }
  .cue { font-style: italic; color: #3d3d3d; }
  .turn strong { font-weight: 700; }
  h2 { margin-top: 2rem; border-bottom: 1px solid #767676; }
</style>
</head>
<body>
<a class="skip" href="#main">Skip to transcript</a>
<header>
<h1>{{ heading }}</h1>
</header>
<aside aria-label="About this draft">
<p>This is a machine-generated draft transcript produced by {{ label }} on {{ generated_on }}. It has not been reviewed by a person and may contain errors in words, names and speaker labels.</p>
{% for note in notes %}<p>{{ note }}</p>
{% endfor %}</aside>
{% if sections %}<nav aria-label="Transcript sections">
<h2>Contents</h2>
<ol>
{% for s in sections %}<li><a href="#{{ s.id }}">{{ s.title }}</a></li>
{% endfor %}</ol>
</nav>
{% endif %}<main id="main" tabindex="-1">
{% if not sections %}<p>No speech was recognised in this recording.</p>
{% endif %}{% for s in sections %}<section aria-labelledby="{{ s.id }}">
<h2 id="{{ s.id }}">{{ s.title }}</h2>
{% for t in s.turns %}{% if t.kind == "cue" %}<p class="cue"><time datetime="{{ t.iso }}">{{ t.clock }}</time> <em>[{{ t.text }}]</em></p>
{% else %}<p class="turn"><time datetime="{{ t.iso }}">{{ t.clock }}</time>{% if t.speaker %} <strong>{{ t.speaker }}:</strong>{% endif %} {{ t.text }}</p>
{% endif %}{% endfor %}</section>
{% endfor %}</main>
</body>
</html>
"""

_ENV = Environment(autoescape=True)
_TEMPLATE = _ENV.from_string(TEMPLATE)


def render_page(
    transcript: Transcript, label: str, agenda: list[JSON], generated_on: str
) -> str:
    """Render a transcript as the accessible HTML page.

    Args:
        transcript (Transcript): The transcript to show.
        label (str): The contender's display name, shown in the title and the draft notice.
        agenda (list[JSON]): Agenda entries with `start` and `title`; empty for fixed time blocks.
        generated_on (str): The date text shown in the draft notice.

    Returns:
        str: The HTML document.
    """
    starts, _ = section_starts(timed_last_start(transcript.segments), agenda)
    turns = merge_turns(transcript.segments, boundaries=starts)
    sections = build_sections(turns, agenda)
    return _TEMPLATE.render(
        page_title=f"Transcript: {MEETING_TITLE} ({label})",
        heading=f"Transcript: {MEETING_TITLE}",
        label=label,
        generated_on=generated_on,
        notes=transcript.notes,
        sections=sections,
    )
