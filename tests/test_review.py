import json
import re
from difflib import SequenceMatcher
from html.parser import HTMLParser
from pathlib import Path

import pytest

from asr_pilot import review
from asr_pilot.cli import main
from asr_pilot.review import (
    GROUP_LISTED,
    GROUP_OTHER,
    MAX_CONTEXT_WORDS,
    RUN_BASELINE,
    RUN_BOOK,
    ReviewError,
    assign_versions,
    build_passages,
    page_hash,
    render_review_page,
    tally,
    tally_files,
    tokens,
)
from asr_pilot.schema import Segment, Transcript

BASE = ("Welcome to the meeting. We will hear from team Kane today. He leads the fund. Thanks, Renee. "
        "Next item is the SAFE report. It is short. Then Cain will talk about pacing. "
        "We should be done very soon. Any questions? None yet. Thank you all.")
BOOK = ("Welcome to the meeting. We will hear from Tim Kane today. He leads the fund. Thanks, Raneen. "
        "Next item is the SAIF report. It is short. Then Kane will talk about pacing. "
        "We should be done soon. Any questions? None yet. Thank you all, again.")
LISTED_TERMS = {"Tim Kane": ["book"], "SAIF": ["book"]}
REAL_RUN = Path(__file__).resolve().parents[1] / "results" / "full"
# Constructs the generated script must never contain. They are written in fragments so that this
# test file does not itself contain the call syntax that code scanners flag.
BANNED_IN_SCRIPT = (
    "inner" + "HTML", "outer" + "HTML", "insertAdjacent" + "HTML", "document." + "write", "ev" + "al(",
    "fet" + "ch(", "XMLHttp" + "Request", "send" + "Beacon", "Web" + "Socket",
)


def to_transcript(text: str, cid: str) -> Transcript:
    words = text.split()
    segs = [Segment(i * 2.0, i * 2.0 + 2.0, "Speaker 7", " ".join(words[i:i + 6])) for i in range(0, len(words), 6)]
    return Transcript(cid, segs)


def make_diff(base_text: str, book_text: str, listed: set[str] = frozenset({"team", "SAFE"})) -> dict:
    """The diff-file schema, computed the way the real file was: lowercase alphanumeric tokens,
    changed opcodes separated by at most one equal token merged into one passage."""
    def flat(text):
        words, toks, owner = text.split(), [], []
        for i, w in enumerate(words):
            for t in tokens(w):
                toks.append(t)
                owner.append(i)
        return words, toks, owner

    bw, bt, bo = flat(base_text)
    kw, kt, ko = flat(book_text)
    ops = [op for op in SequenceMatcher(None, bt, kt, autojunk=False).get_opcodes() if op[0] != "equal"]
    merged: list[list[int]] = []
    for _, i1, i2, j1, j2 in ops:
        if merged and i1 - merged[-1][1] <= 1:
            merged[-1][1], merged[-1][3] = i2, j2
        else:
            merged.append([i1, i2, j1, j2])
    passages = []
    for n, (i1, i2, j1, j2) in enumerate(merged):
        btext = " ".join(bw[w] for w in sorted(set(bo[i1:i2])))
        ktext = " ".join(kw[w] for w in sorted(set(ko[j1:j2])))
        is_listed = bool(btext) and btext.split(" ")[0] in listed
        passages.append({
            "id": n, "start": float(bo[i1] * 2.0 if i1 < len(bo) else 0.0),
            "baseline_text": btext, "book_text": ktext,
            "baseline_token_range": [i1, i2], "book_token_range": [j1, j2],
            "involves_listed_term": is_listed,
            "terms": LISTED_TERMS if is_listed else {},
        })
    return {"note": "synthetic", "passages": passages}


def build(base_text=BASE, book_text=BOOK, seed=1, agenda=()):
    diff = make_diff(base_text, book_text)
    return build_passages(diff, to_transcript(base_text, "b"), to_transcript(book_text, "k"), list(agenda), seed)


def write_run(root: Path, base_text=BASE, book_text=BOOK) -> tuple[Path, Path]:
    full = root / "results" / "full"
    run, base = full / "deepgram-nova-3-book", full / "deepgram-nova-3"
    for d, text, cid in ((base, base_text, "b"), (run, book_text, "k")):
        d.mkdir(parents=True)
        (d / "normalized.json").write_text(json.dumps(to_transcript(text, cid).to_dict()))
    (run / "diff-vs-baseline.json").write_text(json.dumps(make_diff(base_text, book_text)))
    (root / "config").mkdir()
    (root / "config" / "agenda.json").write_text(json.dumps([{"start": 0, "title": "1. Minutes"}]))
    return run, base


