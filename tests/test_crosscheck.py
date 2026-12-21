"""Tests for the two-transcript cross-check. All transcripts here are small synthetic sentences."""

import json
import math

import pytest

from asr_pilot import crosscheck as cc
from asr_pilot.cli import main
from asr_pilot.crosscheck import Word


def words(text, conf=1.0, start=0.0, step=1.0, speaker="s0"):
    """Words of `text`, one per `step` seconds; `conf` is one value or a list per word."""
    items = text.split()
    confs = conf if isinstance(conf, list) else [conf] * len(items)
    return [Word(t, start + i * step, start + i * step + step * 0.8, c, speaker)
            for i, (t, c) in enumerate(zip(items, confs, strict=True))]


def texts(tokens):
    return [t.text for t in tokens]


# ---------------------------------------------------------------- normalisation

def test_case_punctuation_and_hyphens_are_formatting():
    tokens = cc.normalize_words(words("Long-Term, Plans: (Yes)."))
    assert texts(tokens) == ["long", "term", "plans", "yes"]


def test_contractions_expand_and_possessives_keep_the_noun():
    assert texts(cc.normalize_words(words("Don't it's we're can't SAIF's"))) == [
        "do", "not", "it", "is", "we", "are", "can", "not", "saifs"]


def test_percent_and_dollar_signs():
    assert texts(cc.normalize_words(words("7.5% of $50"))) == ["7.5", "percent", "of", "50"]


def test_number_words_and_digits_agree():
    spoken = cc.normalize_words(words("four point seven billion dollars"))
    written = cc.normalize_words(words("$4.7 billion"))
    assert texts(spoken) == texts(written) == ["4700000000"]
    assert texts(cc.normalize_words(words("twenty five"))) == ["25"]
    assert texts(cc.normalize_words(words("one hundred and twenty"))) == ["120"]
    assert texts(cc.normalize_words(words("$4,700,000,000"))) == ["4700000000"]


def test_year_pairs_and_ordinals():
    assert texts(cc.normalize_words(words("twenty twenty-four"))) == ["2024"]
    assert texts(cc.normalize_words(words("nineteen ninety five"))) == ["1995"]
    assert texts(cc.normalize_words(words("twenty first"))) == ["21st"]
    assert texts(cc.normalize_words(words("21st"))) == ["21st"]
    assert texts(cc.normalize_words(words("21"))) == ["21"]


def test_roman_numerals_match_their_words():
    assert texts(cc.normalize_words(words("Fund VI"))) == texts(cc.normalize_words(words("fund six")))


def test_fillers_are_dropped_and_counted():
    stats = cc.NormStats()
    tokens = cc.normalize_words(words("so um we uh agree Mm-hmm"), stats)
    assert texts(tokens) == ["so", "we", "agree"]
    assert stats.fillers == 4


def test_merged_number_token_spans_its_words_and_takes_the_lowest_confidence():
    tokens = cc.normalize_words(words("about twenty five percent", conf=[1.0, 0.9, 0.7, 1.0]))
    number = tokens[1]
    assert number.text == "25" and number.confidence == 0.7
    assert (number.first, number.last) == (1, 2)
    assert number.start == 1.0 and number.end == pytest.approx(2.8)


def test_capitalised_mid_sentence_word_is_flagged_but_sentence_start_is_not():
    tokens = cc.normalize_words(words("Thanks. Then Kane spoke to I think SAIF"))
    flags = {t.text: t.capitalised for t in tokens}
    assert flags["kane"] and flags["saif"]
    assert not flags["thanks"] and not flags["then"] and not flags["i"]


def test_money_and_percent_flags():
    tokens = cc.normalize_words(words("raise $5 and 7 percent then 3 dollars"))
    by_text = {t.text: t for t in tokens}
    assert by_text["5"].money and not by_text["5"].percent
    assert by_text["7"].percent and not by_text["7"].money
    assert by_text["3"].money


# ---------------------------------------------------------------- alignment and classes

