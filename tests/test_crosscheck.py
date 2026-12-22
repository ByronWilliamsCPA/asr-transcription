"""Tests for the two-transcript cross-check. All transcripts here are small synthetic sentences."""

from __future__ import annotations

import itertools
import json
import math
from typing import TYPE_CHECKING

import pytest

from asr_transcription import crosscheck as cc
from asr_transcription.cli import main
from asr_transcription.crosscheck import Word

if TYPE_CHECKING:
    from collections.abc import Iterable
    from pathlib import Path


def words(
    text: str,
    conf: float | list[float] = 1.0,
    start: float = 0.0,
    step: float = 1.0,
    speaker: str = "s0",
) -> list[Word]:
    """Words of `text`, one per `step` seconds; `conf` is one value or a list per word."""
    items = text.split()
    confs = conf if isinstance(conf, list) else [conf] * len(items)
    return [
        Word(t, start + i * step, start + i * step + step * 0.8, c, speaker)
        for i, (t, c) in enumerate(zip(items, confs, strict=True))
    ]


def texts(tokens: Iterable[cc.Token]) -> list[str]:
    return [t.text for t in tokens]


# ---------------------------------------------------------------- normalisation


def test_case_punctuation_and_hyphens_are_formatting() -> None:
    tokens = cc.normalize_words(words("Long-Term, Plans: (Yes)."))
    assert texts(tokens) == ["long", "term", "plans", "yes"]


def test_contractions_expand_and_possessives_keep_the_noun() -> None:
    assert texts(cc.normalize_words(words("Don't it's we're can't MIRK's"))) == [
        "do",
        "not",
        "it",
        "is",
        "we",
        "are",
        "can",
        "not",
        "mirks",
    ]


def test_percent_and_dollar_signs() -> None:
    assert texts(cc.normalize_words(words("7.5% of $50"))) == [
        "7.5",
        "percent",
        "of",
        "50",
    ]


def test_number_words_and_digits_agree() -> None:
    spoken = cc.normalize_words(words("four point seven billion dollars"))
    written = cc.normalize_words(words("$4.7 billion"))
    assert texts(spoken) == texts(written) == ["4700000000"]
    assert texts(cc.normalize_words(words("twenty five"))) == ["25"]
    assert texts(cc.normalize_words(words("one hundred and twenty"))) == ["120"]
    assert texts(cc.normalize_words(words("$4,700,000,000"))) == ["4700000000"]


def test_year_pairs_and_ordinals() -> None:
    assert texts(cc.normalize_words(words("twenty twenty-four"))) == ["2024"]
    assert texts(cc.normalize_words(words("nineteen ninety five"))) == ["1995"]
    assert texts(cc.normalize_words(words("twenty first"))) == ["21st"]
    assert texts(cc.normalize_words(words("21st"))) == ["21st"]
    assert texts(cc.normalize_words(words("21"))) == ["21"]


def test_roman_numerals_match_their_words() -> None:
    assert texts(cc.normalize_words(words("Fund VI"))) == texts(
        cc.normalize_words(words("fund six"))
    )


def test_fillers_are_dropped_and_counted() -> None:
    stats = cc.NormStats()
    tokens = cc.normalize_words(words("so um we uh agree Mm-hmm"), stats)
    assert texts(tokens) == ["so", "we", "agree"]
    assert stats.fillers == 4


def test_merged_number_token_spans_its_words_and_takes_the_lowest_confidence() -> None:
    tokens = cc.normalize_words(
        words("about twenty five percent", conf=[1.0, 0.9, 0.7, 1.0])
    )
    number = tokens[1]
    assert number.text == "25" and number.confidence == 0.7
    assert (number.first, number.last) == (1, 2)
    assert number.start == 1.0 and number.end == pytest.approx(2.8)


def test_capitalised_mid_sentence_word_is_flagged_but_sentence_start_is_not() -> None:
    tokens = cc.normalize_words(words("Thanks. Then Orla spoke to I think MIRK"))
    flags = {t.text: t.capitalised for t in tokens}
    assert flags["orla"] and flags["mirk"]
    assert not flags["thanks"] and not flags["then"] and not flags["i"]


def test_money_and_percent_flags() -> None:
    tokens = cc.normalize_words(words("raise $5 and 7 percent then 3 dollars"))
    by_text = {t.text: t for t in tokens}
    assert by_text["5"].money and not by_text["5"].percent
    assert by_text["7"].percent and not by_text["7"].money
    assert by_text["3"].money


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("$1.5B", ["1500000000"]),
        ("$2.5M", ["2500000"]),
        ("10K", ["10000"]),
        ("5bn", ["5000000000"]),
        ("401k", ["401", "k"]),
        ("5m", ["5", "m"]),
        ("1.5m", ["1.5", "m"]),
        ("$5m", ["5000000"]),
        ("401(k)", ["401", "k"]),
        ("1990s", ["1990s"]),
        ("mid-20s", ["mid", "20s"]),
        ("3.5%", ["3.5", "percent"]),
        ("1,000", ["1000"]),
        ("1,000,000", ["1000000"]),
        ("10km", ["10", "km"]),
        ("21st", ["21st"]),
    ],
)
def test_written_numbers_tokenise_without_splitting_digits(
    text: str, expected: list[str]
) -> None:
    assert texts(cc.normalize_words(words(text))) == expected


def test_written_magnitudes_agree_with_their_spoken_forms() -> None:
    assert texts(cc.normalize_words(words("$1.5B"))) == texts(
        cc.normalize_words(words("one point five billion dollars"))
    )
    assert texts(cc.normalize_words(words("$1.5B"))) == texts(
        cc.normalize_words(words("$1.5 billion"))
    )
    assert texts(cc.normalize_words(words("10K"))) == texts(
        cc.normalize_words(words("ten thousand"))
    )
    assert cc.normalize_words(words("$1.5B"))[0].money


def test_spoken_decades_equal_their_written_form() -> None:
    pos = aligned("in the twenties and the Eighties", "in the 20s and the 80s")
    assert all(p.kind == "match" for p in pos)
    assert [cc.classify(p).agree for p in pos] == [True] * len(pos)


def test_decade_and_ordinal_disagreements_are_number_class() -> None:
    pos = aligned("in the 1990s we met", "in the 1980s we met")
    assert [cc.classify(p).kind for p in pos if p.kind == "sub"] == ["number"]
    pos = aligned("the 21st fund", "the 22nd fund")
    assert [cc.classify(p).kind for p in pos if p.kind == "sub"] == ["number"]