class Collector(HTMLParser):
    """Collects every attribute value, comment and visible text of a page (script and style apart)."""

    def __init__(self):
        super().__init__()
        self.attrs: list[tuple[str, str]] = []
        self.comments: list[str] = []
        self.text: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        self.attrs.extend((k, v or "") for k, v in attrs)
        self._skip += tag in ("script", "style")

    def handle_endtag(self, tag):
        self._skip -= tag in ("script", "style")

    def handle_data(self, data):
        if not self._skip:
            self.text.append(data)

    def handle_comment(self, data):
        self.comments.append(data)


def collect(html: str) -> Collector:
    c = Collector()
    c.feed(html)
    return c


# --- passages, versions, ids -------------------------------------------------------------------

def test_every_diff_passage_becomes_a_passage_with_two_versions_and_an_opaque_id():
    diff = make_diff(BASE, BOOK)
    passages, key = build()
    assert len(passages) == len(diff["passages"]) == len(key) >= 5
    ids = [p.id for p in passages]
    assert len(set(ids)) == len(ids)
    for p in passages:
        assert re.fullmatch(r"r[0-9a-f]{8}", p.id)
        assert p.a.parts and p.b.parts and p.a != p.b
    assert [p.seconds for p in passages] == sorted(p.seconds for p in passages)


def test_key_resolves_a_and_b_to_the_matching_run_text():
    diff = make_diff(BASE, BOOK)
    by_diff = {p["id"]: p for p in diff["passages"]}
    passages, key = build()
    for p, k in zip(passages, key, strict=True):
        assert p.id == k.id and {k.a, k.b} == {RUN_BASELINE, RUN_BOOK}
        src = by_diff[k.diff_id]
        want = {RUN_BASELINE: src["baseline_text"], RUN_BOOK: src["book_text"]}
        assert (p.a.changed, p.b.changed) == (want[k.a], want[k.b])


def test_each_version_shows_the_preceding_and_following_sentence():
    passages, key = build()
    first = next(p for p, k in zip(passages, key, strict=True) if k.diff_id == 0)
    for version in (first.a, first.b):
        text = " ".join(t for _, t in version.parts)
        assert "Welcome to the meeting. We will hear from" in text
        assert "today. He leads the fund." in text


def test_a_change_inside_the_context_is_marked_as_belonging_to_another_passage():
    passages, _ = build()
    renee = next(p for p in passages if "Renee." in (p.a.changed, p.b.changed))
    others = {text for v in (renee.a, renee.b) for kind, text in v.parts if kind == review.KIND_OTHER}
    assert any("SAFE" in t for t in others) and any("SAIF" in t for t in others)
    for v in (renee.a, renee.b):  # the passage under review is still the only bold one
        assert [t for kind, t in v.parts if kind == review.KIND_CHANGED] in (["Renee."], ["Raneen."])


def test_an_insertion_or_deletion_shows_a_gap_marker_and_says_so():
    passages, _ = build()
    gap = [v for p in passages for v in (p.a, p.b) if not v.changed]
    assert gap, "the fixture holds one deletion and one insertion"
    html = render_review_page(passages)
    assert "(no word here)" in html and "this version has no word at the marked point" in html


def test_long_context_is_capped_and_marked_with_an_ellipsis():
    filler = " ".join(f"word{i}" for i in range(300))
    base, book = f"{filler} team Kane {filler}.", f"{filler} Tim Kane {filler}."
    passages, _ = build(base, book)
    assert len(passages) == 1
    for v in (passages[0].a, passages[0].b):
        assert v.parts[0][1].startswith("\u2026") and v.parts[-1][1].endswith("\u2026")
        assert sum(len(t.split()) for _, t in v.parts) <= 2 * MAX_CONTEXT_WORDS + 3


def test_a_diff_that_does_not_match_the_transcripts_is_refused():
    diff = make_diff(BASE, BOOK)
    diff["passages"][0]["baseline_text"] = "something else"
    with pytest.raises(ReviewError, match="do not match the diff file"):
        build_passages(diff, to_transcript(BASE, "b"), to_transcript(BOOK, "k"), [])
    with pytest.raises(ReviewError, match="no passages"):
        build_passages({"passages": []}, to_transcript(BASE, "b"), to_transcript(BOOK, "k"), [])


def test_agenda_item_is_shown_by_time_without_a_speaker_label():
    passages, _ = build(agenda=[{"start": 0, "title": "1. Minutes"}, {"start": 8, "title": "2. Reports"}])
    html = render_review_page(passages)
    assert "Agenda item: 1. Minutes" in html and "Agenda item: 2. Reports" in html
    assert "Speaker 7" not in html