def aligned(a_text, b_text, ca=1.0, cb=1.0):
    a = cc.normalize_words(words(a_text, ca))
    b = cc.normalize_words(words(b_text, cb))
    return cc.align(a, b)


def test_identical_transcripts_all_match():
    positions = aligned("the board met today", "The board met today.")
    assert [p.kind for p in positions] == ["match"] * 4
    assert all(cc.classify(p).agree for p in positions)


def test_substitution_is_paired_on_similar_words():
    positions = aligned("ask scott wickizer now", "ask scott wickeiser now")
    kinds = [p.kind for p in positions]
    assert kinds == ["match", "match", "sub", "match"]
    sub = positions[2]
    assert sub.a[0].text == "wickizer" and sub.b[0].text == "wickeiser"


def test_insert_and_delete_positions_keep_one_side_empty():
    positions = aligned("we met right right today", "we met right today")
    only = [p for p in positions if p.kind != "match"]
    assert len(only) == 1 and only[0].kind == "a_only" and only[0].b == ()
    assert cc.classify(only[0]).kind == "insertion_deletion"
    assert cc.classify(only[0]).detail == "repeat"


def test_compound_words_group_into_one_formatting_match():
    positions = aligned("a non core fund", "a noncore fund")
    assert [p.kind for p in positions] == ["match", "match", "match"]
    group = positions[1]
    assert len(group.a) == 2 and len(group.b) == 1
    assert cc.classify(group).detail == "formatting"


def test_formatting_only_differences_agree_and_are_labelled():
    positions = aligned("Twenty five percent of it", "25% of it")
    cls = [cc.classify(p) for p in positions]
    assert all(c.agree for c in cls)
    assert cls[0].detail == "formatting"
    assert cls[-1].detail == "identical"
    assert cc.classify(aligned("Yes.", "yes")[0]).detail == "case_punct"


def test_disagreement_kinds():
    number = cc.classify(aligned("about 40 million", "about 14 million")[1])
    assert not number.agree and number.kind == "number"
    name = cc.classify(aligned("then Treasurer Steiner said", "then Treasurer center said")[2])
    assert name.kind == "proper_name"
    plain = cc.classify(aligned("we like the plan", "we like the plant")[3])
    assert plain.kind == "word_substitution"


def test_position_timing_is_the_union_and_confidence_is_per_side():
    a = cc.normalize_words(words("we agree", [1.0, 0.8], start=0.0))
    b = cc.normalize_words(words("we agree", [0.95, 1.0], start=0.5))
    positions = cc.align(a, b)
    p = positions[1]
    assert p.start == 1.0 and p.end == pytest.approx(2.3)  # A says 1.0 to 1.8, B says 1.5 to 2.3
    assert p.conf_a == 0.8 and p.conf_b == 1.0


def test_disagreement_pairs_counts_the_normalised_pairs():
    positions = aligned("safe safe plan", "saif safe plans")
    pairs = cc.disagreement_pairs(positions)
    assert pairs[("safe", "saif")] == 1
    assert pairs[("plan", "plans")] == 1


# ---------------------------------------------------------------- windows and surfaces

def test_window_adds_three_words_each_side_and_clamps_at_the_ends():
    spans = [(float(i), float(i) + 0.5) for i in range(20)]
    assert cc.review_windows(spans, [10]) == [(7.0, 13.5)]
    assert cc.review_windows(spans, [0]) == [(0.0, 3.5)]
    assert cc.review_windows(spans, [19]) == [(16.0, 19.5)]


def test_windows_merge_when_gap_is_at_most_two_seconds():
    spans = [(float(i), float(i) + 0.5) for i in range(60)]
    near = cc.review_windows(spans, [10, 18])  # 7..13.5 and 15..21.5: gap 1.5
    assert near == [(7.0, 21.5)]
    far = cc.review_windows(spans, [10, 20])  # 7..13.5 and 17..23.5: gap 3.5
    assert far == [(7.0, 13.5), (17.0, 23.5)]
    longer = [(float(i), float(i) + 1.0) for i in range(60)]
    assert cc.review_windows(longer, [10, 19]) == [(7.0, 23.0)]  # 7..14 and 16..23: gap exactly 2.0 merges
    assert cc.review_windows(longer, [10, 20]) == [(7.0, 14.0), (17.0, 24.0)]


