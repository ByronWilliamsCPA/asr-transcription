from html.parser import HTMLParser

from asr_pilot.render import build_sections, fmt_clock, merge_turns, render_page
from asr_pilot.schema import Segment, Transcript


class Probe(HTMLParser):
    def __init__(self):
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

    def handle_starttag(self, tag, attrs):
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

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        self.text.append(data)


def sample():
    return Transcript("deepgram-nova-3", [
        Segment(1.0, 4.0, "Speaker 1", "Good morning."),
        Segment(4.5, 6.0, "Speaker 1", "We will begin."),
        Segment(6.5, 7.0, None, "gavel", "cue"),
        Segment(700.0, 705.0, "Speaker 2", "Item <two> & more."),
    ])


def test_fmt_clock():
    assert fmt_clock(3723.4) == "01:02:03"


def test_merge_turns_joins_same_speaker_within_gap_only():
    turns = merge_turns(sample().segments)
    assert [t.text for t in turns if t.kind == "speech"] == ["Good morning. We will begin.", "Item <two> & more."]
    assert turns[0].iso == "PT0H0M1S"


def test_sections_default_to_time_blocks_and_skip_empty_ones():
    sections = build_sections(merge_turns(sample().segments), agenda=[])
    assert [s.title for s in sections] == ["00:00:00 to 00:10:00", "00:10:00 to 00:20:00"]


def test_sections_use_agenda_titles_with_opening_before_first_item():
    agenda = [{"start": 600, "title": "Item 2: Reports"}]
    sections = build_sections(merge_turns(sample().segments), agenda)
    assert [s.title for s in sections] == ["Opening", "Item 2: Reports"]


def test_page_structure_meets_basic_wcag_expectations():
    html = render_page(sample(), "Deepgram Nova-3", [], "2026-12-17")
    p = Probe()
    p.feed(html)
    assert p.lang == "en"
    assert "Deepgram Nova-3" in p.title and "Oregon Investment Council" in p.title
    assert p.h1 == 1 and p.h2 >= 2
    assert p.first_link == "#main" and p.main_id == "main"
    assert p.times >= 3


def test_page_escapes_text_and_marks_cues_in_text_not_only_style():
    html = render_page(sample(), "X", [], "2026-12-17")
    assert "Item &lt;two&gt; &amp; more." in html
    assert "[gavel]" in html


def test_page_states_machine_generated_and_unstable_speaker_note():
    t = sample()
    t.notes.append("Speaker labels restart in each audio chunk, so a label is not consistent across the whole recording.")
    html = render_page(t, "X", [], "2026-12-17")
    assert "machine" in html.lower() and "not been reviewed" in html.lower()
    assert "not consistent across the whole recording" in html


class TagProbe(HTMLParser):
    """Collects every start tag name and attribute name the parser sees."""

    def __init__(self):
        super().__init__()
        self.tags = []
        self.attrs = []

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        self.attrs.extend(name for name, _ in attrs)


def test_hostile_model_output_is_escaped_in_text_labels_notes_cues_and_agenda():
    script = "<script>alert(1)</script>"
    breakout = '"><img src=x onerror=y>'
    t = Transcript("x", [
        Segment(1.0, 2.0, script, breakout),
        Segment(3.0, 4.0, breakout, script),
        Segment(5.0, 6.0, None, script, "cue"),
        Segment(7.0, 8.0, None, breakout, "cue"),
    ], notes=[script, breakout])
    html = render_page(t, breakout, [{"start": 0, "title": script}], "2026-12-17")
    probe = TagProbe()
    probe.feed(html)
    assert "script" not in probe.tags[probe.tags.index("body"):]
    assert "img" not in probe.tags
    assert "onerror" not in probe.attrs
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html
    assert "&#34;&gt;&lt;img src=x onerror=y&gt;" in html
    assert "<script>alert(1)" not in html
    assert "<img" not in html