# ---------------------------------------------------------------- alignment and classes


def aligned(
    a_text: str,
    b_text: str,
    ca: float | list[float] = 1.0,
    cb: float | list[float] = 1.0,
) -> list[cc.Position]:
    a = cc.normalize_words(words(a_text, ca))
    b = cc.normalize_words(words(b_text, cb))
    return cc.align(a, b)


def test_identical_transcripts_all_match() -> None:
    positions = aligned("the board met today", "The board met today.")
    assert [p.kind for p in positions] == ["match"] * 4
    assert all(cc.classify(p).agree for p in positions)


def test_substitution_is_paired_on_similar_words() -> None:
    positions = aligned("ask dana brevoort now", "ask dana brevort now")
    kinds = [p.kind for p in positions]
    assert kinds == ["match", "match", "sub", "match"]
    sub = positions[2]
    assert sub.a[0].text == "brevoort" and sub.b[0].text == "brevort"


def test_insert_and_delete_positions_keep_one_side_empty() -> None:
    positions = aligned("we met right right today", "we met right today")
    only = [p for p in positions if p.kind != "match"]
    assert len(only) == 1 and only[0].kind == "a_only" and only[0].b == ()
    assert cc.classify(only[0]).kind == "insertion_deletion"
    assert cc.classify(only[0]).detail == "repeat"


def test_compound_words_group_into_one_formatting_match() -> None:
    positions = aligned("a non core fund", "a noncore fund")
    assert [p.kind for p in positions] == ["match", "match", "match"]
    group = positions[1]
    assert len(group.a) == 2 and len(group.b) == 1
    assert cc.classify(group).detail == "formatting"


def test_formatting_only_differences_agree_and_are_labelled() -> None:
    positions = aligned("Twenty five percent of it", "25% of it")
    cls = [cc.classify(p) for p in positions]
    assert all(c.agree for c in cls)
    assert cls[0].detail == "formatting"
    assert cls[-1].detail == "identical"
    assert cc.classify(aligned("Yes.", "yes")[0]).detail == "case_punct"


def test_disagreement_kinds() -> None:
    number = cc.classify(aligned("about 40 million", "about 14 million")[1])
    assert not number.agree and number.kind == "number"
    name = cc.classify(
        aligned("then Treasurer Pellam said", "then Treasurer pelham said")[2]
    )
    assert name.kind == "proper_name"
    plain = cc.classify(aligned("we like the plan", "we like the plant")[3])
    assert plain.kind == "word_substitution"


def test_position_timing_is_the_union_and_confidence_is_per_side() -> None:
    a = cc.normalize_words(words("we agree", [1.0, 0.8], start=0.0))
    b = cc.normalize_words(words("we agree", [0.95, 1.0], start=0.5))
    positions = cc.align(a, b)
    p = positions[1]
    assert p.start == 1.0 and p.end == pytest.approx(
        2.3
    )  # A says 1.0 to 1.8, B says 1.5 to 2.3
    assert p.conf_a == 0.8 and p.conf_b == 1.0


def test_disagreement_pairs_counts_the_normalised_pairs() -> None:
    positions = aligned("murk murk plan", "mirk murk plans")
    pairs = cc.disagreement_pairs(positions)
    assert pairs[("murk", "mirk")] == 1
    assert pairs[("plan", "plans")] == 1


def test_substitution_is_not_paired_across_a_long_time_gap() -> None:
    near = cc.align(
        cc.normalize_words([Word("gamma", 2.0, 2.5, 1.0)]),
        cc.normalize_words([Word("gammb", 3.0, 3.5, 1.0)]),
    )
    assert [p.kind for p in near] == ["sub"]
    far = cc.align(
        cc.normalize_words([Word("gamma", 2.0, 2.5, 1.0)]),
        cc.normalize_words([Word("gammb", 42.0, 42.5, 1.0)]),
    )
    assert sorted(p.kind for p in far) == ["a_only", "b_only"]
    assert all(p.end - p.start < 1.0 for p in far)


def test_repeat_mark_reads_the_first_token_of_the_next_compound_position() -> None:
    x, y = cc.normalize_words(words("xx yy"))
    a_only = cc.Position((x,), (), "a_only")
    compound = cc.Position((x, y), (y,), "sub")
    marked = cc.mark_repeats([a_only, compound])
    assert marked[0].repeat is True


# ---------------------------------------------------------------- windows and surfaces


def test_window_adds_three_words_each_side_and_clamps_at_the_ends() -> None:
    spans = [(float(i), float(i) + 0.5) for i in range(20)]
    assert cc.review_windows(spans, [10]) == [(7.0, 13.5)]
    assert cc.review_windows(spans, [0]) == [(0.0, 3.5)]
    assert cc.review_windows(spans, [19]) == [(16.0, 19.5)]


def test_windows_merge_when_gap_is_at_most_two_seconds() -> None:
    spans = [(float(i), float(i) + 0.5) for i in range(60)]
    near = cc.review_windows(spans, [10, 18])  # 7..13.5 and 15..21.5: gap 1.5
    assert near == [(7.0, 21.5)]
    far = cc.review_windows(spans, [10, 20])  # 7..13.5 and 17..23.5: gap 3.5
    assert far == [(7.0, 13.5), (17.0, 23.5)]
    longer = [(float(i), float(i) + 1.0) for i in range(60)]
    assert cc.review_windows(longer, [10, 19]) == [
        (7.0, 23.0)
    ]  # 7..14 and 16..23: gap exactly 2.0 merges
    assert cc.review_windows(longer, [10, 20]) == [(7.0, 14.0), (17.0, 24.0)]


def test_surface_numbers() -> None:
    spans = [(float(i), float(i) + 0.5) for i in range(60)]
    s = cc.surface(spans, [10, 40], total_seconds=100.0)
    assert s.windows == 2 and s.covered_seconds == pytest.approx(13.0)
    assert s.percent == pytest.approx(13.0) and s.listen_minutes == pytest.approx(
        13.0 / 1.5 / 60
    )
    assert cc.surface(spans, [], 100.0).windows == 0