# --- blinding ----------------------------------------------------------------------------------

def test_assignment_is_deterministic_for_a_seed_and_balanced_within_each_group():
    fake = [{"id": i, "involves_listed_term": i % 4 != 0} for i in range(65)]
    first, again = assign_versions(fake, 7), assign_versions(fake, 7)
    assert first == again and first != assign_versions(fake, 8)
    for listed in (True, False):
        group = [first[p["id"]] for p in fake if p["involves_listed_term"] == listed]
        a_is_baseline = sum(1 for a, _ in group if a == RUN_BASELINE)
        assert abs(a_is_baseline - len(group) / 2) <= 0.5
        assert all({a, b} == {RUN_BASELINE, RUN_BOOK} for a, b in group)


def test_page_and_key_are_reproducible_and_the_hash_follows_the_assignment():
    p1, k1 = build(seed=3)
    p2, k2 = build(seed=3)
    assert render_review_page(p1) == render_review_page(p2) and k1 == k2
    assert len({page_hash(build(seed=s)[0]) for s in range(1, 8)}) > 1


def test_page_never_names_the_runs_or_the_mapping():
    passages, key = build()
    html = render_review_page(passages)
    low = html.lower()
    for word in ("baseline", "book", "nova-3", "deepgram", "speaker 7"):
        assert word not in low, word
    assert str(review.REVIEW_SEED) not in html
    parsed = collect(html)
    for k in key:
        assert all(k.a not in v and k.b not in v for _, v in parsed.attrs)
    assert not parsed.comments


def test_ids_are_digests_not_diff_indexes():
    passages, key = build()
    assert {p.id for p in passages} == {review.opaque_id(1, k.diff_id) for k in key}


# --- accessibility and marking -----------------------------------------------------------------

def test_changed_words_are_marked_by_weight_and_underline_and_described_in_text():
    passages, _ = build()
    html = render_review_page(passages)
    assert '<mark class="chg">' in html
    css = re.search(r"<style>(.*?)</style>", html, re.S).group(1)
    rule = re.search(r"mark\.chg \{(.*?)\}", css, re.S).group(1)
    assert "font-weight: 700" in rule and "text-decoration: underline" in rule
    assert "color: inherit" in rule and "background: transparent" in rule  # no colour carries the meaning
    assert html.count("Changed words:") >= 2 * len(passages)
    assert "[changed words: " in html  # text for screen readers


def test_page_structure_and_controls():
    passages, _ = build()
    html = render_review_page(passages)
    assert html.startswith("<!DOCTYPE html>") and '<html lang="en">' in html
    assert html.count("<h1>") == 1 and "<title>Review of changed passages" in html
    assert 'class="skip" href="#passages"' in html and "<main " in html and "<header>" in html and "<footer>" in html
    assert 'aria-live="polite"' in html and "<noscript>" in html
    assert "saving your answers, the download button" in html
    for label in ("Version A is right", "Version B is right", "Both are wrong (type the correct wording below)",
                  "Both are acceptable", "Cannot tell from the audio", "Correct wording or note (optional)",
                  "Play from 5 seconds before", "Stop", "Download my answers (JSON)", "Clear all answers",
                  "Load the meeting audio file from your computer"):
        assert label in html, label
    assert html.count('<input type="radio"') == 5 * len(passages)
    assert html.count("<fieldset>") == html.count("<legend>") == len(passages)
    assert "contains a listed term" in html and "other change" in html
    for p in passages:
        assert f'for="{p.id}-note"' in html and f'id="{p.id}-note"' in html


# --- security ----------------------------------------------------------------------------------

def test_transcript_markup_quotes_and_ampersands_are_escaped():
    evil = '<script>alert(1)</script> "quoted" & \'single\' <img src=x onerror=alert(2)>'
    base = f"Intro sentence here. He said {evil} loudly. Closing sentence here."
    book = "Intro sentence here. He said fine words & \"more\" loudly. Closing sentence here."
    passages, _ = build(base, book)
    html = render_review_page(passages)
    assert "<script>alert(1)</script>" not in html and "<img" not in html
    assert not any(name.startswith("on") for name, _ in collect(html).attrs)  # no event-handler attribute
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html
    assert "&#34;quoted&#34;" in html and "&amp;" in html and "&#39;single&#39;" in html
    assert html.count("<script") == 1  # only the page's own script