def test_surface_numbers():
    spans = [(float(i), float(i) + 0.5) for i in range(60)]
    s = cc.surface(spans, [10, 40], total_seconds=100.0)
    assert s.windows == 2 and s.covered_seconds == pytest.approx(13.0)
    assert s.percent == pytest.approx(13.0) and s.listen_minutes == pytest.approx(13.0 / 1.5 / 60)
    assert cc.surface(spans, [], 100.0).windows == 0


# ---------------------------------------------------------------- 2x2 and policies

def build_positions():
    # position 0 agree+high, 1 agree+low, 2 disagree+high, 3 disagree+low (single-sided counts as disagree)
    a = cc.normalize_words(words("one two three four", [1.0, 0.5, 1.0, 0.5], step=10.0))
    b = cc.normalize_words(words("one two thre fur", [1.0, 1.0, 1.0, 1.0], step=10.0))
    return cc.align(a, b)


def test_cells_at_a_cutoff():
    positions = build_positions()
    assert [p.kind for p in positions] == ["match", "match", "sub", "sub"]
    cells = cc.cell_counts(positions, 0.9, 0.9)
    assert cells == {"agree_high": 1, "agree_low": 1, "disagree_high": 1, "disagree_low": 1}


def test_single_sided_position_is_high_only_if_its_present_side_is():
    a = cc.normalize_words(words("we met right right", [1.0, 1.0, 1.0, 0.6]))
    b = cc.normalize_words(words("we met right", [1.0, 1.0, 1.0]))
    positions = cc.align(a, b)
    assert positions[-1].kind == "a_only"
    assert not cc.is_high(positions[-1], 0.9, 0.9)
    assert cc.is_high(positions[-1], 0.5, 0.9)


def test_policy_flag_sets():
    positions = build_positions()
    flags = cc.policy_flags(positions, 0.9, 0.9)
    assert flags["P1"] == [1, 2, 3]
    assert flags["P2"] == [3]
    assert flags["P2+disagree_high"] == [2, 3]
    assert flags["P2+agree_low"] == [1, 3]
    assert flags["P3"] == [2, 3]
    assert flags["P4"] == [1, 3]
    assert flags["P5"] == [1, 3]  # only vendor A is below 0.9 at positions 1 and 3


def test_p5_is_xor_of_the_two_confidence_flag_sets():
    a = cc.normalize_words(words("one two", [0.5, 0.5]))
    b = cc.normalize_words(words("one two", [0.5, 1.0]))
    flags = cc.policy_flags(cc.align(a, b), 0.9, 0.9)
    assert flags["P4"] == [0, 1]
    assert flags["P5"] == [1]


def test_matched_cutoff_flags_the_same_number_of_words():
    a = [0.2, 0.5, 0.9, 1.0, 1.0, 1.0]
    b = [0.1, 0.3, 0.4, 0.6, 0.8, 1.0]
    cutoff = cc.matched_cutoff(a, 0.9, b)  # a has 2 words below 0.9
    assert sum(1 for c in b if c < cutoff) == 2


def test_single_vendor_surface_matches_the_earlier_method():
    ws = words("a b c d e f g h i j k l", [1, 1, 1, 0.5, 1, 1, 1, 1, 1, 1, 0.4, 1], step=1.0)
    spans = [(w.start, w.end) for w in ws]
    flagged = [i for i, w in enumerate(ws) if w.confidence < 0.9]
    s = cc.surface(spans, flagged, 12.0)
    assert s.windows == 1  # 0..6.8 and 8..11.8 are 1.2 s apart, so they merge
    assert s.covered_seconds == pytest.approx(11.8)


# ---------------------------------------------------------------- term search