def test_surface_with_no_duration_reports_zero_percent_instead_of_crashing() -> None:
    s = cc.surface([(0.0, 1.0)], [0], total_seconds=0.0)
    assert s.windows == 1 and s.percent == 0.0


# ---------------------------------------------------------------- 2x2 and policies


def build_positions() -> list[cc.Position]:
    # position 0 agree+high, 1 agree+low, 2 disagree+high, 3 disagree+low (single-sided counts as disagree)
    a = cc.normalize_words(words("one two three four", [1.0, 0.5, 1.0, 0.5], step=10.0))
    b = cc.normalize_words(words("one two thre fur", [1.0, 1.0, 1.0, 1.0], step=10.0))
    return cc.align(a, b)


def test_cells_at_a_cutoff() -> None:
    positions = build_positions()
    assert [p.kind for p in positions] == ["match", "match", "sub", "sub"]
    cells = cc.cell_counts(positions, 0.9, 0.9)
    assert cells == {
        "agree_high": 1,
        "agree_low": 1,
        "disagree_high": 1,
        "disagree_low": 1,
    }


def test_single_sided_position_is_high_only_if_its_present_side_is() -> None:
    a = cc.normalize_words(words("we met right right", [1.0, 1.0, 1.0, 0.6]))
    b = cc.normalize_words(words("we met right", [1.0, 1.0, 1.0]))
    positions = cc.align(a, b)
    assert positions[-1].kind == "a_only"
    assert not cc.is_high(positions[-1], 0.9, 0.9)
    assert cc.is_high(positions[-1], 0.5, 0.9)


def test_confidence_exactly_at_the_cutoff_is_high_and_just_below_is_low() -> None:
    a = cc.normalize_words(words("we met right", [1.0, 0.9, 0.99]))
    b = cc.normalize_words(words("we met right", [1.0, 0.9, 0.99]))
    positions = cc.align(a, b)
    assert [cc.is_high(p, 0.9, 0.9) for p in positions] == [True, True, True]
    assert [cc.is_high(p, 0.99, 0.99) for p in positions] == [True, False, True]
    assert [cc.is_high(p, 1.0, 1.0) for p in positions] == [True, False, False]
    assert (
        cc.is_high(positions[1], 0.9, 0.9000001) is False
    )  # one side at the cutoff is not enough for the other


def test_policy_flag_sets() -> None:
    positions = build_positions()
    flags = cc.policy_flags(positions, 0.9, 0.9)
    assert flags["P1"] == [1, 2, 3]
    assert flags["P2"] == [3]
    assert flags["P2+disagree_high"] == [2, 3]
    assert flags["P2+agree_low"] == [1, 3]
    assert flags["P3"] == [2, 3]
    assert flags["P4"] == [1, 3]
    assert flags["P5"] == [1, 3]  # only vendor A is below 0.9 at positions 1 and 3


def test_p5_is_xor_of_the_two_confidence_flag_sets() -> None:
    a = cc.normalize_words(words("one two", [0.5, 0.5]))
    b = cc.normalize_words(words("one two", [0.5, 1.0]))
    flags = cc.policy_flags(cc.align(a, b), 0.9, 0.9)
    assert flags["P4"] == [0, 1]
    assert flags["P5"] == [1]


def test_matched_cutoff_flags_the_same_number_of_words() -> None:
    a = [0.2, 0.5, 0.9, 1.0, 1.0, 1.0]
    b = [0.1, 0.3, 0.4, 0.6, 0.8, 1.0]
    cutoff = cc.matched_cutoff(a, 0.9, b)  # a has 2 words below 0.9
    assert sum(1 for c in b if c < cutoff) == 2


def test_matched_cutoff_with_ties_takes_the_closest_count_and_the_smaller_cutoff() -> (
    None
):
    a = [0.2, 0.5, 1.0]  # 2 words below 0.9
    tied = [0.5, 0.5, 0.5, 0.7, 1.0, 1.0]  # below 0.7: 3; below 0.5: 0; below 1.0: 4
    cutoff = cc.matched_cutoff(a, 0.9, tied)
    assert cutoff == 0.7 and sum(1 for c in tied if c < cutoff) == 3
    even = [0.5, 0.5, 0.9, 0.9, 1.0]  # below 0.9: 2 exactly; below 1.0: 4; below 0.5: 0
    assert cc.matched_cutoff(a, 0.9, even) == 0.9
    flat = [
        1.0,
        1.0,
        1.0,
    ]  # nothing can be flagged below a tie at the top; best is 0 flagged
    assert cc.matched_cutoff(a, 0.9, flat) == 1.0


def test_matched_cutoff_when_nothing_is_flagged_and_when_b_is_empty() -> None:
    assert (
        sum(
            1
            for c in [0.4, 0.4, 0.9]
            if c < cc.matched_cutoff([1.0, 1.0], 0.9, [0.4, 0.4, 0.9])
        )
        == 0
    )
    assert (
        cc.matched_cutoff([0.1, 0.2], 0.9, []) == 0.9
    )  # no B words: fall back to A's own cutoff


def one_sided_case() -> list[cc.Position]:
    a = cc.normalize_words(words("we like the plan and the board right right"))
    b = cc.normalize_words(words("we like the plant board right"))
    return cc.align(a, b)


def test_disagree_high_splits_into_substitutions_and_one_sided_positions() -> None:
    positions = one_sided_case()
    assert sorted(p.kind for p in positions if p.kind != "match") == [
        "a_only",
        "a_only",
        "a_only",
        "sub",
    ]
    split = cc.cell_split(positions, 0.9, 0.9)
    assert split["disagree_high"] == {
        "substitution": 1,
        "one_sided": 3,
        "one_sided_repeat": 1,
    }
    assert split["disagree_low"] == {
        "substitution": 0,
        "one_sided": 0,
        "one_sided_repeat": 0,
    }
    cells = cc.cell_counts(positions, 0.9, 0.9)
    assert cells["disagree_high"] == 4  # the split sums to the cell it came from


def test_p2b_treats_a_one_sided_position_as_low_confidence() -> None:
    positions = one_sided_case()
    flags = cc.policy_flags(positions, 0.9, 0.9)
    one_sided = [i for i, p in enumerate(positions) if p.kind in ("a_only", "b_only")]
    assert (
        flags["P2"] == []
    )  # every word is at confidence 1.0, so the literal rule flags nothing
    assert flags["P2b"] == one_sided
    assert flags["P3"] == sorted(
        [*one_sided, next(i for i, p in enumerate(positions) if p.kind == "sub")]
    )


