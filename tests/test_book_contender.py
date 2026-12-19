"""The deepgram-nova-3-book variant: same call as deepgram-nova-3, hints from the board-book list."""

import math
from pathlib import Path

import httpx
import pytest

from asr_pilot import cli
from asr_pilot.audio import Part
from asr_pilot.cli import main
from asr_pilot.config import load_hints
from asr_pilot.contenders import CONTENDERS
from asr_pilot.runner import _meta_for
from test_cli import FAKE_KEY, _make_audio, _mock_client

ROOT = Path(__file__).resolve().parent.parent
BASELINE_FILE = "config/keyterms.txt"
BOOK_FILE = "config/keyterms_book.txt"
BOOK = CONTENDERS["deepgram-nova-3-book"]
BASE = CONTENDERS["deepgram-nova-3"]


def test_book_contender_is_registered_after_the_original_six():
    assert list(CONTENDERS)[-1] == "deepgram-nova-3-book"
    assert len(CONTENDERS) == 7


def test_book_contender_calls_deepgram_exactly_like_the_baseline():
    for field in ("vendor", "api", "model", "mode", "price_per_min"):
        assert getattr(BOOK, field) == getattr(BASE, field), field
    assert BOOK.label != BASE.label  # the report must tell them apart


def test_book_contender_uses_the_book_hints_file_and_the_original_five_keep_the_baseline():
    assert BOOK.hints_file == BOOK_FILE
    for cid, c in CONTENDERS.items():
        if cid != BOOK.id:
            assert c.hints_file == BASELINE_FILE, cid
            assert c.max_hints == 50, cid


def test_book_sidecar_cannot_be_mistaken_for_the_baseline_sidecar(tmp_path):
    part = Part(0, 0.0, 60.0, tmp_path / "a.mp3")
    book, base = _meta_for(BOOK, part, "whole"), _meta_for(BASE, part, "whole")
    assert book["contender"] == "deepgram-nova-3-book" and book != base
    # the baseline sidecar keeps exactly the keys it always had, so the paid caches stay valid
    assert set(base) == {"parts_mode", "start", "end", "name", "contender"}


def test_load_hints_limit_overrides_the_default_cap(tmp_path):
    f = tmp_path / "k.txt"
    f.write_text("\n".join(f"term{i}" for i in range(80)))
    assert len(load_hints(f, limit=100)) == 80
    assert len(load_hints(f, limit=10)) == 10
    assert len(load_hints(f)) == 50


# ---- the shipped list ----------------------------------------------------------------

def _tokens(term: str) -> int:
    """The pessimistic estimate used in docs/superpowers/notes/bookterms-inventory.md."""
    return sum(max(1, math.ceil(len(w) / 3)) for w in term.split())


def test_shipped_book_list_fits_deepgram_limits_without_being_truncated():
    path = ROOT / BOOK_FILE
    raw = [ln.strip() for ln in path.read_text().splitlines() if ln.strip() and not ln.startswith("#")]
    hints = load_hints(path, BOOK.max_hints)
    assert hints == raw, "load_hints dropped or cut a term"
    assert len(hints) <= 100
    assert sum(_tokens(t) for t in hints) <= 500
    assert len({t.lower() for t in hints}) == len(hints)


def test_shipped_book_list_is_a_superset_of_the_baseline_and_uses_the_minutes_spelling():
    book = set(load_hints(ROOT / BOOK_FILE, BOOK.max_hints))
    assert set(load_hints(ROOT / BASELINE_FILE)) <= book
    assert "Lobdell" in book and not any("lobell" in t.lower() for t in book)


# ---- what the CLI sends ----------------------------------------------------------------

def _hints_sent_by_run(tmp_path, monkeypatch, cid):
    """Run `cid` through the CLI with the shipped config files and capture the hints it was given."""
    _make_audio(tmp_path)
    (tmp_path / "config").mkdir()
    for name in ("keyterms.txt", "keyterms_book.txt"):
        (tmp_path / "config" / name).write_text((ROOT / "config" / name).read_text())
    monkeypatch.setenv("DEEPGRAM_API_KEY", FAKE_KEY)
    monkeypatch.setenv("OPENAI_API_KEY", FAKE_KEY)
    _mock_client(monkeypatch, lambda request: httpx.Response(200, json={}))
    seen = {}

    def fake_run(c, primary, chunks, key, hints, out_dir, client, force=False):
        seen[c.id] = (hints, out_dir)

    monkeypatch.setattr(cli, "run_with_fallback", fake_run)
    assert main(["--root", str(tmp_path), "run", cid, "--smoke"]) == 0
    return seen


def test_run_sends_book_hints_to_the_book_contender_into_its_own_directory(tmp_path, monkeypatch):
    seen = _hints_sent_by_run(tmp_path, monkeypatch, "deepgram-nova-3-book")
    hints, out_dir = seen["deepgram-nova-3-book"]
    assert hints == load_hints(ROOT / BOOK_FILE, 100) and len(hints) > 50
    assert out_dir == tmp_path / "results" / "smoke" / "deepgram-nova-3-book"


@pytest.mark.parametrize("cid", ["deepgram-nova-3", "whisper-1", "gpt-transcribe", "gpt-4o-transcribe-diarize"])
def test_run_still_sends_the_baseline_hints_to_the_original_contenders(tmp_path, monkeypatch, cid):
    hints, out_dir = _hints_sent_by_run(tmp_path, monkeypatch, cid)[cid]
    assert hints == load_hints(ROOT / BASELINE_FILE) and len(hints) == 7
    assert out_dir == tmp_path / "results" / "smoke" / cid


def test_run_refuses_to_send_an_empty_list_for_a_contender_that_must_have_one(tmp_path, monkeypatch, capsys):
    _make_audio(tmp_path)  # no config/ at all: the book file is missing
    monkeypatch.setenv("DEEPGRAM_API_KEY", FAKE_KEY)
    calls = []
    _mock_client(monkeypatch, lambda request: calls.append(request) or httpx.Response(200, json={}))

    assert main(["--root", str(tmp_path), "run", "deepgram-nova-3-book", "--smoke"]) == 1

    assert calls == []  # nothing was sent, so nothing was billed
    assert "deepgram-nova-3-book: FAILED" in capsys.readouterr().err