def test_phonetic_key_groups_sound_alikes():
    assert cc.phonetic_key("safe") == cc.phonetic_key("saif")
    assert cc.phonetic_key("kane") == cc.phonetic_key("cain") == cc.phonetic_key("kain")
    assert cc.phonetic_key("wickizer") == cc.phonetic_key("wickeiser")
    assert cc.phonetic_key("mccreary") == cc.phonetic_key("mccreery")
    assert cc.phonetic_key("saif") != cc.phonetic_key("plan")


def test_find_term_exact_variant_and_count():
    ws = words("the SAIF review and the safe plan then saif again")
    tokens = cc.normalize_words(ws)
    hits = cc.find_term(tokens, "SAIF")
    assert [(h.kind, h.text) for h in hits] == [("exact", "saif"), ("variant", "safe"), ("exact", "saif")]
    assert hits[1].method in {"phonetic", "fuzzy+phonetic", "fuzzy"}


def test_find_term_multiword_and_spacing_variants():
    tokens = cc.normalize_words(words("with Scott Wickeiser and Wilsonbody and Wilson-Body"))
    wick = cc.find_term(tokens, "Scott Wickizer")
    assert [(h.kind, h.text) for h in wick] == [("variant", "scott wickeiser")]
    body = cc.find_term(tokens, "Wilson-Body")
    assert [h.kind for h in body] == ["exact", "exact"]


def test_find_term_ignores_function_words_and_unrelated_words():
    tokens = cc.normalize_words(words("we are on the plan today"))
    assert cc.find_term(tokens, "Aon") == []
    assert cc.find_term(tokens, "SAIF") == []


def test_find_term_does_not_match_common_neighbours_of_a_name_or_phrase():
    tokens = cc.normalize_words(words("a kind word and an opportunity to forward the note to Howard"))
    assert cc.find_term(tokens, "Kennedy") == []
    assert cc.find_term(tokens, "Opportunity Portfolio") == []
    howard = cc.find_term(tokens, "Howard")
    assert [(h.kind, h.text) for h in howard] == [("exact", "howard")]


def test_find_term_pairs_each_word_of_a_multiword_term():
    tokens = cc.normalize_words(words("said Tim Cain spoke and then Tim and Kane left"))
    hits = cc.find_term(tokens, "Tim Kane")
    assert [(h.kind, h.text) for h in hits] == [("variant", "tim cain")]


def test_find_term_results_are_cached_per_index():
    index = cc.TokenIndex(cc.normalize_words(words("the SAIF and safe plan")))
    assert cc.find_term(index, "SAIF") is cc.find_term(index, "SAIF")


def test_load_term_groups_reads_group_headers(tmp_path):
    f = tmp_path / "terms.txt"
    f.write_text("# comment\n## people\nAlline Akintore\n\n## acronyms\nSAIF\n")
    g = tmp_path / "other.txt"
    g.write_text("SAIF\nasset allocation\n")
    groups = cc.load_term_groups([f, g])
    assert groups == {"Alline Akintore": "people", "SAIF": "acronyms", "asset allocation": "g"}


# ---------------------------------------------------------------- term events

def term_case(a_text, b_text, ca=1.0, cb=1.0):
    a = cc.normalize_words(words(a_text, ca))
    b = cc.normalize_words(words(b_text, cb))
    positions = cc.align(a, b)
    events = cc.term_events(positions, a, b, ["SAIF"])
    return positions, events


def test_event_one_vendor_exact_other_different():
    _, events = term_case("now the SAIF review", "now the safe review")
    assert len(events) == 1
    e = events[0]
    assert (e.term, e.outcome, e.a_render, e.b_render) == ("SAIF", "one_exact", "saif", "safe")
    assert e.exact_side == "a"


def test_event_both_wrong_the_same_way_and_both_wrong_differently():
    _, same = term_case("the safe review", "the safe review")
    assert [e.outcome for e in same] == ["both_same_nonterm"]
    _, diff = term_case("the safe review", "the saves review")
    assert [e.outcome for e in diff] == ["both_different"]
    _, ok = term_case("the SAIF review", "the saif review")
    assert [e.outcome for e in ok] == ["both_exact"]