def test_p2b_adds_to_p2_without_changing_p1_to_p5() -> None:
    positions = build_positions()  # no one-sided positions
    flags = cc.policy_flags(positions, 0.9, 0.9)
    assert flags["P2b"] == flags["P2"] == [3]
    assert (
        flags["P1"] == [1, 2, 3]
        and flags["P3"] == [2, 3]
        and flags["P4"] == [1, 3]
        and flags["P5"] == [1, 3]
    )


def test_single_vendor_surface_matches_the_earlier_method() -> None:
    ws = words(
        "a b c d e f g h i j k l", [1, 1, 1, 0.5, 1, 1, 1, 1, 1, 1, 0.4, 1], step=1.0
    )
    spans = [(w.start, w.end) for w in ws]
    flagged = [i for i, w in enumerate(ws) if w.confidence < 0.9]
    s = cc.surface(spans, flagged, 12.0)
    assert s.windows == 1  # 0..6.8 and 8..11.8 are 1.2 s apart, so they merge
    assert s.covered_seconds == pytest.approx(11.8)


# ---------------------------------------------------------------- term search


def test_phonetic_key_groups_sound_alikes() -> None:
    assert cc.phonetic_key("murk") == cc.phonetic_key("mirk")
    assert (
        cc.phonetic_key("lane") == cc.phonetic_key("lain") == cc.phonetic_key("laine")
    )
    assert cc.phonetic_key("brevoort") == cc.phonetic_key("brevort")
    assert cc.phonetic_key("mcdorrin") == cc.phonetic_key("macdorrin")
    assert cc.phonetic_key("mirk") != cc.phonetic_key("plan")


def test_find_term_exact_variant_and_count() -> None:
    ws = words("the MIRK review and the murk plan then mirk again")
    tokens = cc.normalize_words(ws)
    hits = cc.find_term(tokens, "MIRK")
    assert [(h.kind, h.text) for h in hits] == [
        ("exact", "mirk"),
        ("variant", "murk"),
        ("exact", "mirk"),
    ]
    assert hits[1].method in {"phonetic", "fuzzy+phonetic", "fuzzy"}


def test_find_term_multiword_and_spacing_variants() -> None:
    tokens = cc.normalize_words(
        words("with Dana Brevort and Fernwickhale and Fernwick-Hale")
    )
    wick = cc.find_term(tokens, "Dana Brevoort")
    assert [(h.kind, h.text) for h in wick] == [("variant", "dana brevort")]
    body = cc.find_term(tokens, "Fernwick-Hale")
    assert [h.kind for h in body] == ["exact", "exact"]


def test_find_term_ignores_function_words_and_unrelated_words() -> None:
    tokens = cc.normalize_words(words("we are on the plan today"))
    assert cc.find_term(tokens, "Zaon") == []
    assert cc.find_term(tokens, "MIRK") == []


def test_find_term_does_not_match_common_neighbours_of_a_name_or_phrase() -> None:
    tokens = cc.normalize_words(
        words("a kind word and an opportunity to forward the note to Hollard")
    )
    assert cc.find_term(tokens, "Fennedy") == []
    assert cc.find_term(tokens, "Opportunity Fund") == []
    hollard = cc.find_term(tokens, "Hollard")
    assert [(h.kind, h.text) for h in hollard] == [("exact", "hollard")]


def test_find_term_pairs_each_word_of_a_multiword_term() -> None:
    tokens = cc.normalize_words(words("said Tim Lain spoke and then Tim and Lane left"))
    hits = cc.find_term(tokens, "Tim Lane")
    assert [(h.kind, h.text) for h in hits] == [("variant", "tim lain")]


def test_find_term_results_are_cached_per_index() -> None:
    index = cc.TokenIndex(cc.normalize_words(words("the MIRK and murk plan")))
    assert cc.find_term(index, "MIRK") is cc.find_term(index, "MIRK")


def test_load_term_groups_reads_group_headers(tmp_path: Path) -> None:
    f = tmp_path / "terms.txt"
    f.write_text("# comment\n## people\nVeda Orrin\n\n## acronyms\nMIRK\n")
    g = tmp_path / "other.txt"
    g.write_text("MIRK\nasset allocation\n")
    groups = cc.load_term_groups([f, g])
    assert groups == {
        "Veda Orrin": "people",
        "MIRK": "acronyms",
        "asset allocation": "g",
    }


def variants(text: str, term: str) -> list[tuple[str, str]]:
    return [
        (h.kind, h.text) for h in cc.find_term(cc.normalize_words(words(text)), term)
    ]


def test_short_term_does_not_match_unrelated_words_with_the_same_consonants() -> None:
    assert variants("a deen din den and dain here", "Dane") == [("variant", "dain")]


def test_sound_alike_spelling_with_a_different_first_letter_still_matches() -> None:
    assert variants("said kain now", "Cane") == [("variant", "kain")]


def test_split_match_may_not_end_on_a_connecting_word() -> None:
    assert variants("said fen and now", "Fennedy") == []
    assert variants("then mo kit now", "Moketa") == [("variant", "mo kit")]


def test_plural_stem_is_compared_for_short_terms() -> None:
    assert variants("the ones here", "Aon") == [("variant", "ones")]
    assert variants("a pure pro pre peer view", "PERS") == [
        ("variant", "pro"),
        ("variant", "pre"),
        ("variant", "peer"),
    ]


def test_an_unstemmed_spoken_plural_is_kept_for_a_short_acronym() -> None:
    # PERS stems to "per", so purrs (stem "purr") alone falls under 0.6; the spoken pair is scored too.
    assert variants("the purrs and pairs here", "PERS") == [
        ("variant", "purrs"),
        ("variant", "pairs"),
    ]


def test_a_dropped_letter_for_a_long_lone_term_is_found_without_admitting_english_words() -> (
    None
):
    """opeb has OPERF's first three letters, is one letter shorter and has the same consonant sound classes."""
    for word in ("opeb", "opef", "opers", "operfs"):
        assert variants(f"said {word} then", "OPERF") == [("variant", word)], word
    for word in ("open", "operate", "opens", "ope"):
        assert variants(f"said {word} then", "OPERF") == [], word
    assert variants("a larger share however", "Larrieu") == []
    assert variants("however it goes", "Howard") == []
    assert variants("a truly opeb review", "OPERF") == [("variant", "opeb")]


