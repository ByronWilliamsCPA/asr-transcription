from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import threading
from dataclasses import replace
from difflib import SequenceMatcher
from html.parser import HTMLParser
from pathlib import Path
from typing import IO, TYPE_CHECKING, ClassVar, Never

import pytest

from asr_transcription import review
from asr_transcription.cli import main
from asr_transcription.review import (
    GROUP_LISTED,
    GROUP_OTHER,
    MAX_CONTEXT_WORDS,
    RUN_BASELINE,
    RUN_BOOK,
    ReviewError,
    assign_versions,
    build_passages,
    limits_text,
    page_hash,
    render_review_page,
    tally,
    tally_files,
    tokens,
)
from asr_transcription.schema import Segment, Transcript

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

BASE = (
    "Welcome to the meeting. We will hear from team Kane today. He leads the fund. Thanks, Renee. "
    "Next item is the SAFE report. It is short. Then Cain will talk about pacing. "
    "We should be done very soon. Any questions? None yet. Thank you all."
)
BOOK = (
    "Welcome to the meeting. We will hear from Tim Kane today. He leads the fund. Thanks, Raneen. "
    "Next item is the SAIF report. It is short. Then Kane will talk about pacing. "
    "We should be done soon. Any questions? None yet. Thank you all, again."
)
LISTED_TERMS = {"Tim Kane": ["book"], "SAIF": ["book"]}
REAL_RUN = Path(__file__).resolve().parents[1] / "results" / "full"
# Constructs the generated script must never contain. They are written in fragments so that this
# test file does not itself contain the call syntax that code scanners flag.
BANNED_IN_SCRIPT = (
    "inner" + "HTML",
    "outer" + "HTML",
    "insertAdjacent" + "HTML",
    "document." + "write",
    "ev" + "al(",
    "fet" + "ch(",
    "XMLHttp" + "Request",
    "send" + "Beacon",
    "Web" + "Socket",
)


def to_transcript(text: str, cid: str) -> Transcript:
    words = text.split()
    segs = [
        Segment(i * 2.0, i * 2.0 + 2.0, "Speaker 7", " ".join(words[i : i + 6]))
        for i in range(0, len(words), 6)
    ]
    return Transcript(cid, segs)


def make_diff(
    base_text: str, book_text: str, listed: set[str] = frozenset({"team", "SAFE"})
) -> dict:
    """The diff-file schema, computed the way the real file was: lowercase alphanumeric tokens,
    changed opcodes separated by at most one equal token merged into one passage."""

    def flat(text: str) -> tuple[list[str], list[str], list[int]]:
        words, toks, owner = text.split(), [], []
        for i, w in enumerate(words):
            for t in tokens(w):
                toks.append(t)
                owner.append(i)
        return words, toks, owner

    bw, bt, bo = flat(base_text)
    kw, kt, ko = flat(book_text)
    ops = [
        op
        for op in SequenceMatcher(None, bt, kt, autojunk=False).get_opcodes()
        if op[0] != "equal"
    ]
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
        passages.append(
            {
                "id": n,
                "start": float(bo[i1] * 2.0 if i1 < len(bo) else 0.0),
                "baseline_text": btext,
                "book_text": ktext,
                "baseline_token_range": [i1, i2],
                "book_token_range": [j1, j2],
                "involves_listed_term": is_listed,
                "terms": LISTED_TERMS if is_listed else {},
            }
        )
    return {"note": "synthetic", "passages": passages}


SEED = 987654321987


def build(
    base_text: str = BASE,
    book_text: str = BOOK,
    seed: int = SEED,
    agenda: Iterable[dict[str, object]] = (),
) -> tuple[list[review.Passage], list[review.KeyEntry]]:
    diff = make_diff(base_text, book_text)
    return build_passages(
        diff,
        to_transcript(base_text, "b"),
        to_transcript(book_text, "k"),
        list(agenda),
        seed,
    )


def write_run(
    root: Path, base_text: str = BASE, book_text: str = BOOK
) -> tuple[Path, Path]:
    full = root / "results" / "full"
    run, base = full / "deepgram-nova-3-book", full / "deepgram-nova-3"
    for d, text, cid in ((base, base_text, "b"), (run, book_text, "k")):
        d.mkdir(parents=True)
        (d / "normalized.json").write_text(
            json.dumps(to_transcript(text, cid).to_dict())
        )
    (run / "diff-vs-baseline.json").write_text(
        json.dumps(make_diff(base_text, book_text))
    )
    (root / "config").mkdir()
    (root / "config" / "agenda.json").write_text(
        json.dumps([{"start": 0, "title": "1. Minutes"}])
    )
    return run, base


class Collector(HTMLParser):
    """Collects every attribute value, comment and visible text of a page (script and style apart)."""

    def __init__(self) -> None:
        super().__init__()
        self.attrs: list[tuple[str, str]] = []
        self.comments: list[str] = []
        self.text: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.attrs.extend((k, v or "") for k, v in attrs)
        self._skip += tag in ("script", "style")

    def handle_endtag(self, tag: str) -> None:
        self._skip -= tag in ("script", "style")

    def handle_data(self, data: str) -> None:
        if not self._skip:
            self.text.append(data)

    def handle_comment(self, data: str) -> None:
        self.comments.append(data)


def collect(html: str) -> Collector:
    c = Collector()
    c.feed(html)
    return c


# --- passages, versions, ids -------------------------------------------------------------------


def test_every_diff_passage_becomes_a_passage_with_two_versions_and_an_opaque_id() -> (
    None
):
    diff = make_diff(BASE, BOOK)
    passages, key = build()
    assert len(passages) == len(diff["passages"]) == len(key) >= 5
    ids = [p.id for p in passages]
    assert len(set(ids)) == len(ids)
    for p in passages:
        assert re.fullmatch(r"r[0-9a-f]{8}", p.id)
        assert p.a.parts and p.b.parts and p.a != p.b
    assert [p.seconds for p in passages] == sorted(p.seconds for p in passages)


def test_key_resolves_a_and_b_to_the_matching_run_text() -> None:
    diff = make_diff(BASE, BOOK)
    by_diff = {p["id"]: p for p in diff["passages"]}
    passages, key = build()
    for p, k in zip(passages, key, strict=True):
        assert p.id == k.id and {k.a, k.b} == {RUN_BASELINE, RUN_BOOK}
        src = by_diff[k.diff_id]
        want = {RUN_BASELINE: src["baseline_text"], RUN_BOOK: src["book_text"]}
        assert (p.a.changed, p.b.changed) == (want[k.a], want[k.b])


def test_each_version_shows_the_preceding_and_following_sentence() -> None:
    passages, key = build()
    first = next(p for p, k in zip(passages, key, strict=True) if k.diff_id == 0)
    for version in (first.a, first.b):
        text = " ".join(t for _, t in version.parts)
        assert "Welcome to the meeting. We will hear from" in text
        assert "today. He leads the fund." in text


def test_an_insertion_or_deletion_shows_a_gap_marker_and_says_so() -> None:
    passages, _ = build()
    gap = [v for p in passages for v in (p.a, p.b) if not v.changed]
    assert gap, "the fixture holds one deletion and one insertion"
    html = render_review_page(passages)
    assert (
        "(no word here)" in html
        and "this version has no word at the marked point" in html
    )


def test_long_context_is_capped_and_marked_with_an_ellipsis() -> None:
    filler = " ".join(f"word{i}" for i in range(300))
    base, book = f"{filler} team Kane {filler}.", f"{filler} Tim Kane {filler}."
    passages, _ = build(base, book)
    assert len(passages) == 1
    for v in (passages[0].a, passages[0].b):
        assert v.parts[0][1].startswith("\u2026") and v.parts[-1][1].endswith("\u2026")
        assert sum(len(t.split()) for _, t in v.parts) <= 2 * MAX_CONTEXT_WORDS + 3


def test_a_diff_that_does_not_match_the_transcripts_is_refused() -> None:
    diff = make_diff(BASE, BOOK)
    diff["passages"][0]["baseline_text"] = "something else"
    with pytest.raises(ReviewError, match="do not match the diff file"):
        build_passages(diff, to_transcript(BASE, "b"), to_transcript(BOOK, "k"), [], 1)
    with pytest.raises(ReviewError, match="no passages"):
        build_passages(
            {"passages": []}, to_transcript(BASE, "b"), to_transcript(BOOK, "k"), [], 1
        )