def test_event_cell_and_policy_coverage():
    positions, events = term_case("the safe review", "the safe review", 0.99, 0.99)
    e = events[0]
    assert cc.event_cell(positions, e, 0.9, 0.9) == "agree_high"
    flags = cc.policy_flags(positions, 0.9, 0.9)
    assert not cc.event_in_flagged(e, flags["P1"])
    positions, events = term_case("the SAIF review", "the safe review")
    flags = cc.policy_flags(positions, 0.9, 0.9)
    assert cc.event_cell(positions, events[0], 0.9, 0.9) == "disagree_high"
    assert cc.event_in_flagged(events[0], flags["P1"])
    assert cc.event_in_flagged(events[0], flags["P3"])
    assert not cc.event_in_flagged(events[0], flags["P2"])


def test_term_watch_flags_near_variants_and_twins_not_exact_terms():
    a = cc.normalize_words(words("the SAIF review safe plan"))
    b = cc.normalize_words(words("the SAIF review safe plan"))
    positions = cc.align(a, b)
    watched = cc.term_watch_positions(positions, a, b, ["SAIF"], twins={"plan": "x"})
    assert watched == [3, 4]


# ---------------------------------------------------------------- loaders

def test_loaders(tmp_path):
    dg = {"results": {"channels": [{"alternatives": [{"words": [
        {"word": "hello", "punctuated_word": "Hello,", "start": 1.0, "end": 1.5, "confidence": 0.9, "speaker": 2},
        {"word": "", "punctuated_word": "", "start": 2.0, "end": 2.1, "confidence": 1.0, "speaker": 2}]}]}]}}
    got = cc.load_deepgram_words(dg)
    assert got == [Word("Hello,", 1.0, 1.5, 0.9, "2")]

    el = {"words": [
        {"text": "Hi", "start": 0.0, "end": 0.2, "type": "word", "speaker_id": "speaker_1", "logprob": -0.1},
        {"text": " ", "start": 0.2, "end": 0.3, "type": "spacing", "speaker_id": "speaker_1", "logprob": 0.0},
        {"text": "[laughs]", "start": 0.3, "end": 0.5, "type": "audio_event", "speaker_id": "speaker_1", "logprob": 0.0},
        {"text": "there", "start": 0.5, "end": 0.9, "type": "word", "speaker_id": "speaker_1", "logprob": 0.0}]}
    got = cc.load_elevenlabs_native_words(el)
    assert [w.text for w in got] == ["Hi", "there"]
    assert got[0].confidence == pytest.approx(math.exp(-0.1))

    raw_dir = tmp_path / "raw"
    raw_dir.mkdir()
    for index, offset in enumerate((0.0, 100.0)):
        part = {"words": [{"word": "alpha", "start": 1.0, "end": 1.5, "speaker": 0, "confidence": 1},
                          {"word": "[clears throat]", "start": 2.0, "end": 2.5, "type": "audio_event",
                           "speaker": 0, "confidence": 1}]}
        (raw_dir / f"part-{index:03d}.json").write_text(json.dumps(part))
        (raw_dir / f"part-{index:03d}.meta.json").write_text(json.dumps({"start": offset}))
    got = cc.load_openrouter_elevenlabs_words(raw_dir)
    assert [(w.text, w.start) for w in got] == [("alpha", 1.0), ("alpha", 101.0)]


# ---------------------------------------------------------------- risk tokens, speakers, sampling

def test_risk_token_categories():
    a = cc.normalize_words(words("then Kane said 40 percent of $5 was fine"))
    b = cc.normalize_words(words("then Cain said 14 percent of $5 was fine"))
    positions = cc.align(a, b)
    table = cc.risk_table(positions, ["kane"], 0.9, 0.9, total_seconds=20.0)
    assert table["proper_name"]["positions"] >= 1
    assert table["proper_name"]["disagree"] == 1
    assert table["digit"]["disagree"] == 1
    assert table["percent"]["positions"] == 1
    assert table["dollar"]["positions"] == 1 and table["dollar"]["disagree"] == 0


