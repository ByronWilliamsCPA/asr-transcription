"""Render a Transcript as one accessible HTML page, identical for every contender."""

from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass

from jinja2 import Environment

from .config import MEETING_TITLE
from .schema import Segment, Transcript


def fmt_clock(seconds: float) -> str:
    total = int(seconds)
    return f"{total // 3600:02d}:{total % 3600 // 60:02d}:{total % 60:02d}"


@dataclass(frozen=True)
class Turn:
    start: float
    end: float
    speaker: str | None
    text: str
    kind: str

    @property
    def clock(self) -> str:
        return fmt_clock(self.start)

    @property
    def iso(self) -> str:
        total = int(self.start)
        return f"PT{total // 3600}H{total % 3600 // 60}M{total % 60}S"


@dataclass(frozen=True)
class Section:
    id: str
    title: str
    turns: list[Turn]


def merge_turns(segments: list[Segment], max_gap: float = 3.0) -> list[Turn]:
    turns: list[Turn] = []
    for seg in sorted(segments, key=lambda s: s.start):
        prev = turns[-1] if turns else None
        if (prev and seg.kind == "speech" and prev.kind == "speech"
                and seg.speaker is not None and seg.speaker == prev.speaker
                and seg.start - prev.end <= max_gap):
            turns[-1] = Turn(prev.start, seg.end, prev.speaker, prev.text + " " + seg.text, "speech")
        else:
            turns.append(Turn(seg.start, seg.end, seg.speaker, seg.text, seg.kind))
    return turns


def build_sections(turns: list[Turn], agenda: list[dict], block_seconds: float = 600.0) -> list[Section]:
    if agenda:
        starts = [float(a["start"]) for a in agenda]
        titles = [a["title"] for a in agenda]
        if starts[0] > 0:
            starts.insert(0, 0.0)
            titles.insert(0, "Opening")
    else:
        last = max((t.start for t in turns), default=0.0)
        count = int(last // block_seconds) + 1
        starts = [i * block_seconds for i in range(count)]
        titles = [f"{fmt_clock(s)} to {fmt_clock(s + block_seconds)}" for s in starts]
    buckets: list[list[Turn]] = [[] for _ in starts]
    for turn in turns:
        buckets[max(0, bisect_right(starts, turn.start) - 1)].append(turn)
    return [Section(f"s{i}", titles[i], buckets[i]) for i in range(len(starts)) if buckets[i]]


# #ASSUME: the CSS colours below (#1a1a1a, #3d3d3d, #0b4f9c on #ffffff; #767676 rule) meet WCAG 2.1 AA
# contrast (4.5:1 text, 3:1 non-text). #VERIFY: Task 10 axe-core and Lighthouse audit of the rendered pages.
TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{{ page_title }}</title>
<style>
  body { font-family: system-ui, sans-serif; font-size: 1.125rem; line-height: 1.6; color: #1a1a1a;
         background: #ffffff; max-width: 46rem; margin: 0 auto; padding: 1rem; }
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
<aside aria-label="About this draft">
<p>This is a machine-generated draft transcript produced by {{ label }} on {{ generated_on }}. It has not been reviewed by a person and may contain errors in words, names and speaker labels.</p>
{% for note in notes %}<p>{{ note }}</p>
{% endfor %}</aside>
</header>
<nav aria-label="Transcript sections">
<h2>Contents</h2>
<ol>
{% for s in sections %}<li><a href="#{{ s.id }}">{{ s.title }}</a></li>
{% endfor %}</ol>
</nav>
<main id="main">
{% for s in sections %}<section aria-labelledby="{{ s.id }}">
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


def render_page(transcript: Transcript, label: str, agenda: list[dict], generated_on: str) -> str:
    sections = build_sections(merge_turns(transcript.segments), agenda)
    return _TEMPLATE.render(
        page_title=f"Transcript: {MEETING_TITLE} ({label})",
        heading=f"Transcript: {MEETING_TITLE}",
        label=label,
        generated_on=generated_on,
        notes=transcript.notes,
        sections=sections,
    )