def test_the_prefix_rule_is_for_lone_terms_of_five_letters_or_more() -> None:
    assert variants("said pre now", "PERS") == [
        ("variant", "pre")
    ]  # unchanged: reached by the phonetic route
    assert (
        variants("said perk now", "PERS") == []
    )  # same prefix, length and sound classes, but 4 letters
    assert (
        variants("said opeb review", "OPERF Review") == []
    )  # a multi-word term is not matched on one word


@pytest.mark.parametrize(
    ("text", "term"),
    [
        ("our union SEIU local", "Aon"),
        ("the size of fixed income", "SAIF"),
        ("the pure universe and pure practices", "PERS"),
        ("try to make it better and make the same choices", "Meketa"),
    ],
)
def test_ordinary_english_dropped_in_the_tightening_stays_dropped(
    text: str, term: str
) -> None:
    assert variants(text, term) == []


def test_ones_and_peer_remain_candidates_for_short_acronyms() -> None:
    assert variants("new ones and a peer", "Aon") == [("variant", "ones")]
    assert variants("a peer universe", "PERS") == [("variant", "peer")]


# ---------------------------------------------------------------- term events


def term_case(
    a_text: str,
    b_text: str,
    ca: float | list[float] = 1.0,
    cb: float | list[float] = 1.0,
) -> tuple[list[cc.Position], list[cc.TermEvent]]:
    a = cc.normalize_words(words(a_text, ca))
    b = cc.normalize_words(words(b_text, cb))
    positions = cc.align(a, b)
    events = cc.term_events(positions, a, b, ["MIRK"])
    return positions, events


def test_event_one_vendor_exact_other_different() -> None:
    _, events = term_case("now the MIRK review", "now the murk review")
    assert len(events) == 1
    e = events[0]
    assert (e.term, e.outcome, e.a_render, e.b_render) == (
        "MIRK",
        "one_exact",
        "mirk",
        "murk",
    )
    assert e.exact_side == "a"


def test_event_both_wrong_the_same_way_and_both_wrong_differently() -> None:
    _, same = term_case("the murk review", "the murk review")
    assert [e.outcome for e in same] == ["both_same_nonterm"]
    _, diff = term_case("the murk review", "the mirks review")
    assert [e.outcome for e in diff] == ["both_different"]
    _, ok = term_case("the MIRK review", "the mirk review")
    assert [e.outcome for e in ok] == ["both_exact"]


def test_event_cell_and_policy_coverage() -> None:
    positions, events = term_case("the murk review", "the murk review", 0.99, 0.99)
    e = events[0]
    assert cc.event_cell(positions, e, 0.9, 0.9) == "agree_high"
    flags = cc.policy_flags(positions, 0.9, 0.9)
    assert not cc.event_in_flagged(e, flags["P1"])
    positions, events = term_case("the MIRK review", "the murk review")
    flags = cc.policy_flags(positions, 0.9, 0.9)
    assert cc.event_cell(positions, events[0], 0.9, 0.9) == "disagree_high"
    assert cc.event_in_flagged(events[0], flags["P1"])
    assert cc.event_in_flagged(events[0], flags["P3"])
    assert not cc.event_in_flagged(events[0], flags["P2"])


def test_term_watch_flags_near_variants_and_twins_not_exact_terms() -> None:
    a = cc.normalize_words(words("the MIRK review murk plan"))
    b = cc.normalize_words(words("the MIRK review murk plan"))
    positions = cc.align(a, b)
    watched = cc.term_watch_positions(positions, a, b, ["MIRK"], twins={"plan": "x"})
    assert watched == [3, 4]


def test_term_watch_keeps_matcher_variants_apart_from_in_sample_twins() -> None:
    a = cc.normalize_words(words("the MIRK review murk plan centre"))
    b = cc.normalize_words(words("the MIRK review murk plan centre"))
    positions = cc.align(a, b)
    watch = cc.term_watch(
        positions, a, b, ["MIRK"], twins={"plan": "x", "centre": "y", "murk": "MIRK"}
    )
    assert watch.variants == [3]  # the variant search finds "murk" on its own
    assert watch.twins == [3, 4, 5]  # the twin list names murk, plan and centre
    assert watch.union == [3, 4, 5]
    only = cc.term_watch(positions, a, b, ["MIRK"], twins={})
    assert only.variants == [3] and only.twins == [] and only.union == [3]


# ---------------------------------------------------------------- loaders


def test_loaders(tmp_path: Path) -> None:
    dg = {
        "results": {
            "channels": [
                {
                    "alternatives": [
                        {
                            "words": [
                                {
                                    "word": "hello",
                                    "punctuated_word": "Hello,",
                                    "start": 1.0,
                                    "end": 1.5,
                                    "confidence": 0.9,
                                    "speaker": 2,
                                },
                                {
                                    "word": "",
                                    "punctuated_word": "",
                                    "start": 2.0,
                                    "end": 2.1,
                                    "confidence": 1.0,
                                    "speaker": 2,
                                },
                            ]
                        }
                    ]
                }
            ]
        }
    }
    got = cc.load_deepgram_words(dg)
    assert got == [Word("Hello,", 1.0, 1.5, 0.9, "2")]

    el = {
        "words": [
            {
                "text": "Hi",
                "start": 0.0,
                "end": 0.2,
                "type": "word",
                "speaker_id": "speaker_1",
                "logprob": -0.1,
            },
            {
                "text": " ",
                "start": 0.2,
                "end": 0.3,
                "type": "spacing",
                "speaker_id": "speaker_1",
                "logprob": 0.0,
            },
            {
                "text": "[laughs]",
                "start": 0.3,
                "end": 0.5,
                "type": "audio_event",
                "speaker_id": "speaker_1",
                "logprob": 0.0,
            },
            {
                "text": "there",
                "start": 0.5,
                "end": 0.9,
                "type": "word",
                "speaker_id": "speaker_1",
                "logprob": 0.0,
            },
        ]
    }
    got = cc.load_elevenlabs_native_words(el)
    assert [w.text for w in got] == ["Hi", "there"]
    assert got[0].confidence == pytest.approx(math.exp(-0.1))

    raw_dir = tmp_path / "raw"
    raw_dir.mkdir()
    for index, offset in enumerate((0.0, 100.0)):
        part = {
            "words": [
                {
                    "word": "alpha",
                    "start": 1.0,
                    "end": 1.5,
                    "speaker": 0,
                    "confidence": 1,
                },
                {
                    "word": "[clears throat]",
                    "start": 2.0,
                    "end": 2.5,
                    "type": "audio_event",
                    "speaker": 0,
                    "confidence": 1,
                },
            ]
        }
        (raw_dir / f"part-{index:03d}.json").write_text(json.dumps(part))
        (raw_dir / f"part-{index:03d}.meta.json").write_text(
            json.dumps({"start": offset})
        )
    got = cc.load_openrouter_elevenlabs_words(raw_dir)
    assert [(w.text, w.start) for w in got] == [("alpha", 1.0), ("alpha", 101.0)]