def test_speaker_table_groups_by_the_first_side_speaker():
    a = cc.normalize_words(words("one two three four", speaker="s1")[:2] + words("x y", start=2.0, speaker="s2"))
    b = cc.normalize_words(words("one twp three four", speaker="d0"))
    positions = cc.align(a, b)
    table = cc.speaker_table(positions, 0.9, 0.9)
    assert table["s1"]["positions"] == 2 and table["s1"]["disagree"] == 1
    assert table["s1"]["b_majority"] == "d0"


def test_audit_sample_is_stratified_seeded_and_text_only():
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
    starts = [r["start"] for rows in sample.values() for r in rows]
    assert len(set(starts)) == len(starts)


def test_self_check_counts_windows_for_one_vendor_alone():
    ws = words(" ".join(f"w{i}" for i in range(40)), [0.5 if i in (10, 11) else 1.0 for i in range(40)])
    row = cc.self_check({"made-up-run": ws})[0]
    assert row["flagged"] == 2 and row["windows"] == 1
    assert row["covered_seconds"] == pytest.approx((14 - 7) + 0.8)  # words 7 to 14, the last ending at 14.0 + 0.8
    assert row["reproduced"] is False  # no expected figures for an unknown run


# ---------------------------------------------------------------- the CLI on synthetic results

def _write_run(root, cid, raw, name="part-000"):
    d = root / "results" / "full" / cid / "raw"
    d.mkdir(parents=True)
    (d / f"{name}.json").write_text(json.dumps(raw))
    (d / f"{name}.meta.json").write_text(json.dumps({"start": 0.0}))


def _dg_raw(items):
    return {"results": {"channels": [{"alternatives": [{"words": [
        {"word": t.lower(), "punctuated_word": t, "start": i * 0.5, "end": i * 0.5 + 0.4, "confidence": c,
         "speaker": 0} for i, (t, c) in enumerate(items)]}]}]}}


def _el_raw(items):
    return {"words": [{"text": t, "start": i * 0.5, "end": i * 0.5 + 0.4, "type": "word",
                       "speaker_id": "speaker_0", "logprob": math.log(c)} for i, (t, c) in enumerate(items)]}


def test_crosscheck_command_writes_the_analysis_files(tmp_path):
    base = "we heard the SAIF report today and then Kane spoke about the plan for twenty five percent".split()
    el_items = [(t, 1.0) for t in base]
    dg_items = [("safe" if t == "SAIF" else "Cain" if t == "Kane" else t, 0.8 if t == "Kane" else 1.0)
                for t in base]
    _write_run(tmp_path, "elevenlabs-scribe-v3-native", _el_raw(el_items))
    _write_run(tmp_path, "deepgram-nova-3", _dg_raw(dg_items))
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "keyterms.txt").write_text("SAIF\nKane\n")
    code = main(["--root", str(tmp_path), "crosscheck", "--dg-runs", "deepgram-nova-3",
                 "--no-openrouter", "--no-self-check", "--duration", "10.0", "--per-cell", "1"])
    assert code == 0
    out = tmp_path / "results" / "analysis" / "crosscheck"
    alignment = json.loads((out / "alignment.json").read_text())
    assert alignment["positions"][0]["class"] in {"agree", "disagree"}
    assert {"a_text", "b_text", "a_conf", "b_conf", "start", "kind"} <= set(alignment["positions"][0])
    tables = json.loads((out / "tables.json").read_text())
    assert tables["primary"] == "deepgram-nova-3"
    assert (out / "tables.md").read_text().startswith("#")
    assert "agree_high" in json.loads((out / "audit-sample.json").read_text())["cells"]


def test_crosscheck_command_reports_missing_runs(tmp_path, capsys):
    assert main(["--root", str(tmp_path), "crosscheck", "--no-openrouter", "--no-self-check"]) == 1
    assert "no results" in capsys.readouterr().err.lower()