def test_agenda_item_is_shown_as_a_number_only_never_the_title() -> None:
    agenda = [
        {"start": 0, "title": "1. Confidential Minutes"},
        {"start": 8, "title": "2. Quarterly SAIF Reports"},
    ]
    passages, _ = build(agenda=agenda)
    html = render_review_page(passages)
    assert "Agenda item 1" in html and "Agenda item 2" in html
    for title_text in ("Confidential", "Minutes", "Quarterly", "Reports", "1. ", "2. "):
        assert title_text not in html, title_text
    assert "Speaker 7" not in html
    assert all(
        "Confidential" not in p.agenda and "Reports" not in p.agenda for p in passages
    )


# --- blinding ----------------------------------------------------------------------------------


def test_assignment_is_deterministic_for_a_seed_and_balanced_within_each_group() -> (
    None
):
    fake = [{"id": i, "involves_listed_term": i % 4 != 0} for i in range(65)]
    first, again = assign_versions(fake, 7), assign_versions(fake, 7)
    assert first == again and first != assign_versions(fake, 8)
    for listed in (True, False):
        group = [first[p["id"]] for p in fake if p["involves_listed_term"] == listed]
        a_is_baseline = sum(1 for a, _ in group if a == RUN_BASELINE)
        assert abs(a_is_baseline - len(group) / 2) <= 0.5
        assert all({a, b} == {RUN_BASELINE, RUN_BOOK} for a, b in group)


def test_page_and_key_are_reproducible_and_the_hash_follows_the_assignment() -> None:
    p1, k1 = build(seed=3)
    p2, k2 = build(seed=3)
    assert render_review_page(p1) == render_review_page(p2) and k1 == k2
    assert len({page_hash(build(seed=s)[0]) for s in range(1, 8)}) > 1


def test_page_never_names_the_runs_or_the_mapping() -> None:
    passages, key = build()
    html = render_review_page(passages)
    low = html.lower()
    for word in ("baseline", "book", "nova-3", "deepgram", "speaker 7"):
        assert word not in low, word
    assert "20261220" not in html and str(SEED) not in html
    parsed = collect(html)
    for k in key:
        assert all(k.a not in v and k.b not in v for _, v in parsed.attrs)
    assert not parsed.comments


def test_ids_do_not_follow_the_diff_index_or_the_time_order_and_depend_on_the_seed_only() -> (
    None
):
    def ids_by_diff_index(seed: int) -> list[str]:
        _, key = build(seed=seed)
        return [k.id for k in sorted(key, key=lambda k: k.diff_id)]

    ids = ids_by_diff_index(SEED)
    assert len(ids) >= 5 and len(set(ids)) == len(ids)
    for n, pid in enumerate(ids):
        assert pid not in {f"r{n:08x}", f"r{n}", f"r{n:x}"}, (
            "an id must not be the diff index in disguise"
        )
    # passages are listed in time order; the ids must not rise or fall with it, for most seeds
    monotone = [
        i
        for i in map(ids_by_diff_index, range(1, 31))
        if i in (sorted(i), sorted(i, reverse=True))
    ]
    assert len(monotone) <= 2, (
        f"{len(monotone)} of 30 seeds gave ids ordered like the passages"
    )
    assert ids_by_diff_index(SEED) == ids, "the same seed must give the same ids"
    other = ids_by_diff_index(SEED + 1)
    assert not set(ids) & set(other), "another seed must give different ids"


# --- accessibility and marking -----------------------------------------------------------------


def test_changed_words_are_marked_by_weight_and_underline_and_described_in_text() -> (
    None
):
    passages, _ = build()
    html = render_review_page(passages)
    assert '<mark class="chg">' in html
    css = re.search(r"<style>(.*?)</style>", html, re.DOTALL).group(1)
    rule = re.search(r"mark\.chg \{(.*?)\}", css, re.DOTALL).group(1)
    assert "font-weight: 700" in rule and "text-decoration: underline" in rule
    assert (
        "color: inherit" in rule and "background: transparent" in rule
    )  # no colour carries the meaning
    assert html.count("Changed words:") >= 2 * len(passages)
    assert "[changed words: " in html  # text for screen readers


def test_page_structure_and_controls() -> None:
    passages, _ = build()
    html = render_review_page(passages)
    assert html.startswith("<!DOCTYPE html>") and '<html lang="en">' in html
    assert html.count("<h1>") == 1 and "<title>Review of changed passages" in html
    assert (
        'class="skip" href="#passages"' in html
        and "<main " in html
        and "<header>" in html
        and "<footer>" in html
    )
    assert (
        'aria-live", "polite"' in html
        and 'id="progress" aria-live' not in html
        and "<noscript>" in html
    )
    assert "saving your answers, the download button" in html
    for label in (
        "Version A is right",
        "Version B is right",
        "Both are wrong (type the correct wording below)",
        "Both are acceptable",
        "Cannot tell from the audio",
        "Correct wording or note (optional)",
        "Play from 5 seconds before",
        "Stop",
        "Download my answers (JSON)",
        "Clear all answers",
        "Load the meeting audio file from your computer",
    ):
        assert label in html, label
    assert html.count('<input type="radio"') == 5 * len(passages)
    assert html.count("<fieldset>") == html.count("<legend>") == len(passages)
    assert "contains a listed term" in html and "other change" in html
    for p in passages:
        assert f'for="{p.id}-note"' in html and f'id="{p.id}-note"' in html


# --- security ----------------------------------------------------------------------------------


def test_transcript_markup_quotes_and_ampersands_are_escaped() -> None:
    evil = (
        "<script>alert(1)</script> \"quoted\" & 'single' <img src=x onerror=alert(2)>"
    )
    base = f"Intro sentence here. He said {evil} loudly. Closing sentence here."
    book = 'Intro sentence here. He said fine words & "more" loudly. Closing sentence here.'
    passages, _ = build(base, book)
    html = render_review_page(passages)
    assert "<script>alert(1)</script>" not in html and "<img" not in html
    assert not any(
        name.startswith("on") for name, _ in collect(html).attrs
    )  # no event-handler attribute
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html
    assert "&#34;quoted&#34;" in html and "&amp;" in html and "&#39;single&#39;" in html
    assert html.count("<script") == 1  # only the page's own script


def test_hostile_transcript_text_in_the_shared_context_is_escaped_too() -> None:
    evil = "<b>bold</b> <script>alert(1)</script> \"q\" 'single' & <img src=x onerror=alert(2)> x&y"
    base = f"Intro {evil} here. He met team Kane today. Close {evil} here."
    book = f"Intro {evil} here. He met Tim Kane today. Close {evil} here."
    passages, _ = build(base, book)
    assert len(passages) == 1
    html = render_review_page(passages)
    assert_identical_outside_marks(html, 1)
    for raw in (
        "<b>bold</b>",
        "<script>alert(1)</script>",
        "<img",
        "onerror=alert(2)>",
        "'single'",
        '"q"',
    ):
        assert raw not in html, raw
    assert html.count("<script") == 1  # only the page's own script
    assert not any(name.startswith("on") for name, _ in collect(html).attrs)
    for version in version_html(html).values():
        for paragraph, _ in version.values():
            context = outside_marks(paragraph)
            for escaped in (
                "&lt;b&gt;bold&lt;/b&gt;",
                "&lt;script&gt;alert(1)&lt;/script&gt;",
                "&#34;q&#34;",
                "&#39;single&#39;",
                "x&amp;y",
                "&lt;img src=x",
            ):
                assert escaped in context, escaped


def test_csp_has_no_external_origin_and_matches_the_inline_script_and_style() -> None:
    passages, _ = build()
    html = render_review_page(passages)
    csp = re.search(
        r'http-equiv="Content-Security-Policy" content="([^"]*)"', html
    ).group(1)
    assert (
        "default-src 'none'" in csp
        and "media-src blob:" in csp
        and "connect-src" not in csp
    )
    assert "unsafe-inline" not in csp and "unsafe-eval" not in csp and "http" not in csp
    script = re.search(r"<script>(.*?)</script>", html, re.DOTALL).group(1)
    style = re.search(r"<style>(.*?)</style>", html, re.DOTALL).group(1)
    assert review._csp_hash(script) in csp and review._csp_hash(style) in csp
    for banned in BANNED_IN_SCRIPT:
        assert banned not in script, banned
    assert "http://" not in html and "https://" not in html


# --- writing, CLI ------------------------------------------------------------------------------


def test_write_review_adds_only_the_page_and_key_and_is_reproducible(
    tmp_path: Path,
) -> None:
    run, base = write_run(tmp_path)
    before = {f: f.read_bytes() for d in (run, base) for f in d.iterdir()}
    assert main(["--root", str(tmp_path), "review-page", "--seed", "11"]) == 0
    assert {f.name for f in run.iterdir()} - {
        f.name for f in before if f.parent == run
    } == {"review.html", "review-key.json"}
    assert all(f.read_bytes() == data for f, data in before.items())
    first = (run / "review.html").read_bytes(), (run / "review-key.json").read_bytes()
    assert main(["--root", str(tmp_path), "review-page", "--seed", "11"]) == 0
    assert first == (
        (run / "review.html").read_bytes(),
        (run / "review-key.json").read_bytes(),
    )
    key = json.loads((run / "review-key.json").read_text())
    assert key["seed"] == 11
    assert key["runs"] == {
        "baseline": "deepgram-nova-3",
        "book": "deepgram-nova-3-book",
    }