# ---------------------------------------------------------------- risk tokens, speakers, sampling


def test_risk_token_categories() -> None:
    a = cc.normalize_words(words("then Orla said 40 percent of $5 was fine"))
    b = cc.normalize_words(words("then Orlo said 14 percent of $5 was fine"))
    positions = cc.align(a, b)
    table = cc.risk_table(positions, ["orla"], 0.9, 0.9, total_seconds=20.0)
    assert table["proper_name"]["positions"] >= 1
    assert table["proper_name"]["disagree"] == 1
    assert table["digit"]["disagree"] == 1
    assert table["percent"]["positions"] == 1
    assert table["dollar"]["positions"] == 1 and table["dollar"]["disagree"] == 0


def test_speaker_table_groups_by_the_first_side_speaker() -> None:
    a = cc.normalize_words(
        words("one two three four", speaker="s1")[:2]
        + words("x y", start=2.0, speaker="s2")
    )
    b = cc.normalize_words(words("one twp three four", speaker="d0"))
    positions = cc.align(a, b)
    table = cc.speaker_table(positions, 0.9, 0.9)
    assert table["s1"]["positions"] == 2 and table["s1"]["disagree"] == 1
    assert table["s1"]["b_majority"] == "d0"


def test_audit_sample_is_stratified_seeded_and_text_only() -> None:
    n = 400
    text = " ".join(f"w{i}" for i in range(n))
    confs = [0.5 if i % 7 == 0 else 1.0 for i in range(n)]
    a = cc.normalize_words(words(text, confs, step=1.0))
    b_text = " ".join(("zz" if i % 11 == 0 else f"w{i}") for i in range(n))
    b = cc.normalize_words(words(b_text, 1.0, step=1.0))
    positions = cc.align(a, b)
    sample = cc.audit_sample(positions, 0.9, 0.9, per_cell=3, seed=7)
    assert set(sample) == {"agree_high", "agree_low", "disagree_high", "disagree_low"}
    for rows in sample.values():
        assert len(rows) == 3
        for row in rows:
            # Timestamps and the two vendors' own words only: no confidence and no cell label to bias a labeller.
            assert set(row) == {"start", "end", "a_text", "b_text"}
    assert sample == cc.audit_sample(positions, 0.9, 0.9, per_cell=3, seed=7)
    windows = sorted((r["start"], r["end"]) for rows in sample.values() for r in rows)
    assert len(windows) == 12
    for (_, end), (start, _) in itertools.pairwise(windows):
        assert (
            start - end >= cc.MERGE_GAP_SECONDS - 1e-3
        )  # no two sampled windows overlap or would merge


def test_self_check_counts_windows_for_one_vendor_alone() -> None:
    ws = words(
        " ".join(f"w{i}" for i in range(40)),
        [0.5 if i in (10, 11) else 1.0 for i in range(40)],
    )
    row = cc.self_check({"made-up-run": ws})[0]
    assert row["flagged"] == 2 and row["windows"] == 1
    assert row["covered_seconds"] == pytest.approx(
        (14 - 7) + 0.8
    )  # words 7 to 14, the last ending at 14.0 + 0.8
    assert row["reproduced"] is False  # no expected figures for an unknown run


# ---------------------------------------------------------------- the CLI on synthetic results


def _write_run(
    root: Path, cid: str, raw: dict[str, object], name: str = "part-000"
) -> None:
    d = root / "results" / "full" / cid / "raw"
    d.mkdir(parents=True)
    (d / f"{name}.json").write_text(json.dumps(raw))
    (d / f"{name}.meta.json").write_text(json.dumps({"start": 0.0}))


def _dg_raw(items: list[tuple[str, float]]) -> dict[str, object]:
    return {
        "results": {
            "channels": [
                {
                    "alternatives": [
                        {
                            "words": [
                                {
                                    "word": t.lower(),
                                    "punctuated_word": t,
                                    "start": i * 0.5,
                                    "end": i * 0.5 + 0.4,
                                    "confidence": c,
                                    "speaker": 0,
                                }
                                for i, (t, c) in enumerate(items)
                            ]
                        }
                    ]
                }
            ]
        }
    }


def _el_raw(items: list[tuple[str, float]]) -> dict[str, object]:
    return {
        "words": [
            {
                "text": t,
                "start": i * 0.5,
                "end": i * 0.5 + 0.4,
                "type": "word",
                "speaker_id": "speaker_0",
                "logprob": math.log(c),
            }
            for i, (t, c) in enumerate(items)
        ]
    }


def _cli_fixture(
    tmp_path: Path,
    dg_items: list[tuple[str, float]] | None = None,
    el_items: list[tuple[str, float]] | None = None,
) -> Path:
    base = [
        "we",
        "heard",
        "the",
        "MIRK",
        "report",
        "today",
        "and",
        "then",
        "Lane",
        "spoke",
        "about",
        "the",
        "plan",
        "for",
        "twenty",
        "five",
        "percent",
    ]
    el_items = el_items if el_items is not None else [(t, 1.0) for t in base]
    dg_items = (
        dg_items
        if dg_items is not None
        else [
            (
                "murk" if t == "MIRK" else "Lain" if t == "Lane" else t,
                0.8 if t == "Lane" else 1.0,
            )
            for t in base
        ]
    )
    _write_run(tmp_path, "elevenlabs-scribe-v3-native", _el_raw(el_items))
    _write_run(tmp_path, "deepgram-nova-3", _dg_raw(dg_items))
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "keyterms.txt").write_text("MIRK\nLane\n")
    return tmp_path / "results" / "analysis" / "crosscheck"