def test_csp_has_no_external_origin_and_matches_the_inline_script_and_style():
    passages, _ = build()
    html = render_review_page(passages)
    csp = re.search(r'http-equiv="Content-Security-Policy" content="([^"]*)"', html).group(1)
    assert "default-src 'none'" in csp and "media-src blob:" in csp and "connect-src" not in csp
    assert "unsafe-inline" not in csp and "unsafe-eval" not in csp and "http" not in csp
    script = re.search(r"<script>(.*?)</script>", html, re.S).group(1)
    style = re.search(r"<style>(.*?)</style>", html, re.S).group(1)
    assert review._csp_hash(script) in csp and review._csp_hash(style) in csp
    for banned in BANNED_IN_SCRIPT:
        assert banned not in script, banned
    assert "http://" not in html and "https://" not in html


# --- writing, CLI ------------------------------------------------------------------------------

def test_write_review_adds_only_the_page_and_key_and_is_reproducible(tmp_path):
    run, base = write_run(tmp_path)
    before = {f: f.read_bytes() for d in (run, base) for f in d.iterdir()}
    assert main(["--root", str(tmp_path), "review-page"]) == 0
    assert {f.name for f in run.iterdir()} - {f.name for f in before if f.parent == run} == {
        "review.html", "review-key.json"}
    assert all(f.read_bytes() == data for f, data in before.items())
    first = (run / "review.html").read_bytes(), (run / "review-key.json").read_bytes()
    assert main(["--root", str(tmp_path), "review-page"]) == 0
    assert first == ((run / "review.html").read_bytes(), (run / "review-key.json").read_bytes())
    key = json.loads((run / "review-key.json").read_text())
    assert key["seed"] == review.REVIEW_SEED
    assert key["runs"] == {"baseline": "deepgram-nova-3", "book": "deepgram-nova-3-book"}


def test_review_page_refuses_to_replace_a_key_for_a_different_page(tmp_path, capsys):
    run, _ = write_run(tmp_path)
    assert main(["--root", str(tmp_path), "review-page", "--seed", "1"]) == 0
    old = (run / "review-key.json").read_bytes()
    assert main(["--root", str(tmp_path), "review-page", "--seed", "2"]) == 1
    assert "different page" in capsys.readouterr().err
    assert (run / "review-key.json").read_bytes() == old
    assert main(["--root", str(tmp_path), "review-page", "--seed", "2", "--replace"]) == 0
    assert (run / "review-key.json").read_bytes() != old


def test_review_page_reports_missing_inputs_without_a_traceback(tmp_path, capsys):
    assert main(["--root", str(tmp_path), "review-page"]) == 1
    assert "FAILED" in capsys.readouterr().err


# --- tally -------------------------------------------------------------------------------------

def synthetic_key():
    def entry(i, group, a):
        b = RUN_BOOK if a == RUN_BASELINE else RUN_BASELINE
        return {"id": f"r{i:08x}", "diff_id": i, "time": f"00:0{i}:00", "group": group, "a": a, "b": b, "terms": []}
    return {"format": review.KEY_FORMAT, "page_hash": "h1", "seed": 5,
            "runs": {RUN_BASELINE: "deepgram-nova-3", RUN_BOOK: "deepgram-nova-3-book"},
            "passages": [entry(1, GROUP_LISTED, RUN_BASELINE), entry(2, GROUP_LISTED, RUN_BOOK),
                         entry(3, GROUP_LISTED, RUN_BOOK), entry(4, GROUP_OTHER, RUN_BASELINE),
                         entry(5, GROUP_OTHER, RUN_BOOK), entry(6, GROUP_OTHER, RUN_BASELINE)]}


def answers(items, page="h1"):
    return {"format": review.ANSWERS_FORMAT, "page_hash": page,
            "answers": [{"id": f"r{i:08x}", "verdict": v, "note": n, "answered_at": "t"} for i, v, n in items]}


def test_tally_resolves_versions_to_runs_per_group():
    result = tally(answers([(1, "a", ""), (2, "a", ""), (3, "b", ""), (4, "both_wrong", "the right words"),
                            (5, "both_ok", ""), (6, "cannot_tell", "")]), synthetic_key())
    listed, other = result.counts[GROUP_LISTED], result.counts[GROUP_OTHER]
    # 1: A is baseline -> baseline; 2: A is book -> book; 3: B is baseline -> baseline.
    assert (listed["baseline_right"], listed["book_right"]) == (2, 1)
    assert (other["both_wrong"], other["both_ok"], other["cannot_tell"], other["book_right"]) == (1, 1, 1, 0)
    assert result.totals == {GROUP_LISTED: 3, GROUP_OTHER: 3}
    assert [(c.time, c.verdict, c.note) for c in result.corrections] == [("00:04:00", "both_wrong", "the right words")]


