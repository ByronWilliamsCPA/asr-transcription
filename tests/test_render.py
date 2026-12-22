from __future__ import annotations

import html as htmllib
import re
from html.parser import HTMLParser
from typing import TYPE_CHECKING, ClassVar

from asr_transcription.render import (
    MAX_TURN_SECONDS,
    build_sections,
    fmt_clock,
    merge_turns,
    render_page,
)
from asr_transcription.schema import JSON, Segment, Transcript

if TYPE_CHECKING:
    import pytest


class Probe(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.lang = None
        self.title = ""
        self.h1 = 0
        self.h2 = 0
        self.first_link = None
        self.main_id = None
        self.times = 0
        self.text = []
        self._in_title = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        a = dict(attrs)
        if tag == "html":
            self.lang = a.get("lang")
        elif tag == "title":
            self._in_title = True
        elif tag == "h1":
            self.h1 += 1
        elif tag == "h2":
            self.h2 += 1
        elif tag == "a" and self.first_link is None:
            self.first_link = a.get("href")
        elif tag == "main":
            self.main_id = a.get("id")
        elif tag == "time":
            self.times += 1

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self._in_title = False

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title += data
        self.text.append(data)


def sample() -> Transcript:
    return Transcript(
        "deepgram-nova-3",
        [
            Segment(1.0, 4.0, "Speaker 1", "Good morning."),
            Segment(4.5, 6.0, "Speaker 1", "We will begin."),
            Segment(6.5, 7.0, None, "gavel", "cue"),
            Segment(700.0, 705.0, "Speaker 2", "Item <two> & more."),
        ],
    )


def test_fmt_clock() -> None:
    assert fmt_clock(3723.4) == "01:02:03"


def test_merge_turns_joins_adjacent_same_speaker_and_keeps_cue_and_far_turn_apart() -> (
    None
):
    turns = merge_turns(sample().segments)
    assert [t.text for t in turns if t.kind == "speech"] == [
        "Good morning. We will begin.",
        "Item <two> & more.",
    ]
    assert turns[0].iso == "PT0H0M1S"


def test_sections_default_to_time_blocks_and_skip_empty_ones() -> None:
    sections = build_sections(merge_turns(sample().segments), agenda=[])
    assert [s.title for s in sections] == [
        "00:00:00 to 00:10:00",
        "00:10:00 to 00:20:00",
    ]


def test_sections_use_agenda_titles_with_opening_before_first_item() -> None:
    agenda = [{"start": 600, "title": "Item 2: Reports"}]
    sections = build_sections(merge_turns(sample().segments), agenda)
    assert [s.title for s in sections] == ["Opening", "Item 2: Reports"]


def test_page_structure_meets_basic_wcag_expectations() -> None:
    html = render_page(sample(), "Deepgram Nova-3", [], "2026-12-17")
    p = Probe()
    p.feed(html)
    assert p.lang == "en"
    assert "Deepgram Nova-3" in p.title and "Oregon Investment Council" in p.title
    assert p.h1 == 1 and p.h2 >= 2
    assert p.first_link == "#main" and p.main_id == "main"
    assert p.times >= 3


def test_page_escapes_text_and_marks_cues_in_text_not_only_style() -> None:
    html = render_page(sample(), "X", [], "2026-12-17")
    assert "Item &lt;two&gt; &amp; more." in html
    assert "[gavel]" in html


def test_page_states_machine_generated_and_unstable_speaker_note() -> None:
    t = sample()
    t.notes.append(
        "Speaker labels restart in each audio chunk, so a label is not consistent across the whole recording."
    )
    html = render_page(t, "X", [], "2026-12-17")
    assert "machine" in html.lower() and "not been reviewed" in html.lower()
    assert "not consistent across the whole recording" in html


class TagProbe(HTMLParser):
    """Collects every start tag name and attribute name the parser sees."""

    def __init__(self) -> None:
        super().__init__()
        self.tags = []
        self.attrs = []
        self.data = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.tags.append(tag)
        self.attrs.extend(name for name, _ in attrs)

    def handle_data(self, data: str) -> None:
        self.data.append(data)


def test_hostile_model_output_is_escaped_in_text_labels_notes_cues_and_agenda() -> None:
    script = "<script>alert(1)</script>"
    breakout = '"><img src=x onerror=y>'
    t = Transcript(
        "x",
        [
            Segment(1.0, 2.0, script, breakout),
            Segment(3.0, 4.0, breakout, script),
            Segment(5.0, 6.0, None, script, "cue"),
            Segment(7.0, 8.0, None, breakout, "cue"),
        ],
        notes=[script, breakout],
    )
    html = render_page(t, breakout, [{"start": 0, "title": script}], "2026-12-17")
    probe = TagProbe()
    probe.feed(html)
    assert "script" not in probe.tags[probe.tags.index("body") :]
    assert "img" not in probe.tags
    assert "onerror" not in probe.attrs
    # Security gate is the tag/attribute level checks above; the text must survive as literal text.
    text = htmllib.unescape("".join(probe.data))
    assert script in text and breakout in text
    assert "<script>alert(1)" not in html
    assert "<img" not in html


def section_texts(html: str) -> dict[str, str]:
    """Map each section's h2 title to the visible text of its paragraphs."""
    found = re.findall(
        r'<section[^>]*>\s*<h2 id="[^"]*">(.*?)</h2>(.*?)</section>', html, re.DOTALL
    )
    return {
        htmllib.unescape(title): htmllib.unescape(re.sub(r"<[^>]+>", " ", body))
        for title, body in found
    }


def test_merged_turn_is_split_at_agenda_boundary_and_text_filed_under_own_section() -> (
    None
):
    segs = [
        Segment(595.0, 598.0, "Speaker 1", "Closing item one."),
        Segment(598.5, 599.5, "Speaker 1", "Still item one."),
        Segment(600.0, 603.0, "Speaker 1", "Now item two begins."),
        Segment(603.5, 605.0, "Speaker 1", "First report."),
    ]
    agenda = [{"start": 0, "title": "Item 1"}, {"start": 600, "title": "Item 2"}]
    sections = section_texts(
        render_page(Transcript("x", segs), "X", agenda, "2026-12-17")
    )
    assert "Closing item one. Still item one." in " ".join(sections["Item 1"].split())
    assert (
        "Now item two" not in sections["Item 1"]
        and "First report." not in sections["Item 1"]
    )
    assert "Now item two begins. First report." in " ".join(sections["Item 2"].split())


def test_merge_turns_caps_merged_duration() -> None:
    segs = [Segment(i * 10.0, i * 10.0 + 10.0, "Speaker 1", f"w{i}") for i in range(30)]
    turns = merge_turns(segs)
    assert len(turns) > 1
    assert all(t.end - t.start <= MAX_TURN_SECONDS for t in turns)
    assert " ".join(t.text for t in turns) == " ".join(f"w{i}" for i in range(30))
    small = merge_turns(segs, max_turn_seconds=30.0)
    assert all(t.end - t.start <= 30.0 for t in small)


def test_merge_turns_does_not_split_a_single_overlong_segment() -> None:
    turns = merge_turns([Segment(0.0, 500.0, "Speaker 1", "long")])
    assert [(t.start, t.end, t.text) for t in turns] == [(0.0, 500.0, "long")]


def test_merge_turns_respects_boundaries() -> None:
    segs = [Segment(598.0, 599.0, "S", "a"), Segment(600.0, 601.0, "S", "b")]
    assert [t.text for t in merge_turns(segs)] == ["a b"]
    assert [t.text for t in merge_turns(segs, boundaries=[600.0])] == ["a", "b"]


def test_merge_turns_gap_exceeded_cue_between_none_and_other_speaker_branches() -> None:
    gap = merge_turns([Segment(0, 1, "S", "a"), Segment(4.5, 5, "S", "b")])
    assert [t.text for t in gap] == ["a", "b"]
    edge = merge_turns([Segment(0, 1, "S", "a"), Segment(4.0, 5, "S", "b")])
    assert [t.text for t in edge] == ["a b"]
    cue = merge_turns(
        [
            Segment(0, 1, "S", "a"),
            Segment(1.2, 1.5, None, "cough", "cue"),
            Segment(1.6, 2, "S", "b"),
        ]
    )
    assert [(t.kind, t.text) for t in cue] == [
        ("speech", "a"),
        ("cue", "cough"),
        ("speech", "b"),
    ]
    none = merge_turns([Segment(0, 1, None, "a"), Segment(1.2, 2, None, "b")])
    assert [(t.speaker, t.text) for t in none] == [(None, "a"), (None, "b")]
    other = merge_turns([Segment(0, 1, "S1", "a"), Segment(1.2, 2, "S2", "b")])
    assert [t.speaker for t in other] == ["S1", "S2"]


def test_merged_end_is_the_latest_end() -> None:
    turns = merge_turns([Segment(1.0, 10.0, "S", "a"), Segment(2.0, 5.0, "S", "b")])
    assert len(turns) == 1 and turns[0].end == 10.0


def test_no_text_lost_or_duplicated_across_sections_speakers_cues_and_none_speaker() -> (
    None
):
    segs = []
    t = 0.0
    for i in range(40):
        speaker = ["Speaker 1", "Speaker 2", None][(i // 6) % 3]
        kind = "cue" if i % 7 == 3 else "speech"
        segs.append(
            Segment(
                t, t + 20.0, None if kind == "cue" else speaker, f"tok{i:02d}x", kind
            )
        )
        t += 22.0 if i % 5 else 2.0
    agenda = [
        {"start": 0, "title": "A"},
        {"start": 120, "title": "B"},
        {"start": 470, "title": "C"},
    ]
    html = render_page(Transcript("x", segs), "X", agenda, "2026-12-17")
    sections = section_texts(html)
    starts = {"A": (0, 120), "B": (120, 470), "C": (470, float("inf"))}
    for seg in segs:
        shown = f"[{seg.text}]" if seg.kind == "cue" else seg.text
        assert html.count(shown) == 1, shown
        title = next(k for k, (lo, hi) in starts.items() if lo <= seg.start < hi)
        assert shown in sections[title], (shown, title)


def test_unsorted_agenda_is_sorted_and_keeps_every_title() -> None:
    turns = merge_turns(sample().segments)
    agenda = [{"start": 600, "title": "Item 2"}, {"start": 0, "title": "Item 1"}]
    sections = build_sections(turns, agenda)
    assert [s.title for s in sections] == ["Item 1", "Item 2"]
    assert [x.text for x in sections[1].turns] == ["Item <two> & more."]


def test_empty_transcript_renders_visible_message_not_empty_list() -> None:
    html = render_page(Transcript("x", []), "X", [], "2026-12-17")
    assert "No speech was recognised in this recording." in html
    assert "<ol>" not in html
    p = Probe()
    p.feed(html)
    assert p.h1 == 1 and p.main_id == "main"


def test_page_reflows_and_main_is_focusable_target_of_skip_link() -> None:
    html = render_page(sample(), "X", [], "2026-12-17")
    assert "overflow-wrap: anywhere" in html
    assert '<main id="main" tabindex="-1">' in html


def test_none_speaker_turn_renders_without_label_and_part_note_is_shown() -> None:
    t = Transcript(
        "x",
        [Segment(1.0, 2.0, None, "Unlabelled words.")],
        notes=["Part 2: speaker labels were dropped by the model."],
    )
    html = render_page(t, "X", [], "2026-12-17")
    assert "Part 2: speaker labels were dropped by the model." in html
    assert "<strong>" not in html and "Unlabelled words." in html


def test_fmt_clock_edge_cases() -> None:
    assert fmt_clock(0) == "00:00:00"
    assert fmt_clock(59.9) == "00:00:59"
    assert fmt_clock(3599.99) == "00:59:59"
    assert fmt_clock(3600) == "01:00:00"
    assert fmt_clock(36000 + 61) == "10:01:01"


def test_page_shows_the_no_timestamps_note_and_stamps_each_block_at_part_start() -> (
    None
):
    from asr_transcription.normalize import NO_TIMESTAMPS_NOTE

    t = Transcript(
        "gpt-transcribe",
        [Segment(600.0, 1200.0, None, "Second chunk.")],
        notes=[NO_TIMESTAMPS_NOTE],
    )
    html = render_page(t, "GPT Transcribe", [], "2026-12-17")
    assert htmllib.escape(NO_TIMESTAMPS_NOTE) in html
    aside = html.split("<aside", 1)[1].split("</aside>", 1)[0]
    assert (
        htmllib.escape(NO_TIMESTAMPS_NOTE) in aside
    )  # in the notice at the top, before any stamp
    assert '<time datetime="PT0H10M0S">00:10:00</time>' in html


AGENDA = [
    {"start": 0, "title": "1. Minutes"},
    {"start": 3119.4, "title": "4. Benchmarking"},
    {"start": 5544.3, "title": "5. SAIF Annual Review"},
    {"start": 6458.0, "title": "6. Forward Calendar"},
]


def test_untimed_transcript_with_agenda_gets_part_headings_and_never_an_agenda_title() -> (
    None
):
    t = Transcript(
        "gpt-transcribe",
        [
            Segment(
                5429.0, 6028.0, None, "Block with benchmarking and SAIF.", timed=False
            ),
            Segment(6028.0, 6628.0, None, "Block before item six.", timed=False),
        ],
    )
    html = render_page(t, "GPT Transcribe", AGENDA, "2026-12-17")
    body = html.split("<main", 1)[1]
    assert re.findall(r"<h2 id=\"s\d+\">(.*?)</h2>", body) == [
        "Part starting at 01:30:29",
        "Part starting at 01:40:28",
    ]
    for entry in AGENDA:
        assert entry["title"] not in html
    assert "Opening" not in html


def test_timed_transcript_with_agenda_keeps_agenda_headings() -> None:
    t = Transcript(
        "whisper-1",
        [
            Segment(10.0, 12.0, None, "Minutes."),
            Segment(5600.0, 5610.0, None, "SAIF."),
        ],
    )
    body = render_page(t, "Whisper", AGENDA, "2026-12-17").split("<main", 1)[1]
    assert re.findall(r"<h2 id=\"s\d+\">(.*?)</h2>", body) == [
        "1. Minutes",
        "5. SAIF Annual Review",
    ]


def test_mixed_timed_and_untimed_segments_are_ordered_and_each_kind_keeps_its_own_heading() -> (
    None
):
    t = Transcript(
        "gemini-3-5-flash",
        [
            Segment(0.0, 600.0, None, "Untimed first part.", timed=False),
            Segment(3200.0, 3210.0, "Chair", "Benchmarking starts."),
        ],
    )
    body = render_page(t, "Gemini", AGENDA, "2026-12-17").split("<main", 1)[1]
    assert re.findall(r"<h2 id=\"s\d+\">(.*?)</h2>", body) == [
        "Part starting at 00:00:00",
        "4. Benchmarking",
    ]
    assert len(set(re.findall(r'<h2 id="(s\d+)"', body))) == 2


def _headings_and_ids(html: str) -> tuple[list[str], list[str]]:
    body = html.split("<main", 1)[1]
    return re.findall(r"<h2 id=\"s\d+\">(.*?)</h2>", body), re.findall(
        r'<h2 id="(s\d+)"', body
    )


def test_untimed_part_inside_a_timed_agenda_section_keeps_chronological_order() -> None:
    # Gemini returned no stamps for chunk 2 only (part starting at 600 s); agenda item 1 spans 0 s to 3119 s.
    t = Transcript(
        "gemini-3-5-flash",
        [
            Segment(0.0, 5.0, "Chair", "First chunk, timed."),
            Segment(600.0, 1200.0, None, "Second chunk, untimed.", timed=False),
            Segment(1200.0, 1205.0, "Chair", "Third chunk, timed."),
            Segment(3200.0, 3210.0, "Chair", "Benchmarking starts."),
        ],
    )
    html = render_page(t, "Gemini", AGENDA, "2026-12-17")
    headings, ids = _headings_and_ids(html)
    assert headings == [
        "1. Minutes",
        "Part starting at 00:10:00",
        "1. Minutes (continued)",
        "4. Benchmarking",
    ]
    assert len(set(ids)) == len(ids) == 4
    assert re.findall(r"<time datetime=\"[^\"]+\">(\d\d:\d\d:\d\d)</time>", html) == [
        "00:00:00",
        "00:10:00",
        "00:20:00",
        "00:53:20",
    ]
    assert html.count("<h1>") == 1
    probe = Probe()
    probe.feed(html)
    assert probe.h1 == 1
    assert probe.h2 == 5  # four sections plus the Contents heading
    # The untimed part never carries an agenda title and every title is reachable from the contents list.
    nav = html.split("<nav", 1)[1].split("</nav>", 1)[0]
    assert re.findall(r"<a href=\"#(s\d+)\">", nav) == ids


def test_agenda_heading_split_twice_uses_continued_form_and_unique_ids() -> None:
    t = Transcript(
        "gemini-3-5-flash",
        [
            Segment(0.0, 5.0, "Chair", "A."),
            Segment(600.0, 1200.0, None, "B untimed.", timed=False),
            Segment(1200.0, 1205.0, "Chair", "C."),
            Segment(1800.0, 2400.0, None, "D untimed.", timed=False),
            Segment(2400.0, 2405.0, "Chair", "E."),
        ],
    )
    headings, ids = _headings_and_ids(render_page(t, "Gemini", AGENDA, "2026-12-17"))
    assert headings == [
        "1. Minutes",
        "Part starting at 00:10:00",
        "1. Minutes (continued)",
        "Part starting at 00:30:00",
        "1. Minutes (continued)",
    ]
    assert len(set(ids)) == len(ids)


def test_untimed_part_before_and_after_agenda_boundary_orders_by_content_start() -> (
    None
):
    t = Transcript(
        "gemini-3-5-flash",
        [
            Segment(10.0, 12.0, "Chair", "Minutes."),
            Segment(3000.0, 3600.0, None, "Spans the boundary.", timed=False),
            Segment(3300.0, 3310.0, "Chair", "Benchmarking."),
        ],
    )
    html = render_page(t, "Gemini", AGENDA, "2026-12-17")
    assert _headings_and_ids(html)[0] == [
        "1. Minutes",
        "Part starting at 00:50:00",
        "4. Benchmarking",
    ]
    assert re.findall(r"<time datetime=\"[^\"]+\">(\d\d:\d\d:\d\d)</time>", html) == [
        "00:00:10",
        "00:50:00",
        "00:55:00",
    ]


def test_end_boundary_is_taken_from_timed_segments_only(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import asr_transcription.render as render

    seen: list[float] = []
    real = render.section_starts

    def spy(
        last_start: float, agenda: list[JSON], block_seconds: float = 600.0
    ) -> tuple[list[float], list[str]]:
        seen.append(last_start)
        return real(last_start, agenda, block_seconds)

    monkeypatch.setattr(render, "section_starts", spy)
    t = Transcript(
        "gemini-3-5-flash",
        [
            Segment(10.0, 12.0, "Chair", "Timed."),
            Segment(6000.0, 6600.0, None, "Untimed late part.", timed=False),
        ],
    )
    render_page(t, "Gemini", [], "2026-12-17")
    assert seen == [10.0, 10.0]


class LandmarkProbe(HTMLParser):
    """Records the landmark elements an <aside> is nested inside."""

    LANDMARKS: ClassVar[set[str]] = {
        "header",
        "nav",
        "main",
        "section",
        "footer",
        "aside",
    }

    def __init__(self) -> None:
        super().__init__()
        self.stack: list[str] = []
        self.aside_parents: list[list[str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "aside":
            self.aside_parents.append([t for t in self.stack if t in self.LANDMARKS])
        if tag not in {"meta", "br", "link", "img", "input"}:
            self.stack.append(tag)

    def handle_endtag(self, tag: str) -> None:
        if tag in self.stack:
            while self.stack.pop() != tag:
                pass


def test_complementary_notice_is_a_top_level_landmark() -> None:
    # axe best-practice rule landmark-complementary-is-top-level: an aside inside <header> (a banner
    # landmark) is nested in another landmark.
    html = render_page(sample(), "X", [], "2026-12-17")
    probe = LandmarkProbe()
    probe.feed(html)
    assert probe.aside_parents == [[]]


def _luminance(hex_colour: str) -> float:
    channels = [int(hex_colour[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    lin = [
        c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels
    ]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def _contrast(a: str, b: str) -> float:
    hi, lo = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


_COLOUR_PROPERTY = re.compile(
    r"^(color|background(-color)?|border(-[a-z]+)*|outline(-color)?|text-decoration(-color)?|"
    r"box-shadow|text-shadow|fill|stroke|caret-color|accent-color)$"
)
_COLOUR_FUNCTION = re.compile(
    r"\b(rgba?|hsla?|hwb|lab|lch|oklab|oklch|color|color-mix|light-dark)\(",
    re.IGNORECASE,
)
# Words that legitimately appear in colour-bearing properties and are not colours. Any other word there
# (red, white, transparent, currentcolor, ...) is treated as an unchecked named colour.
_NON_COLOUR_WORDS = {
    "solid",
    "dashed",
    "dotted",
    "double",
    "none",
    "thin",
    "medium",
    "thick",
    "inset",
    "outset",
    "groove",
    "ridge",
    "hidden",
}


def _css_colours(css: str) -> set[str]:
    """Every colour in the CSS as a 6-digit hex, failing on any form this test cannot evaluate.

    Catches 3/4/6/8-digit hex, rgb()/rgba()/hsl() and the other colour functions, and named colours
    (any unrecognised word in a colour-bearing property). All pairs are later tested against white,
    the only background in the template.
    """
    found: set[str] = set()
    css = re.sub(
        r"/\*.*?\*/", "", css, flags=re.DOTALL
    )  # a comment is not a declaration
    # Scan declarations only inside {...} rule bodies, so a colon in a selector (a:hover) cannot be
    # mistaken for the start of a declaration and swallow the first real one.
    declarations = [
        d for body in re.findall(r"\{([^{}]*)\}", css) for d in body.split(";")
    ]
    for raw_prop, raw_value in (d.split(":", 1) for d in declarations if ":" in d):
        prop, value = raw_prop.strip().lower(), raw_value.strip()
        if not _COLOUR_PROPERTY.match(prop):
            continue
        assert not _COLOUR_FUNCTION.search(value), (
            f"{prop}: {value} uses a colour function, not tested"
        )
        for token in re.findall(r"[#\w.%-]+", value):
            if token.startswith("#"):
                digits = token[1:]
                assert re.fullmatch(r"[0-9a-fA-F]+", digits) and len(digits) in (
                    3,
                    6,
                ), (
                    f"{prop}: {token} is not a 3 or 6 digit hex colour (alpha colours are not tested)"
                )
                if len(digits) == 3:
                    digits = "".join(ch * 2 for ch in digits)
                found.add("#" + digits.lower())
            elif not re.match(r"[-.\d]", token):
                assert token.lower() in _NON_COLOUR_WORDS, (
                    f"{prop}: {token} may be a named colour, not tested"
                )
    return found


def test_css_colour_scan_catches_every_colour_form() -> None:
    assert _css_colours("a { color: #abc; border: 1px solid #1A1A1A }") == {
        "#aabbcc",
        "#1a1a1a",
    }
    for bad in (
        "color: red",
        "background: white",
        "color: rgb(0, 0, 0)",
        "color: rgba(0,0,0,.5)",
        "color: hsl(0 0% 0%)",
        "outline: 3px solid transparent",
        "color: currentColor",
        "color: #12345678",
        "color: #abcd",
        "border-bottom: 1px solid Tomato",
    ):
        try:
            _css_colours("a { " + bad + " }")
        except AssertionError:
            continue
        msg = f"{bad!r} slipped past the colour scan"
        raise AssertionError(msg)
    # A colon in the selector must not swallow the first declaration of the rule body.
    assert _css_colours("a:hover{color:#000}") == {"#000000"}
    assert _css_colours("a:focus-visible{outline:3px solid #0b4f9c}") == {"#0b4f9c"}
    assert _css_colours("p{margin:0} a:hover{color:#000}") == {"#000000"}
    assert _css_colours("@media (min-width: 40em) { a:hover { color: #abc } }") == {
        "#aabbcc"
    }
    # Comments are not declarations: one inside a rule body must not hide or add a colour.
    assert _css_colours("a { /* c: red */ color:#000 }") == {"#000000"}
    assert _css_colours("a { color:#000; /* color: #fff */ }") == {"#000000"}
    assert _css_colours("/* a { color: red } */ p { color: #111 }") == {"#111111"}
    assert _css_colours("a { /* multi\nline color: #fff */ color:#000 }") == {"#000000"}
    for bad in (
        "a:hover{color:red}",
        "a:focus-visible{outline:3px solid transparent}",
        "p{margin:0} a:hover{color:rgb(0,0,0)}",
        "p:first-child { background: white }",
    ):
        try:
            _css_colours(bad)
        except AssertionError:
            continue
        msg = f"{bad!r} slipped past the colour scan"
        raise AssertionError(msg)


def test_every_css_colour_meets_text_contrast_on_the_white_page_background() -> None:
    css = re.search(
        r"<style>(.*?)</style>", render_page(sample(), "X", [], "2026-12-17"), re.DOTALL
    ).group(1)
    assert "background: #ffffff" in css
    colours = _css_colours(css) - {"#ffffff"}
    assert colours == {"#1a1a1a", "#3d3d3d", "#0b4f9c", "#767676"}
    for colour in colours:
        assert _contrast(colour, "#ffffff") >= 4.5, colour