CLI_ARGS = [
    "crosscheck",
    "--dg-runs",
    "deepgram-nova-3",
    "--no-openrouter",
    "--no-self-check",
    "--per-cell",
    "1",
]


def test_crosscheck_command_writes_the_analysis_files(tmp_path: Path) -> None:
    out = _cli_fixture(tmp_path)
    assert main(["--root", str(tmp_path), *CLI_ARGS, "--duration", "10.0"]) == 0
    alignment = json.loads((out / "alignment.json").read_text())
    assert alignment["cutoff"] == 0.9
    assert alignment["positions"][0]["class"] == "agree"
    assert {"a_text", "b_text", "a_conf", "b_conf", "start", "kind"} <= set(
        alignment["positions"][0]
    )
    tables = json.loads((out / "tables.json").read_text())
    assert tables["primary"] == "deepgram-nova-3"
    assert tables["duration"] == 10.0 and tables["duration_source"] == "argument"
    v = tables["variants"]["deepgram-nova-3"]
    assert (v["tokens_a"], v["tokens_b"], v["positions"], v["agree_positions"]) == (
        16,
        16,
        16,
        14,
    )
    sweep = v["sweep"]["0.90"]
    assert sweep["cells"] == {
        "agree_high": 14,
        "agree_low": 0,
        "disagree_high": 1,
        "disagree_low": 1,
    }
    assert sweep["disagree_split"]["disagree_high"] == {
        "substitution": 1,
        "one_sided": 0,
        "one_sided_repeat": 0,
    }
    assert (
        sweep["policies"]["P2"]["flagged"] == 1
        and sweep["policies"]["P2b"]["flagged"] == 1
    )
    assert sweep["policies"]["P3"]["flagged"] == 2
    md = (out / "tables.md").read_text()
    assert md.startswith("#") and "in-sample" in md
    assert (
        "matcher-based" in md
        and "out-of-sample" not in md
        and "no recall estimate" in md
    )
    assert "agree_high" in json.loads((out / "audit-sample.json").read_text())["cells"]


def test_tables_json_carries_the_twin_list_and_separate_term_watch_numbers(
    tmp_path: Path,
) -> None:
    out = _cli_fixture(tmp_path)
    assert main(["--root", str(tmp_path), *CLI_ARGS, "--duration", "10.0"]) == 0
    tables = json.loads((out / "tables.json").read_text())
    assert tables["twins"]["in_sample"] is True
    assert tables["twins"]["words"] == dict(cc.DEFAULT_TWINS)
    v = tables["variants"]["deepgram-nova-3"]
    assert v["twins"]["in_sample"] is True
    watch = v["term_watch_positions"]
    assert set(watch) == {"variants", "twins_in_sample", "union"}
    assert (
        watch["variants"] >= 2 and watch["twins_in_sample"] == 0
    )  # murk and lain are variants, not default twins
    assert watch["union"] == watch["variants"]
    for scheme in v["sweep"].values():
        for policy in ("P1", "P2", "P2b"):
            block = scheme["with_term_watch"][policy]
            assert set(block) == {"variant_watch", "twin_watch_in_sample", "union"}
            assert {"windows", "extra_windows", "extra_seconds"} <= set(block["union"])
    row = v["terms"]["events"][0]
    assert {"watch_variant", "watch_twin_in_sample", "watch_union"} <= set(row)


def test_term_events_are_candidates_with_a_precision_breakdown(tmp_path: Path) -> None:
    out = _cli_fixture(tmp_path)
    assert main(["--root", str(tmp_path), *CLI_ARGS, "--duration", "10.0"]) == 0
    terms = json.loads((out / "tables.json").read_text())["variants"][
        "deepgram-nova-3"
    ]["terms"]["terms"]
    mirk = terms["MIRK"]
    assert "problems" not in mirk
    assert (
        mirk["events"] == 1 and mirk["candidates"] == 1 and mirk["cand_one_exact"] == 1
    )
    assert (
        mirk["cand_agree_same_high"],
        mirk["cand_agree_same_low"],
        mirk["cand_differ"],
    ) == (0, 0, 0)
    assert mirk["variants_b"][0]["text"] == "murk"


def test_precision_breakdown_separates_agreeing_differing_and_one_sided_candidates() -> (
    None
):
    a = cc.normalize_words(
        words("the murk was here and the mirks came and a murk left")
    )
    b = cc.normalize_words(
        words("the murk was here and the murk came and a mirks left")
    )
    positions = cc.align(a, b)
    result = cc.analyse_variant(positions, a, b, None, {"MIRK": "g"}, {}, 20.0)
    row = result["terms"]["terms"]["MIRK"]
    assert row["events"] == 3 and row["candidates"] == 3
    assert (
        row["cand_agree_same_high"] == 1
    )  # "murk" at both vendors, both at full confidence
    assert row["cand_differ"] == 2  # "mirks" against "murk" in both directions
    assert row["cand_one_exact"] == 0


def test_agreeing_candidate_at_low_confidence_is_counted_apart_from_the_high_one() -> (
    None
):
    a = cc.normalize_words(words("the murk was here", [1.0, 0.5, 1.0, 1.0]))
    b = cc.normalize_words(words("the murk was here", [1.0, 1.0, 1.0, 1.0]))
    result = cc.analyse_variant(cc.align(a, b), a, b, None, {"MIRK": "g"}, {}, 10.0)
    row = result["terms"]["terms"]["MIRK"]
    assert (
        row["candidates"],
        row["cand_agree_same_high"],
        row["cand_agree_same_low"],
    ) == (1, 0, 1)