def test_review_page_refuses_to_replace_a_key_for_a_different_page(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    run, _ = write_run(tmp_path)
    assert main(["--root", str(tmp_path), "review-page", "--seed", "1"]) == 0
    old = (run / "review-key.json").read_bytes()
    assert main(["--root", str(tmp_path), "review-page", "--seed", "2"]) == 1
    assert "different page" in capsys.readouterr().err
    assert (run / "review-key.json").read_bytes() == old
    assert (
        main(["--root", str(tmp_path), "review-page", "--seed", "2", "--replace"]) == 0
    )
    assert (run / "review-key.json").read_bytes() != old


def test_review_page_reports_missing_inputs_without_a_traceback(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["--root", str(tmp_path), "review-page", "--seed", "11"]) == 1
    assert "FAILED" in capsys.readouterr().err


# --- tally -------------------------------------------------------------------------------------


def synthetic_key() -> dict[str, object]:
    def entry(i: int, group: str, a: str) -> dict[str, object]:
        b = RUN_BOOK if a == RUN_BASELINE else RUN_BASELINE
        return {
            "id": f"r{i:08x}",
            "diff_id": i,
            "time": f"00:0{i}:00",
            "group": group,
            "a": a,
            "b": b,
            "terms": [],
        }

    return {
        "format": review.KEY_FORMAT,
        "page_hash": "h1",
        "seed": 5,
        "runs": {RUN_BASELINE: "deepgram-nova-3", RUN_BOOK: "deepgram-nova-3-book"},
        "passages": [
            entry(1, GROUP_LISTED, RUN_BASELINE),
            entry(2, GROUP_LISTED, RUN_BOOK),
            entry(3, GROUP_LISTED, RUN_BOOK),
            entry(4, GROUP_OTHER, RUN_BASELINE),
            entry(5, GROUP_OTHER, RUN_BOOK),
            entry(6, GROUP_OTHER, RUN_BASELINE),
        ],
    }


def answers(
    items: Iterable[tuple[int, str, str]], page: str = "h1"
) -> dict[str, object]:
    return {
        "format": review.ANSWERS_FORMAT,
        "page_hash": page,
        "answers": [
            {"id": f"r{i:08x}", "verdict": v, "note": n, "answered_at": "t"}
            for i, v, n in items
        ],
    }


def test_tally_resolves_versions_to_runs_per_group() -> None:
    result = tally(
        answers(
            [
                (1, "a", ""),
                (2, "a", ""),
                (3, "b", ""),
                (4, "both_wrong", "the right words"),
                (5, "both_ok", ""),
                (6, "cannot_tell", ""),
            ]
        ),
        synthetic_key(),
    )
    listed, other = result.counts[GROUP_LISTED], result.counts[GROUP_OTHER]
    # 1: A is baseline -> baseline; 2: A is book -> book; 3: B is baseline -> baseline.
    assert (listed["baseline_right"], listed["book_right"]) == (2, 1)
    assert (
        other["both_wrong"],
        other["both_ok"],
        other["cannot_tell"],
        other["book_right"],
    ) == (1, 1, 1, 0)
    assert result.totals == {GROUP_LISTED: 3, GROUP_OTHER: 3}
    assert [(c.time, c.verdict, c.note) for c in result.corrections] == [
        ("00:04:00", "both_wrong", "the right words")
    ]


def test_blank_and_missing_answers_count_as_unanswered() -> None:
    result = tally(answers([(1, "", ""), (2, None, "only a note")]), synthetic_key())
    assert (
        result.counts[GROUP_LISTED]["unanswered"] == 3
        and result.counts[GROUP_OTHER]["unanswered"] == 3
    )
    assert [c.note for c in result.corrections] == ["only a note"]


def test_tally_refuses_a_stale_page_hash_and_malformed_answers() -> None:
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


def test_tally_output_states_the_limits_and_computes_no_percentage(
    tmp_path: Path,
) -> None:
    key_path, ans_path = tmp_path / "k.json", tmp_path / "a.json"
    key_path.write_text(json.dumps(synthetic_key()))
    ans_path.write_text(json.dumps(answers([(1, "a", "x\ny"), (2, "b", "")])))
    out = tally_files(ans_path, key_path)
    assert (
        "book run right:" in out and "baseline right:" in out and "both wrong:" in out
    )
    assert "both acceptable:" in out and "cannot tell:" in out
    assert (
        "Contains a listed term (3 passages)" in out
        and "Other change (3 passages)" in out
    )
    assert "2 of 6 passages answered" in out
    assert (
        "not an accuracy rate" in out
        and "16 of the 21 held-out spot terms" in out
        and "in-sample" in out
    )
    assert "%" not in out and "improve" not in out.replace(
        "no improvement is claimed", ""
    )
    assert (
        "correction: x y" not in out and "note: x y" in out
    )  # a note, whitespace folded


def test_review_tally_cli_refuses_a_stale_hash_and_reads_the_default_key(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    run, _ = write_run(tmp_path)
    assert main(["--root", str(tmp_path), "review-page", "--seed", "11"]) == 0
    key = json.loads((run / "review-key.json").read_text())
    good = {
        "format": review.ANSWERS_FORMAT,
        "page_hash": key["page_hash"],
        "answers": [
            {
                "id": key["passages"][0]["id"],
                "verdict": "a",
                "note": "",
                "answered_at": "t",
            }
        ],
    }
    (tmp_path / "good.json").write_text(json.dumps(good))
    assert (
        main(["--root", str(tmp_path), "review-tally", str(tmp_path / "good.json")])
        == 0
    )
    assert "1 of" in capsys.readouterr().out
    (tmp_path / "stale.json").write_text(json.dumps(good | {"page_hash": "0" * 16}))
    assert (
        main(["--root", str(tmp_path), "review-tally", str(tmp_path / "stale.json")])
        == 1
    )
    assert "refusing to tally" in capsys.readouterr().err
    (tmp_path / "bad.json").write_text("{not json")
    assert (
        main(["--root", str(tmp_path), "review-tally", str(tmp_path / "bad.json")]) == 1
    )


# --- real data (skipped where the gitignored results are absent) --------------------------------

REAL = REAL_RUN / "deepgram-nova-3-book" / "diff-vs-baseline.json"


@pytest.mark.skipif(not REAL.exists(), reason="results/ is gitignored and absent")
def test_real_data_count_balance_and_no_mapping_in_the_markup() -> None:
    diff = json.loads(REAL.read_text())

    def load(contender: str) -> Transcript:
        return Transcript.from_dict(
            json.loads((REAL_RUN / contender / "normalized.json").read_text())
        )

    passages, key = build_passages(
        diff, load("deepgram-nova-3"), load("deepgram-nova-3-book"), [], SEED
    )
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
        assert not re.search(r"baseline|book|nova-3|deepgram", value, re.IGNORECASE), (
            value
        )
    assert not re.search(r"Speaker \d", " ".join(parsed.text))


# --- shared context outside the changed passages ---

_ARTICLE = re.compile(
    r'<article class="passage" id="(r[0-9a-f]+)".*?</article>', re.DOTALL
)
_VERSION = re.compile(
    r'<div class="version"[^>]*>\s*<h4[^>]*>Version ([AB])</h4>\s*<p>(.*?)</p>\s*'
    r'<p class="chgd">(.*?)</p>',
    re.DOTALL,
)
_MARK = re.compile(r'<mark class="chg">.*?</mark>', re.DOTALL)


def version_html(html: str) -> dict[str, dict[str, tuple[str, str]]]:
    """passage id -> {"A": (paragraph html, changed-words line), "B": (...)}, read from the page itself."""
    out: dict[str, dict[str, tuple[str, str]]] = {}
    for article in _ARTICLE.finditer(html):
        found = {
            m.group(1): (m.group(2), m.group(3))
            for m in _VERSION.finditer(article.group(0))
        }
        assert set(found) == {"A", "B"}, article.group(1)
        out[article.group(1)] = found
    return out


def outside_marks(paragraph: str) -> str:
    """The paragraph with every marked span replaced by one token, so only the unmarked part remains."""
    return _MARK.sub("<MARKED>", paragraph)


def assert_identical_outside_marks(html: str, expected_passages: int) -> None:
    pairs = version_html(html)
    assert len(pairs) == expected_passages
    for pid, versions in pairs.items():
        a, b = versions["A"][0], versions["B"][0]
        assert a.count('<mark class="chg">') == b.count('<mark class="chg">') == 1, pid
        assert outside_marks(a) == outside_marks(b), pid


# A context that is hostile to blinding: case-only and punctuation-only differences (never passages),
# a word split differently, a zero-token word, a neighbouring changed passage, an insert and a delete.
HARD_BASE = (
    "Alpha opened the meeting. The state accident insurance fund was discussed. Then the board met, "
    "and the well-known plan was read. Next item is the SAFE report. Thanks, Renee. We went on & on "
    "about private equity. Then Cain spoke. The NFI Odyssey fund did well. Strategies were reviewed "
    "at length. Done soon. Any more? None yet. Thank you all."
)
HARD_BOOK = (
    "Alpha opened the meeting. The State Accident Insurance Fund was discussed. Then the Board met; "
    "and the well known plan was read. Next item is the SAIF report. Thanks, Raneen. We went on on "
    "about Private Equity. Then Kane spoke. The NFI-ODCEY fund did well. Strategies were reviewed "
    "at length. Done soon, really. Any more? None yet. Thank you all."
)


def test_versions_are_identical_outside_the_marked_span_on_a_hostile_fixture() -> None:
    for seed in (1, 2, 3):
        passages, _ = build(HARD_BASE, HARD_BOOK, seed)
        assert len(passages) >= 5
        assert_identical_outside_marks(render_review_page(passages), len(passages))
        for (
            p
        ) in passages:  # the same invariant on the model, not only on the rendered text
            assert [x for x in p.a.parts if x[0] not in ("chg", "gap")] == [
                x for x in p.b.parts if x[0] not in ("chg", "gap")
            ]


def test_versions_are_identical_outside_the_marked_span_on_the_basic_fixture() -> None:
    passages, _ = build()
    assert_identical_outside_marks(render_review_page(passages), len(passages))


def test_a_case_only_difference_in_the_context_leaks_nothing() -> None:
    base = (
        "Intro sentence here. The state accident insurance fund met on the board. We heard team Kane today. "
        "Closing sentence here."
    )
    book = (
        "Intro sentence here. The State Accident Insurance Fund met on the Board. We heard Tim Kane today. "
        "Closing sentence here."
    )
    passages, _ = build(base, book)
    assert len(passages) == 1, "case-only differences must not become passages"
    html = render_review_page(passages)
    assert_identical_outside_marks(html, 1)
    for spelling in (
        "state accident",
        "State Accident",
        "insurance fund",
        "Insurance Fund",
        "the board",
        "the Board",
    ):
        assert spelling not in html, spelling
    assert (
        "[ ... ]" in html
    )  # the differing words are replaced by one neutral placeholder
    assert "because the two source transcripts disagree about them" in html
    a, b = (x.parts for x in (passages[0].a, passages[0].b))
    assert [t for k, t in a if k == "plain"] == [t for k, t in b if k == "plain"]


_MASK = re.compile(r'<span class="mask">.*?</span></span>', re.DOTALL)


def mask_spans(paragraph: str) -> list[str]:
    return _MASK.findall(paragraph)


def test_a_neighbouring_changed_passage_is_rendered_identically_in_both_versions() -> (
    None
):
    passages, _ = build()
    html = render_review_page(passages)
    pairs = version_html(html)
    renee = next(p for p in passages if "Renee." in (p.a.changed, p.b.changed))
    safe_number = next(
        p.number for p in passages if "SAFE" in (p.a.changed, p.b.changed)
    )
    a_html, b_html = pairs[renee.id]["A"][0], pairs[renee.id]["B"][0]
    assert outside_marks(a_html) == outside_marks(b_html)
    for text in (a_html, b_html):
        assert "SAFE" not in outside_marks(text) and "SAIF" not in outside_marks(text)
        naming = [m for m in mask_spans(text) if f"see passage {safe_number}" in m]
        assert len(naming) == 1, (
            "the neighbour must be exactly one placeholder, named for screen readers too"
        )
        assert (
            naming[0].count(f"see passage {safe_number}") == 2
        )  # the visible copy and the spoken copy
    assert mask_spans(a_html) == mask_spans(b_html) and mask_spans(a_html)
    masks_a = [(k, t) for k, t in renee.a.parts if k == review.KIND_MASK]
    masks_b = [(k, t) for k, t in renee.b.parts if k == review.KIND_MASK]
    assert (
        masks_a == masks_b and (review.KIND_MASK, f"passage {safe_number}") in masks_a
    )


def test_an_insertion_next_to_the_passage_is_a_placeholder_in_both_versions() -> None:
    base = "One two three. Four five six seven eight. Nine ten eleven."
    book = "One two three. Four five extra six seven eights. Nine ten eleven."
    passages, _ = build(base, book)
    assert len(passages) == 2
    html = render_review_page(passages)
    assert_identical_outside_marks(html, 2)
    pairs = version_html(html)
    first, second = passages
    for mine, other in ((first, second), (second, first)):
        for label in ("A", "B"):
            masks = mask_spans(pairs[mine.id][label][0])
            assert (
                len(masks) == 1 and masks[0].count(f"see passage {other.number}") == 2
            ), (mine.number, masks)


def test_a_word_deleted_next_to_a_passage_never_shows_in_the_neighbours_context() -> (
    None
):
    # The baseline repeats "that"; the key-term run drops one. The neighbour is the Cain/Kane passage.
    base = "Intro. He said that that was fine and we all agreed on it, then Cain spoke today. Close here."
    book = "Intro. He said that was fine and we all agreed on it, then Kane spoke today. Close here."
    passages, _ = build(base, book)
    assert len(passages) == 2
    html = render_review_page(passages)
    assert_identical_outside_marks(html, 2)
    kane = next(p for p in passages if "Kane" in (p.a.changed, p.b.changed))
    deletion = next(p for p in passages if p is not kane)
    assert "" in (deletion.a.changed, deletion.b.changed), (
        "the other passage is the deletion"
    )
    pairs = version_html(html)
    for label, version in (("A", kane.a), ("B", kane.b)):
        plain = " ".join(t for k, t in version.parts if k == review.KIND_PLAIN)
        assert "that that" not in plain, plain
        assert [t for k, t in version.parts if k == review.KIND_MASK] == [
            f"passage {deletion.number}"
        ]
        shown = outside_marks(pairs[kane.id][label][0])
        assert "that that" not in shown and "said that" not in shown, shown
        assert len(mask_spans(shown)) == 1


def test_the_word_a_changed_token_sits_in_is_marked_whole_in_both_versions() -> None:
    base = "Intro sentence here. The NFI Odyssey fund did well. Closing sentence here."
    book = "Intro sentence here. The NFI-ODCEY fund did well. Closing sentence here."
    passages, key = build(base, book)
    assert len(passages) == 1
    changed = dict(
        zip(
            (key[0].a, key[0].b),
            (passages[0].a.changed, passages[0].b.changed),
            strict=True,
        )
    )
    assert changed == {RUN_BASELINE: "NFI Odyssey", RUN_BOOK: "NFI-ODCEY"}
    assert_identical_outside_marks(render_review_page(passages), 1)


def test_the_build_refuses_transcripts_that_disagree_outside_the_changed_passages() -> (
    None
):
    diff = make_diff(BASE, BOOK)
    bad_book = BOOK.replace("pacing", "tempo")
    with pytest.raises(ReviewError, match="outside the changed passages"):
        build_passages(
            diff, to_transcript(BASE, "b"), to_transcript(bad_book, "k"), [], 1
        )


def test_page_explains_the_placeholder_and_no_longer_promises_more_than_it_does() -> (
    None
):
    passages, _ = build(HARD_BASE, HARD_BOOK)
    html = render_review_page(passages)
    assert "Words that differ between the two versions are" not in html
    assert "[ ... ]" in html and "identical in both versions" in html
    assert "differ between the versions" not in html, (
        "the spoken placeholder must not contradict the page"
    )
    assert (
        html.count("because the two source transcripts disagree about them")
        == html.count('class="mask"') - 1
    )
    assert (
        "does not tell the versions apart" in html
        and "carries no information" not in html
    )
    css = re.search(r"<style>(.*?)</style>", html, re.DOTALL).group(1)
    assert "nowrap" not in re.search(r"\.mask \{(.*?)\}", css, re.DOTALL).group(1), (
        "a placeholder must be able to wrap"
    )
    assert "bold and underlined" in html and "whole word" in html
    assert "dotted" not in html and "nearby passage" not in html
    assert 'class="oth"' not in html


@pytest.mark.skipif(not REAL.exists(), reason="results/ is gitignored and absent")
def test_real_data_versions_are_identical_outside_the_marked_span() -> None:
    diff = json.loads(REAL.read_text())

    def load(contender: str) -> Transcript:
        return Transcript.from_dict(
            json.loads((REAL_RUN / contender / "normalized.json").read_text())
        )

    for seed in (5, 6):
        passages, _ = build_passages(
            diff, load("deepgram-nova-3"), load("deepgram-nova-3-book"), [], seed
        )
        assert_identical_outside_marks(render_review_page(passages), 65)


# --- opaque ids and the page hash ---


def test_ids_are_not_the_diff_index_not_ordered_by_it_and_not_derived_from_the_text() -> (
    None
):
    diff = make_diff(BASE, BOOK)
    by_diff = {p["id"]: p for p in diff["passages"]}
    for seed in (SEED, 4, 77):
        _, key = build(seed=seed)
        entries = sorted(key, key=lambda k: k.diff_id)
        ids = [k.id for k in entries]
        assert len(ids) >= 5
        for k in entries:
            n = k.diff_id
            simple = {
                f"r{n:08x}",
                f"r{n}",
                f"r{n:x}",
                f"r{n:02x}",
                f"r{n:08d}",
                f"r{n:04x}",
            }
            assert k.id not in simple
            src = by_diff[n]
            for text in (
                src["baseline_text"],
                src["book_text"],
                str(n),
                k.time,
                f"{src['start']}",
            ):
                for algo in (hashlib.sha256, hashlib.sha1, hashlib.md5):
                    assert k.id != "r" + algo(text.encode()).hexdigest()[:8], (
                        text,
                        algo,
                    )
        assert ids != sorted(ids) and ids != sorted(ids, reverse=True), (
            "ids must not be monotonic in the diff index"
        )
        by_time = [
            k.id
            for k in sorted(key, key=lambda k: (by_diff[k.diff_id]["start"], k.diff_id))
        ]
        assert by_time != sorted(by_time) and by_time != sorted(by_time, reverse=True)


def test_page_hash_changes_when_the_a_b_assignment_of_any_passage_changes() -> None:
    passages, _ = build()
    base_hash = page_hash(passages)
    for i, p in enumerate(passages):
        swapped = list(passages)
        swapped[i] = replace(p, a=p.b, b=p.a)
        assert page_hash(swapped) != base_hash, (
            f"swapping A and B of passage {i} did not change the hash"
        )


def test_page_hash_changes_when_any_displayed_text_changes() -> None:
    passages, _ = build()
    base_hash = page_hash(passages)
    for i, p in enumerate(passages):
        for side in ("a", "b"):
            version = getattr(p, side)
            kind, text = version.parts[0]
            edited = replace(version, parts=((kind, text + "x"), *version.parts[1:]))
            changed = list(passages)
            changed[i] = replace(p, **{side: edited})
            assert page_hash(changed) != base_hash
    assert page_hash(list(passages)) == base_hash
    assert (
        page_hash(
            [replace(passages[0], seconds=passages[0].seconds + 1), *passages[1:]]
        )
        != base_hash
    )


# --- seed handling ---


def test_the_default_seed_is_random_per_build_and_is_stored_only_in_the_key(
    tmp_path: Path,
) -> None:
    seeds = set()
    for i in range(3):
        run, _ = write_run(tmp_path / str(i))
        assert main(["--root", str(tmp_path / str(i)), "review-page"]) == 0
        key = json.loads((run / "review-key.json").read_text())
        html = (run / "review.html").read_text()
        seeds.add(key["seed"])
        assert key["seed"] != 20261220 and key["seed"] > 2**40, (
            "a public constant or a small guessable seed"
        )
        assert str(key["seed"]) not in html and "20261220" not in html
    assert len(seeds) == 3
    assert not hasattr(review, "REVIEW_SEED")


def test_rebuilding_the_same_passages_reuses_the_stored_seed(tmp_path: Path) -> None:
    run, _ = write_run(tmp_path)
    assert main(["--root", str(tmp_path), "review-page"]) == 0
    first = (run / "review.html").read_bytes(), (run / "review-key.json").read_bytes()
    assert main(["--root", str(tmp_path), "review-page"]) == 0
    assert first == (
        (run / "review.html").read_bytes(),
        (run / "review-key.json").read_bytes(),
    )


def test_a_changed_passage_set_is_refused_without_replace_and_gets_a_fresh_seed_with_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    run, _ = write_run(tmp_path)
    assert main(["--root", str(tmp_path), "review-page"]) == 0
    old_seed = json.loads((run / "review-key.json").read_text())["seed"]
    other_book = BOOK.replace(
        "Thank you all, again.", "Thank you all, again and again."
    )
    (run / "normalized.json").write_text(
        json.dumps(to_transcript(other_book, "k").to_dict())
    )
    (run / "diff-vs-baseline.json").write_text(json.dumps(make_diff(BASE, other_book)))
    old = (run / "review-key.json").read_bytes()
    assert main(["--root", str(tmp_path), "review-page"]) == 1
    assert (
        "different page" in capsys.readouterr().err
        and (run / "review-key.json").read_bytes() == old
    )
    assert main(["--root", str(tmp_path), "review-page", "--replace"]) == 0
    assert json.loads((run / "review-key.json").read_text())["seed"] != old_seed


def test_an_explicit_seed_is_stored_and_reproducible(tmp_path: Path) -> None:
    run, _ = write_run(tmp_path)
    assert main(["--root", str(tmp_path), "review-page", "--seed", "424242"]) == 0
    assert json.loads((run / "review-key.json").read_text())["seed"] == 424242


# --- tally wording about the baseline and spot terms ---


def test_tally_says_the_baseline_had_the_standing_key_terms_and_qualifies_the_spot_terms() -> (
    None
):
    out = review.format_tally(tally(answers([(1, "a", "")]), synthetic_key()))
    assert "no key terms" not in out
    assert "7 standing key terms" in out and "69-term board-book list" in out
    assert "16 of the 21 held-out spot terms" in out
    assert "12 as listed terms, 4 as surnames inside listed full names" in out


def test_the_page_module_and_cli_never_call_the_baseline_keyless() -> None:
    for path in (Path(review.__file__), Path(review.__file__).with_name("cli.py")):
        text = path.read_text(encoding="utf-8").lower()
        assert "(no key term" not in text and "no key terms)" not in text, path.name
    assert (
        "no key terms" not in Path(review.__file__).read_text(encoding="utf-8").lower()
    )


# --- tally never prints a traceback ---


def run_tally(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    answers_bytes: bytes,
    key: dict[str, object] | None = None,
) -> tuple[int, pytest.CaptureResult[str]]:
    key_path, ans_path = tmp_path / "k.json", tmp_path / "a.json"
    key_path.write_text(json.dumps(synthetic_key() if key is None else key))
    ans_path.write_bytes(answers_bytes)
    code = main(
        ["--root", str(tmp_path), "review-tally", str(ans_path), "--key", str(key_path)]
    )
    return code, capsys.readouterr()


def _one(**item: object) -> dict[str, object]:
    return answers([(1, "a", "")]) | {"answers": [item]}


HOSTILE = {
    "unhashable id": _one(id=["x"], verdict="a", note=""),
    "dict id": _one(id={"x": 1}, verdict="a"),
    "int id": _one(id=5, verdict="a"),
    "falsy verdict 0": _one(id="r00000001", verdict=0),
    "falsy verdict false": _one(id="r00000001", verdict=False),
    "list verdict": _one(id="r00000001", verdict=[]),
    "dict verdict": _one(id="r00000001", verdict={"a": 1}),
    "numeric note": _one(id="r00000001", verdict="a", note=5),
    "list note": _one(id="r00000001", verdict="a", note=["x"]),
    "extra item key": _one(id="r00000001", verdict="a", mapping="book"),
    "extra top key": answers([(1, "a", "")]) | {"seed": 5},
    "answers not a list": answers([(1, "a", "")]) | {"answers": {"id": 1}},
    "answers null": answers([(1, "a", "")]) | {"answers": None},
    "item not a dict": answers([(1, "a", "")]) | {"answers": ["r00000001"]},
    "id not in key": answers([(99, "a", "")]),
    "hash is a list": answers([(1, "a", "")]) | {"page_hash": ["h1"]},
    "format is a list": answers([(1, "a", "")]) | {"format": []},
    "unknown verdict": answers([(1, "BOOK", "")]),
    "top level list": [1, 2],
    "top level string": "x",
    "top level number": 5,
    "top level null": None,
}


@pytest.mark.parametrize("name", sorted(HOSTILE))
def test_review_tally_prints_a_short_error_and_exits_nonzero_on_hostile_answers(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], name: str
) -> None:
    code, out = run_tally(tmp_path, capsys, json.dumps(HOSTILE[name]).encode())
    assert code != 0 and "Traceback" not in out.err and out.out == ""
    assert out.err.startswith("review-tally:") and len(out.err) < 400


@pytest.mark.parametrize(
    "payload",
    [
        b"\xff\xfe\x00not utf8\x80",
        b"",
        b"{",
        b"[" * 100000,
        b"\x00" * 10,
        b'{"format": "asr-review-answers-v1", "answers": "\\ud800"}',
    ],
)
def test_review_tally_survives_garbage_and_non_utf8_files(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], payload: bytes
) -> None:
    code, out = run_tally(tmp_path, capsys, payload)
    assert (
        code != 0 and "Traceback" not in out.err and out.err.startswith("review-tally:")
    )