def test_blank_and_missing_answers_count_as_unanswered():
    result = tally(answers([(1, "", ""), (2, None, "only a note")]), synthetic_key())
    assert result.counts[GROUP_LISTED]["unanswered"] == 3 and result.counts[GROUP_OTHER]["unanswered"] == 3
    assert [c.note for c in result.corrections] == ["only a note"]


def test_tally_refuses_a_stale_page_hash_and_malformed_answers():
    key = synthetic_key()
    with pytest.raises(ReviewError, match="refusing to tally"):
        tally(answers([(1, "a", "")], page="old"), key)
    with pytest.raises(ReviewError, match="not an"):
        tally({"page_hash": "h1", "answers": []}, key)
    with pytest.raises(ReviewError, match="not in the key"):
        tally(answers([(99, "a", "")]), key)
    with pytest.raises(ReviewError, match="two answers"):
        tally(answers([(1, "a", ""), (1, "b", "")]), key)
    with pytest.raises(ReviewError, match="unknown verdict"):
        tally(answers([(1, "great", "")]), key)


def test_tally_output_states_the_limits_and_computes_no_percentage(tmp_path):
    key_path, ans_path = tmp_path / "k.json", tmp_path / "a.json"
    key_path.write_text(json.dumps(synthetic_key()))
    ans_path.write_text(json.dumps(answers([(1, "a", "x\ny"), (2, "b", "")])))
    out = tally_files(ans_path, key_path)
    assert "book run right:" in out and "baseline right:" in out and "both wrong:" in out
    assert "both acceptable:" in out and "cannot tell:" in out
    assert "Contains a listed term (3 passages)" in out and "Other change (3 passages)" in out
    assert "2 of 6 passages answered" in out
    assert "not an accuracy rate" in out and "16 of the 21 held-out spot terms" in out and "in-sample" in out
    assert "%" not in out and "improve" not in out.replace("no improvement is claimed", "")
    assert "correction: x y" not in out and "note: x y" in out  # a note, whitespace folded


def test_review_tally_cli_refuses_a_stale_hash_and_reads_the_default_key(tmp_path, capsys):
    run, _ = write_run(tmp_path)
    assert main(["--root", str(tmp_path), "review-page"]) == 0
    key = json.loads((run / "review-key.json").read_text())
    good = {"format": review.ANSWERS_FORMAT, "page_hash": key["page_hash"],
            "answers": [{"id": key["passages"][0]["id"], "verdict": "a", "note": "", "answered_at": "t"}]}
    (tmp_path / "good.json").write_text(json.dumps(good))
    assert main(["--root", str(tmp_path), "review-tally", str(tmp_path / "good.json")]) == 0
    assert "1 of" in capsys.readouterr().out
    (tmp_path / "stale.json").write_text(json.dumps(good | {"page_hash": "0" * 16}))
    assert main(["--root", str(tmp_path), "review-tally", str(tmp_path / "stale.json")]) == 1
    assert "refusing to tally" in capsys.readouterr().err
    (tmp_path / "bad.json").write_text("{not json")
    assert main(["--root", str(tmp_path), "review-tally", str(tmp_path / "bad.json")]) == 1


# --- real data (skipped where the gitignored results are absent) --------------------------------

REAL = REAL_RUN / "deepgram-nova-3-book" / "diff-vs-baseline.json"


@pytest.mark.skipif(not REAL.exists(), reason="results/ is gitignored and absent")
def test_real_data_count_balance_and_no_mapping_in_the_markup():
    diff = json.loads(REAL.read_text())

    def load(contender):
        return Transcript.from_dict(json.loads((REAL_RUN / contender / "normalized.json").read_text()))

    passages, key = build_passages(diff, load("deepgram-nova-3"), load("deepgram-nova-3-book"), [], review.REVIEW_SEED)
    assert len(passages) == len(diff["passages"]) == 65
    assert sum(1 for k in key if k.group == GROUP_LISTED) == 49
    assert sum(1 for k in key if k.group == GROUP_OTHER) == 16
    for group, size in ((GROUP_LISTED, 49), (GROUP_OTHER, 16)):
        a_base = sum(1 for k in key if k.group == group and k.a == RUN_BASELINE)
        assert abs(a_base - size / 2) <= 1
    assert abs(sum(1 for k in key if k.a == RUN_BASELINE) - 32.5) <= 2
    html = render_review_page(passages)
    parsed = collect(html)
    assert not parsed.comments
    for _, value in parsed.attrs:  # transcript words may say "book"; no attribute may
        assert not re.search(r"baseline|book|nova-3|deepgram", value, re.I), value
    assert not re.search(r"Speaker \d", " ".join(parsed.text))