def test_crosscheck_command_reports_missing_runs(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert (
        main(
            [
                "--root",
                str(tmp_path),
                "crosscheck",
                "--no-openrouter",
                "--no-self-check",
            ]
        )
        == 1
    )
    assert "no results" in capsys.readouterr().err.lower()


def test_crosscheck_command_rejects_an_empty_deepgram_run_list(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert (
        main(
            [
                "--root",
                str(tmp_path),
                "crosscheck",
                "--dg-runs",
                "",
                "--no-openrouter",
                "--no-self-check",
            ]
        )
        == 1
    )
    assert "deepgram" in capsys.readouterr().err.lower()


def test_crosscheck_command_survives_an_empty_vendor_run(tmp_path: Path) -> None:
    out = _cli_fixture(tmp_path, el_items=[])
    assert main(["--root", str(tmp_path), *CLI_ARGS, "--duration", "10.0"]) == 0
    v = json.loads((out / "tables.json").read_text())["variants"]["deepgram-nova-3"]
    assert v["tokens_a"] == 0 and v["agree_positions"] == 0
    assert any("transcript A is empty" in w for w in v["warnings"])
    assert "transcript A is empty" in (out / "tables.md").read_text()


def test_crosscheck_command_derives_the_duration_when_none_is_given(
    tmp_path: Path,
) -> None:
    out = _cli_fixture(tmp_path)
    assert main(["--root", str(tmp_path), *CLI_ARGS]) == 0
    tables = json.loads((out / "tables.json").read_text())
    assert tables["duration_source"].startswith("derived")
    assert tables["duration"] == pytest.approx(
        16 * 0.5 + 0.4
    )  # the last of 17 spoken words ends at 8.4 s


# ---------------------------------------------------------------- degenerate input and the DP fallback


def analyse(
    a_text: str, b_text: str, groups: dict[str, str] | None = None
) -> tuple[cc.Row, list[cc.Position]]:
    a = cc.normalize_words(words(a_text))
    b = cc.normalize_words(words(b_text))
    stats = cc.AlignStats()
    positions = cc.align(a, b, stats)
    return cc.analyse_variant(
        positions,
        a,
        b,
        None,
        groups if groups is not None else {"MIRK": "g"},
        {},
        10.0,
        align_stats=stats,
    ), positions


@pytest.mark.parametrize(
    ("a_text", "b_text"),
    [
        ("", ""),
        ("one two three", ""),
        ("", "one two three"),
        ("only", "only"),
        ("only", "lonely"),
        ("uh", "um"),
    ],
)
def test_analyse_variant_survives_empty_and_tiny_input(
    a_text: str, b_text: str
) -> None:
    result, positions = analyse(a_text, b_text)
    assert result["positions"] == len(positions)
    assert 0.0 <= result["agree_share"] <= 1.0
    for scheme in result["sweep"].values():
        assert sum(scheme["cells"].values()) == len(positions)
        assert scheme["policies"]["P1"]["flagged"] >= 0


def test_empty_input_returns_zeros_and_says_why() -> None:
    both, _ = analyse("", "")
    assert (
        both["positions"] == 0
        and both["agree_share"] == 0.0
        and both["agree_positions"] == 0
    )
    assert all(v == 0 for v in both["sweep"]["0.90"]["cells"].values())
    assert any("transcript A is empty" in w for w in both["warnings"])
    assert any("transcript B is empty" in w for w in both["warnings"])
    assert any("no aligned positions" in w for w in both["warnings"])
    only_b, _ = analyse("one two three", "")
    assert only_b["positions"] == 3 and only_b["agree_share"] == 0.0
    assert only_b["warnings"] == [
        "transcript B is empty: every position is one-sided, nothing was compared"
    ]
    assert analyse("only", "only")[0]["warnings"] == []


def test_a_large_replace_block_falls_back_to_index_pairing_and_says_so() -> None:
    first = ["".join(p) for p in itertools.product("abcdefgh", repeat=3)][:70]
    second = ["".join(p) for p in itertools.product("stuvwxyz", repeat=3)][:70]
    stats = cc.AlignStats()
    positions = cc.align(
        cc.normalize_words(words(" ".join(first))),
        cc.normalize_words(words(" ".join(second))),
        stats,
    )
    assert (stats.refined_blocks, stats.fallback_blocks, stats.fallback_tokens) == (
        0,
        1,
        140,
    )
    assert stats.max_cells == 4900
    assert len(positions) == 70 and all(p.kind == "sub" for p in positions)
    result, _ = analyse(" ".join(first), " ".join(second))
    assert (
        result["alignment"]["fallback_blocks"] == 1
        and result["alignment"]["fallback_tokens"] == 140
    )
    assert any("paired by index" in w and "1 block" in w for w in result["warnings"])


def test_small_replace_blocks_use_the_dp_and_raise_no_warning() -> None:
    result, _ = analyse("we like the plan and the board", "we like the plant board")
    assert result["alignment"] == {
        "refined_blocks": 1,
        "fallback_blocks": 0,
        "fallback_tokens": 0,
        "max_cells": 3,
    }
    assert result["warnings"] == []


# ---------------------------------------------------------------- recording duration


def test_duration_comes_from_the_argument_the_meeting_default_or_the_data() -> None:
    assert cc.resolve_duration(120.0, 100.0) == (120.0, "argument", [])
    seconds, source, warnings = cc.resolve_duration(None, 7200.0)
    assert seconds == cc.DEFAULT_DURATION and "default" in source
    assert (
        len(warnings) == 1
        and "defaulted" in warnings[0]
        and "--duration" in warnings[0]
    )  # never silent
    seconds, source, warnings = cc.resolve_duration(None, 3000.0)
    assert seconds == 3000.0 and source.startswith("derived") and warnings == []
    seconds, _, warnings = cc.resolve_duration(50.0, 100.0)
    assert seconds == 50.0 and "shorter than the last word" in warnings[0]


def test_tables_markdown_prints_na_for_a_self_check_without_an_expected_figure_and_the_duration_warnings() -> (
    None
):
    result = {
        "duration": 100.0,
        "duration_source": "default",
        "duration_warnings": ["duration defaulted: check it"],
        "self_check": [
            {
                "run": "known",
                "words": 10,
                "flagged": 2,
                "windows": 1,
                "covered_seconds": 3.0,
                "expected_windows": 1,
                "expected_seconds": 3.0,
                "reproduced": True,
            },
            {
                "run": "book",
                "words": 10,
                "flagged": 2,
                "windows": 1,
                "covered_seconds": 3.0,
                "expected_windows": None,
                "expected_seconds": None,
                "reproduced": False,
            },
        ],
        "variants": {},
    }
    md = cc.tables_markdown(result)
    assert "| known | 10 | 2 | 1 | 3.0 | 1 | 3.0 | True |" in md
    assert "| book | 10 | 2 | 1 | 3.0 | n/a | n/a | n/a |" in md
    assert "None" not in md and "False" not in md
    assert "- duration defaulted: check it" in md