def test_review_tally_refuses_a_huge_answers_file_without_reading_it_all(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, out = run_tally(tmp_path, capsys, b" " * (review.MAX_JSON_BYTES + 1))
    assert code != 0 and "too large" in out.err


def _entry(**kw: object) -> dict[str, object]:
    return {
        "id": "r1",
        "group": GROUP_LISTED,
        "time": "t",
        "a": RUN_BOOK,
        "b": RUN_BASELINE,
    } | kw


@pytest.mark.parametrize(
    "mutate",
    [
        lambda k: k | {"passages": {"a": 1}},
        lambda k: k | {"passages": [1, 2]},
        lambda k: k | {"passages": [_entry(a="BOOK")]},
        lambda k: k | {"passages": [_entry(b=RUN_BOOK)]},
        lambda k: k | {"passages": [_entry(group="nonsense")]},
        lambda k: k | {"passages": [_entry(id=["r1"])]},
        lambda k: k | {"passages": [_entry(a=[RUN_BOOK])]},
        lambda k: k | {"passages": [_entry(b={"x": 1})]},
        lambda k: k | {"passages": [_entry(a=None)]},
        lambda k: k | {"passages": [_entry(a=RUN_BOOK, b=RUN_BOOK)]},
        lambda k: k | {"passages": [_entry(group=["listed_term"])]},
        lambda k: k | {"passages": [_entry(time=["t"])]},
        lambda k: k | {"passages": k["passages"] + [k["passages"][0]]},
        lambda k: k | {"runs": ["x"]},
        lambda k: k | {"page_hash": 5},
    ],
)
def test_review_tally_validates_the_key_file(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    mutate: Callable[[dict[str, object]], dict[str, object]],
) -> None:
    good = json.dumps(answers([(1, "a", "")])).encode()
    code, out = run_tally(tmp_path, capsys, good, key=mutate(synthetic_key()))
    assert (
        code != 0 and "Traceback" not in out.err and out.err.startswith("review-tally:")
    )


def test_review_tally_rejects_a_key_that_is_a_json_list_and_a_missing_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, out = run_tally(
        tmp_path, capsys, json.dumps(answers([(1, "a", "")])).encode(), key=[1]
    )
    assert code != 0 and "Traceback" not in out.err
    code = main(
        [
            "--root",
            str(tmp_path),
            "review-tally",
            str(tmp_path / "nope.json"),
            "--key",
            str(tmp_path / "nokey"),
        ]
    )
    assert code != 0 and "Traceback" not in capsys.readouterr().err


def test_review_page_does_not_traceback_on_a_key_file_that_is_a_json_list(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    run, _ = write_run(tmp_path)
    (run / "review-key.json").write_text("[1, 2]")
    assert main(["--root", str(tmp_path), "review-page"]) == 1
    err = capsys.readouterr().err
    assert "FAILED" in err and "Traceback" not in err


def test_control_characters_in_notes_never_reach_the_terminal(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    evil = "\x1b[31mred\x1b[0m \x1b]0;pwned\x07 bell\x07 \x9b31m c1\x85 nul\x00 del\x7f lone\ud800 bidi\u202e!"
    payload = json.dumps(answers([(1, "a", evil)])).encode()
    code, out = run_tally(tmp_path, capsys, payload)
    assert code == 0
    for ch in out.out:
        assert ch == "\n" or (ord(ch) >= 0x20 and not 0x7F <= ord(ch) <= 0x9F), hex(
            ord(ch)
        )
    assert "\u202e" not in out.out and "red" in out.out and "pwned" in out.out


def test_a_very_long_note_is_cut_in_the_printout(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, out = run_tally(
        tmp_path, capsys, json.dumps(answers([(1, "a", "x" * 100000)])).encode()
    )
    assert code == 0 and len(out.out) < 5000


def test_verdicts_and_key_values_are_checked_against_the_allowed_sets() -> None:
    key = synthetic_key()
    for bad in (0, False, [], {}, "A", "book", " a"):
        with pytest.raises(ReviewError):
            tally(
                answers([(1, "a", "")])
                | {"answers": [{"id": "r00000001", "verdict": bad}]},
                key,
            )
    key["passages"][0]["a"] = "BOOK"
    with pytest.raises(ReviewError, match="key"):
        tally(answers([(1, "a", "")]), key)


# --- markup and script ---


def test_version_groups_are_not_landmarks_and_the_script_builds_no_selector_from_stored_values() -> (
    None
):
    passages, _ = build()
    html = render_review_page(passages)
    assert '<section class="version"' not in html
    assert html.count('role="group"') == 2 * len(passages)
    assert all(
        f'aria-labelledby="{p.id}-a"' in html and f'aria-labelledby="{p.id}-b"' in html
        for p in passages
    )
    script = re.search(r"<script>(.*?)</script>", html, re.DOTALL).group(1)
    assert "[value=" not in script and "querySelector('input[type" not in script
    assert "Object.create(null)" in script  # lookup through a map
    assert (
        "Saved answers are kept in this browser" in html
        and "pages opened from your computer" in html
    )


# --- atomic writes ---


def test_a_crash_while_rendering_leaves_neither_file_nor_a_temporary_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    run, _ = write_run(tmp_path)
    before = {f.name for f in run.iterdir()}

    def boom(_passages: list[review.Passage]) -> Never:
        msg = "render crashed"
        raise RuntimeError(msg)

    monkeypatch.setattr(review, "render_review_page", boom)
    with pytest.raises(RuntimeError):
        review.write_review(run, run.parent / "deepgram-nova-3", [], seed=1)
    assert {f.name for f in run.iterdir()} == before


def test_a_crash_while_renaming_never_leaves_a_key_without_a_page(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    run, _ = write_run(tmp_path)
    before = {f.name for f in run.iterdir()}
    real_replace, calls = os.replace, []

    def flaky(src: str | os.PathLike[str], dst: str | os.PathLike[str]) -> None:
        calls.append(Path(dst).name)
        if len(calls) == 2:
            msg = "disk went away"
            raise OSError(msg)
        real_replace(src, dst)

    monkeypatch.setattr(review.os, "replace", flaky)
    with pytest.raises(OSError, match="disk went away"):
        review.write_review(run, run.parent / "deepgram-nova-3", [], seed=1)
    names = {f.name for f in run.iterdir()}
    assert calls == ["review.html", "review-key.json"], (
        "the page is renamed first and the key last"
    )
    assert "review-key.json" not in names, "no key for a page that may not exist"
    assert names - before == {"review.html"}, names - before


# --- bidi marks, file cap, umask, key privacy, folder sync and wording ---


def test_notes_lose_every_bidi_and_directional_mark() -> None:
    marks = [0x061C, 0x200E, 0x200F, *range(0x202A, 0x202F), *range(0x2066, 0x206A)]
    dirty = "ab" + "".join(chr(c) + "x" for c in marks) + "cd"
    cleaned = review.clean_text(dirty)
    assert not any(ord(ch) in marks for ch in cleaned), [
        hex(ord(ch)) for ch in cleaned if ord(ch) in marks
    ]
    assert cleaned.replace(" ", "") == "ab" + "x" * len(marks) + "cd"


def test_bidi_marks_in_a_note_never_reach_the_printout(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, out = run_tally(
        tmp_path,
        capsys,
        json.dumps(
            answers([(1, "a", "left\u200eright\u200f arabic\u061c end")])
        ).encode(),
    )
    assert code == 0
    assert (
        not any(ch in out.out for ch in ("\u200e", "\u200f", "\u061c"))
        and "left" in out.out
    )


def test_a_file_exactly_at_the_cap_is_read_and_one_byte_more_is_refused(
    tmp_path: Path,
) -> None:
    body = b'{"x": 1}'
    at_cap, over = tmp_path / "at.json", tmp_path / "over.json"
    at_cap.write_bytes(body + b" " * (review.MAX_JSON_BYTES - len(body)))
    over.write_bytes(body + b" " * (review.MAX_JSON_BYTES - len(body) + 1))
    assert review._read_json(at_cap, "answers") == {"x": 1}
    with pytest.raises(ReviewError, match="too large"):
        review._read_json(over, "answers")


def test_writing_never_changes_the_process_umask(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    run, _ = write_run(tmp_path)

    def forbidden(_mask: int) -> Never:
        msg = "os.umask is process-wide; the files must get their mode from os.open"
        raise AssertionError(msg)

    monkeypatch.setattr(os, "umask", forbidden)
    review.write_review(run, run.parent / "deepgram-nova-3", [], seed=1)
    assert (run / "review.html").exists() and (run / "review-key.json").exists()


def test_the_key_is_private_and_the_page_is_not(tmp_path: Path) -> None:
    run, _ = write_run(tmp_path)
    old = os.umask(0o022)
    try:
        review.write_review(run, run.parent / "deepgram-nova-3", [], seed=1)
    finally:
        os.umask(old)
    if os.name == "posix":
        # Windows has no POSIX modes; there the key inherits the permissions of its folder.
        assert (run / "review-key.json").stat().st_mode & 0o777 == 0o600, (
            "the key unblinds the review"
        )
        assert (run / "review.html").stat().st_mode & 0o777 == 0o644
    assert "review-key.json" in {f.name for f in run.iterdir()}
    assert not [f for f in run.iterdir() if f.name.endswith(".tmp")]


def test_the_folder_is_synced_after_the_last_rename(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    run, _ = write_run(tmp_path)
    events: list[str] = []
    real_replace, real_fsync = os.replace, os.fsync

    def replace(src: str | os.PathLike[str], dst: str | os.PathLike[str]) -> None:
        events.append("replace:" + Path(dst).name)
        real_replace(src, dst)

    def fsync(fd: int) -> None:
        events.append(
            "fsync:dir" if stat.S_ISDIR(os.fstat(fd).st_mode) else "fsync:file"
        )
        real_fsync(fd)

    monkeypatch.setattr(os, "replace", replace)
    monkeypatch.setattr(os, "fsync", fsync)
    review.write_review(run, run.parent / "deepgram-nova-3", [], seed=1)
    assert events.count("fsync:file") == 2
    assert events.index("replace:review.html") < events.index("replace:review-key.json")
    if os.name == "posix":
        assert (
            events[-1] == "fsync:dir"
            and events.index("replace:review-key.json") < len(events) - 1
        ), events
    else:
        # _sync_folder deliberately does nothing where a folder cannot be opened (Windows).
        assert "fsync:dir" not in events, events


def test_the_atomic_write_docstring_does_not_promise_a_refusal_it_does_not_make() -> (
    None
):
    doc = review._write_atomically.__doc__ or ""
    assert "refuses to rebuild over a stale key" not in doc and "--replace" not in doc
    assert "old key" in doc or "old page" in doc, (
        "the docstring must say what a crash between the renames leaves"
    )


def test_the_tally_counts_say_passage_once() -> None:
    key = synthetic_key()
    key["passages"] = key["passages"][:1]
    out = review.format_tally(tally(answers([(1, "a", "")]), key))
    assert "1 passages" not in out
    assert (
        "1 of 1 passage answered" in out and "Contains a listed term (1 passage)" in out
    )
    assert "Other change (0 passages)" in out and "All passages (1)" in out
    many = review.format_tally(tally(answers([(1, "a", "")]), synthetic_key()))
    assert (
        "1 of 6 passages answered" in many
        and "Contains a listed term (3 passages)" in many
    )


# --- the blind panel ---

BANNED_ON_THE_PAGE = (
    "key-term",
    "key term",
    "keyterm",
    "gives that version away",
    "give that version away",
    "baseline",
    "book",
    "boost",
    "newer",
    "69-term",
    "standing",
    "vocabulary",
)


class HiddenProbe(HTMLParser):
    """Records whether the text `needle` sits inside an element with the `hidden` attribute."""

    VOID: ClassVar[set[str]] = {"meta", "input", "br", "img", "link", "hr"}

    def __init__(self, needle: str) -> None:
        super().__init__()
        self.needle, self.stack, self.found, self.hidden_when_found = (
            needle,
            [],
            False,
            False,
        )

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag not in self.VOID:
            self.stack.append(
                any(
                    name == "hidden" or (name == "style" and "display" in (v or ""))
                    for name, v in attrs
                )
            )

    def handle_endtag(self, tag: str) -> None:
        if tag not in self.VOID and self.stack:
            self.stack.pop()

    def handle_data(self, data: str) -> None:
        if self.needle in " ".join(data.split()):
            self.found = True
            self.hidden_when_found = self.hidden_when_found or any(self.stack)


def test_the_blind_panel_has_the_setup_advice_and_a_generic_caution_only() -> None:
    passages, _ = build()
    html = render_review_page(passages)
    text = " ".join(" ".join(collect(html).text).split())
    for needed in (
        "separate, empty folder",
        "review-key.json",
        "away from the reviewer",
        "do not open other files from the results folder",
        "listening to the audio",
        "do not try to work out which version is which",
    ):
        assert needed in text, needed
    low = html.lower()
    for banned in BANNED_ON_THE_PAGE:
        assert banned not in low, banned
    # no description of HOW a version can be identified
    for hint in (
        "public agenda",
        "folder name",
        "comparison file",
        "from the list",
        "only one version",
    ):
        assert hint not in low, hint


def test_the_blind_panel_is_not_hidden_from_the_reviewer() -> None:
    passages, _ = build()
    html = render_review_page(passages)
    for needle in (
        "separate, empty folder",
        "do not try to work out which version is which",
    ):
        probe = HiddenProbe(needle)
        probe.feed(html)
        assert probe.found and not probe.hidden_when_found, needle
    css = re.search(r"<style>(.*?)</style>", html, re.DOTALL).group(1)
    assert not re.search(
        r"\.panel[^{]*\{[^}]*(display: none|visibility: hidden|clip)", css
    ), "a rule hides panels"


def _limits_diff(overrides: dict[int, dict[str, object]]) -> dict[str, object]:
    diff = make_diff(BASE, BOOK)
    for passage in diff["passages"]:
        passage.update(overrides.get(passage["id"], {}))
    return diff


def _limits_key() -> dict[str, object]:
    passages, key = build()
    return key_dict(passages, key)


def key_dict(
    passages: list[review.Passage], key: list[review.KeyEntry]
) -> dict[str, object]:
    return review.key_document(
        key,
        passages,
        SEED,
        {RUN_BASELINE: "deepgram-nova-3", RUN_BOOK: "deepgram-nova-3-book"},
    )


def test_the_organiser_limits_are_computed_from_the_data_not_written_in() -> None:
    text = limits_text(
        _limits_key(), make_diff(BASE, BOOK), ["Tim Kane", "SAIF", "Raneen Elmer"]
    )
    assert "2 of 2 passages" in text and "69-term" in text and "7 standing" in text
    assert "only in the 69-term run" in text
    listed = [p for p in make_diff(BASE, BOOK)["passages"] if p["involves_listed_term"]]
    assert len(listed) == 2
    moved = limits_text(
        _limits_key(),
        _limits_diff({listed[0]["id"]: {"terms": {"Tim Kane": ["baseline"]}}}),
        ["Tim Kane"],
    )
    assert "1 of 2 passages" in moved and "only in the 7-term run" in moved
    assert "2 of 2 passages" not in moved
    # both listed passages hold their term only in the baseline run's version: the sentence says 0 and 2
    swapped = limits_text(
        _limits_key(),
        _limits_diff({p["id"]: {"terms": {"Tim Kane": ["baseline"]}} for p in listed}),
        ["Tim Kane"],
    )
    assert "version in 0 and only in the 7-term run's in 2 (the rest: 0)" in swapped, (
        swapped
    )
    assert "version in 2 and only in the 7-term run's in 0 (the rest: 0)" in text, text
    mixed = limits_text(
        _limits_key(),
        _limits_diff({listed[0]["id"]: {"terms": {"Tim Kane": ["baseline", "book"]}}}),
        ["Tim Kane"],
    )
    assert "version in 1 and only in the 7-term run's in 0 (the rest: 1)" in mixed, (
        mixed
    )


def test_the_organiser_limits_cover_every_residual_path_and_say_it_is_not_an_accuracy_rate() -> (
    None
):
    text = limits_text(
        _limits_key(), make_diff(BASE, BOOK), ["Tim Kane", "SAIF", "Raneen"]
    )
    for needed in (
        "review-key.json",
        "diff-vs-baseline.json",
        "transcript.html",
        "normalized.json",
        "recorded in the repository history",
        "copy review.html",
        "empty folder",
        "agenda item",
        "spelling",
        "balanced",
        "browser",
        "not an accuracy rate",
        "bound what a blinded result can show",
        "no word at the marked point",
    ):
        assert needed in text, needed
    assert "%" not in text and "\u2014" not in text


def test_the_organiser_limits_count_the_other_group_and_run_styles_from_the_diff() -> (
    None
):
    diff = make_diff(BASE, BOOK)
    others = [p for p in diff["passages"] if not p["involves_listed_term"]]
    assert len(others) == 4  # Renee/Raneen, Cain/Kane, soon deleted, "again" inserted
    text = limits_text(_limits_key(), diff, ["Raneen Elmer"])
    assert "1 of 4 passages" in text, text  # only Raneen shares a word with the list
    both = limits_text(_limits_key(), diff, ["Raneen Elmer", "Tim Kane"])
    assert "2 of 4 passages" in both, both  # Kane is a word of "Tim Kane" too
    assert (
        "1 passage has no word at the marked point in the 7-term run and 1 in the 69-term run"
        in text
    ), text
    # the counts are per run: emptying one more baseline passage changes only the baseline figure
    more = _limits_diff({others[0]["id"]: {"baseline_text": " "}})
    skewed = limits_text(_limits_key(), more, ["Raneen"])
    assert (
        "2 passages have no word at the marked point in the 7-term run and 1 in the 69-term run"
        in skewed
    ), skewed


def test_the_organiser_limits_say_when_counts_cannot_be_computed() -> None:
    text = limits_text(_limits_key(), None, None)
    assert (
        "not computed" in text
        and "not an accuracy rate" in text
        and "review-key.json" in text
    )
    assert (
        limits_text(_limits_key(), {"passages": "garbage"}, None).count("not computed")
        >= 1
    )
    assert limits_text(_limits_key(), {"passages": [1, None, {"terms": 5}]}, []) != ""


def test_review_page_tells_the_organiser_to_copy_the_page_alone_and_prints_the_limits(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write_run(tmp_path)
    (tmp_path / "config" / "keyterms_book.txt").write_text("# terms\nTim Kane\nSAIF\n")
    assert main(["--root", str(tmp_path), "review-page", "--seed", "11"]) == 0
    out = capsys.readouterr().out
    head = out.split("Limits of this review")[
        0
    ]  # the organiser's setup message, apart from the limits list
    assert (
        "copy review.html" in head
        and "empty folder" in head
        and "review-key.json" in head
    )
    assert "reviewer" in head and "out of the reviewer's reach" in head
    assert (
        "copy review.html" in out and "empty folder" in out and "review-key.json" in out
    )
    assert (
        "reviewer" in out
        and "recorded in the repository history" in out
        and "not an accuracy rate" in out
    )
    assert "2 of 2 passages" in out and "69-term" in out


def test_review_tally_prints_the_limits_before_the_numbers(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    run, _ = write_run(tmp_path)
    (tmp_path / "config" / "keyterms_book.txt").write_text("Tim Kane\nSAIF\n")
    assert main(["--root", str(tmp_path), "review-page", "--seed", "11"]) == 0
    capsys.readouterr()
    key = json.loads((run / "review-key.json").read_text())
    good = {
        "format": review.ANSWERS_FORMAT,
        "page_hash": key["page_hash"],
        "answers": [
            {
                "id": key["passages"][0]["id"],
                "verdict": "a",
                "note": "",
                "answered_at": "t",
            }
        ],
    }
    (tmp_path / "good.json").write_text(json.dumps(good))
    assert (
        main(["--root", str(tmp_path), "review-tally", str(tmp_path / "good.json")])
        == 0
    )
    out = capsys.readouterr().out
    assert out.index("Limits of this review") < out.index("Review tally:")
    assert (
        "bound what a blinded result can show" in out and "not an accuracy rate" in out
    )
    assert "2 of 2 passages" in out
    assert "up to 1 of 4 passages" in out and "not computed" not in out, (
        out
    )  # the term list reached the tally
    # without the diff file next to the key the tally still works and says so
    (run / "diff-vs-baseline.json").unlink()
    assert (
        main(["--root", str(tmp_path), "review-tally", str(tmp_path / "good.json")])
        == 0
    )
    out = capsys.readouterr().out
    assert "not computed" in out and "Review tally:" in out


def _read_in_a_thread(path: Path, seconds: float = 5) -> dict[str, object]:
    box: dict = {}

    def work() -> None:
        try:
            box["value"] = review._read_json(path, "answers")
        except ReviewError as exc:
            box["error"] = str(exc)

    thread = threading.Thread(target=work, daemon=True)
    thread.start()
    thread.join(timeout=seconds)
    assert not thread.is_alive(), f"reading {path.name} hung"
    return box


def test_a_regular_file_is_read_and_a_pipe_with_no_writer_or_a_folder_is_refused_without_hanging(
    tmp_path: Path,
) -> None:
    good = tmp_path / "ok.json"
    good.write_text('{"x": 1}')
    assert _read_in_a_thread(good) == {"value": {"x": 1}}
    assert "not a regular file" in _read_in_a_thread(tmp_path)["error"]
    if hasattr(os, "mkfifo"):
        fifo = tmp_path / "answers.pipe"
        os.mkfifo(fifo)
        assert (
            "not a regular file" in _read_in_a_thread(fifo)["error"]
        )  # no writer: a blocking open would hang


def test_a_link_to_a_regular_file_is_read(tmp_path: Path) -> None:
    good = tmp_path / "ok.json"
    good.write_text('{"x": 1}')
    link = tmp_path / "link.json"
    try:
        link.symlink_to(good)
    except (OSError, NotImplementedError):
        pytest.skip("this OS or account may not create symlinks")
    assert _read_in_a_thread(link) == {"value": {"x": 1}}, (
        "a link to a regular file is fine"
    )


def test_review_tally_exits_with_a_short_error_on_a_pipe_a_device_and_a_folder(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    key_path = tmp_path / "k.json"
    key_path.write_text(json.dumps(synthetic_key()))
    targets = [tmp_path]
    if hasattr(os, "mkfifo"):
        os.mkfifo(tmp_path / "p")
        targets.append(tmp_path / "p")
    if Path("/dev/zero").exists():
        targets.append(Path("/dev/zero"))
    for target in targets:
        done: dict = {}
        thread = threading.Thread(
            target=lambda t=target, done=done: done.setdefault(
                "code",
                main(
                    [
                        "--root",
                        str(tmp_path),
                        "review-tally",
                        str(t),
                        "--key",
                        str(key_path),
                    ]
                ),
            ),
            daemon=True,
        )
        thread.start()
        thread.join(timeout=5)
        assert not thread.is_alive(), f"review-tally hung on {target}"
        err = capsys.readouterr().err
        assert (
            done["code"] == 1
            and err.startswith("review-tally:")
            and "Traceback" not in err
            and len(err) < 300
        )


def test_the_reader_never_asks_for_more_than_the_cap_plus_one_byte(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "a.json"
    path.write_text('{"x": 1}')
    sizes: list = []
    real_fdopen = os.fdopen

    class Spy:
        def __init__(self, handle: IO[bytes]) -> None:
            self.handle = handle

        def __enter__(self) -> Spy:
            return self

        def __exit__(self, *exc: object) -> None:
            self.handle.close()

        def read(self, size: int = -1) -> bytes:
            sizes.append(size)
            return self.handle.read(size)

    monkeypatch.setattr(review.os, "fdopen", lambda *a, **k: Spy(real_fdopen(*a, **k)))
    assert review._read_json(path, "answers") == {"x": 1}
    assert sizes and all(
        isinstance(n, int) and 0 < n <= review.MAX_JSON_BYTES + 1 for n in sizes
    ), sizes


def test_a_temporary_name_that_already_exists_is_never_reused_or_followed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    run, _ = write_run(tmp_path)
    victim = tmp_path / "victim.txt"
    victim.write_text("precious")
    names = iter(
        ["aaaaaaaaaaaa", "aaaaaaaaaaaa", "bbbbbbbbbbbb", "cccccccccccc", "dddddddddddd"]
    )
    monkeypatch.setattr(review.secrets, "token_hex", lambda _n: next(names))
    try:
        (run / ".review.html.aaaaaaaaaaaa.tmp").symlink_to(
            victim
        )  # a planted link at the first name
    except (OSError, NotImplementedError):
        pytest.skip("this OS or account may not create symlinks")
    review.write_review(run, run.parent / "deepgram-nova-3", [], seed=1)
    assert victim.read_text() == "precious", (
        "an existing temporary name was written through"
    )
    assert (run / "review.html").read_text().startswith("<!DOCTYPE html>")
