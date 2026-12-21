"""The deepgram-nova-3-book variant: same call as deepgram-nova-3, hints from the board-book list."""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from typing import TYPE_CHECKING

import httpx
import pytest

from asr_transcription import cli
from asr_transcription.audio import Part
from asr_transcription.cli import main
from asr_transcription.config import load_hints
from asr_transcription.contenders import CONTENDERS
from asr_transcription.runner import (
    StaleRawError,
    _load_cached,
    _meta_for,
    load_verified_raws,
    run_contender,
)

from .test_cli import FAKE_KEY, _make_audio, _mock_client

if TYPE_CHECKING:
    from asr_transcription.contenders import Contender

ROOT = Path(__file__).resolve().parent.parent
BASELINE_FILE = "config/keyterms.txt"
BOOK_FILE = "config/keyterms_book.txt"
BOOK = CONTENDERS["deepgram-nova-3-book"]
BASE = CONTENDERS["deepgram-nova-3"]


def test_book_contender_is_registered_after_the_original_six() -> None:
    ids = list(CONTENDERS)
    assert ids[6] == "deepgram-nova-3-book"
    assert ids[7:] == [
        "elevenlabs-scribe-v3-native",
        "elevenlabs-scribe-v2-native",
        "elevenlabs-scribe-v3-native-defaults",
    ]  # added after it
    assert len(CONTENDERS) == 10


def test_book_contender_calls_deepgram_exactly_like_the_baseline() -> None:
    for field in ("vendor", "api", "model", "mode", "price_per_min"):
        assert getattr(BOOK, field) == getattr(BASE, field), field
    assert BOOK.label != BASE.label  # the report must tell them apart


def test_book_contender_uses_the_book_hints_file_and_every_other_contender_keeps_the_baseline() -> (
    None
):
    assert BOOK.hints_file == BOOK_FILE
    for cid, c in CONTENDERS.items():
        if cid != BOOK.id:
            assert c.hints_file == BASELINE_FILE, cid
            assert c.max_hints == 50, cid


def test_book_sidecar_cannot_be_mistaken_for_the_baseline_sidecar(
    tmp_path: Path,
) -> None:
    part = Part(0, 0.0, 60.0, tmp_path / "a.mp3")
    book, base = _meta_for(BOOK, part, "whole", ["a"]), _meta_for(BASE, part, "whole")
    assert book["contender"] == "deepgram-nova-3-book" and book != base
    # the baseline sidecar keeps exactly the keys it always had, so the paid caches stay valid
    assert set(base) == {"parts_mode", "start", "end", "name", "contender"}


def test_load_hints_limit_overrides_the_default_cap(tmp_path: Path) -> None:
    f = tmp_path / "k.txt"
    f.write_text("\n".join(f"term{i}" for i in range(80)))
    assert len(load_hints(f, limit=100)) == 80
    assert len(load_hints(f, limit=10)) == 10
    assert len(load_hints(f)) == 50


# ---- the shipped list ----------------------------------------------------------------


def _tokens(term: str) -> int:
    """The pessimistic token estimate noted in config/keyterms_book.txt: ceil(letters / 3) per word, at least 1."""
    return sum(max(1, math.ceil(len(w) / 3)) for w in term.split())


def test_shipped_book_list_fits_deepgram_limits_without_being_truncated() -> None:
    path = ROOT / BOOK_FILE
    raw = [
        ln.strip()
        for ln in path.read_text().splitlines()
        if ln.strip() and not ln.startswith("#")
    ]
    hints = load_hints(path, BOOK.max_hints)
    assert hints == raw, "load_hints dropped or cut a term"
    assert len(hints) <= 100
    assert sum(_tokens(t) for t in hints) <= 500
    assert len({t.lower() for t in hints}) == len(hints)


def test_shipped_book_list_is_a_superset_of_the_baseline_and_uses_the_minutes_spelling() -> (
    None
):
    book = set(load_hints(ROOT / BOOK_FILE, BOOK.max_hints))
    assert set(load_hints(ROOT / BASELINE_FILE)) <= book
    assert "Lobdell" in book and not any("lobell" in t.lower() for t in book)


# ---- what the CLI sends ----------------------------------------------------------------


def _hints_sent_by_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, cid: str
) -> dict[str, tuple[list[str], Path]]:
    """Run `cid` through the CLI with the shipped config files and capture the hints it was given."""
    _make_audio(tmp_path)
    (tmp_path / "config").mkdir()
    for name in ("keyterms.txt", "keyterms_book.txt"):
        (tmp_path / "config" / name).write_text((ROOT / "config" / name).read_text())
    monkeypatch.setenv("DEEPGRAM_API_KEY", FAKE_KEY)
    monkeypatch.setenv("OPENAI_API_KEY", FAKE_KEY)
    _mock_client(monkeypatch, lambda request: httpx.Response(200, json={}))
    seen: dict[str, tuple[list[str], Path]] = {}

    def fake_run(
        c: Contender,
        primary: list[Part],
        chunks: list[Part] | None,
        key: str,
        hints: list[str],
        out_dir: Path,
        client: httpx.Client,
        *,
        force: bool = False,
    ) -> None:
        seen[c.id] = (hints, out_dir)

    monkeypatch.setattr(cli, "run_with_fallback", fake_run)
    assert main(["--root", str(tmp_path), "run", cid, "--smoke"]) == 0
    return seen


def test_run_sends_book_hints_to_the_book_contender_into_its_own_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen = _hints_sent_by_run(tmp_path, monkeypatch, "deepgram-nova-3-book")
    hints, out_dir = seen["deepgram-nova-3-book"]
    assert hints == load_hints(ROOT / BOOK_FILE, 100) and len(hints) > 50
    assert out_dir == tmp_path / "results" / "smoke" / "deepgram-nova-3-book"


@pytest.mark.parametrize(
    "cid",
    ["deepgram-nova-3", "whisper-1", "gpt-transcribe", "gpt-4o-transcribe-diarize"],
)
def test_run_still_sends_the_baseline_hints_to_the_original_contenders(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, cid: str
) -> None:
    hints, out_dir = _hints_sent_by_run(tmp_path, monkeypatch, cid)[cid]
    assert hints == load_hints(ROOT / BASELINE_FILE) and len(hints) == 7
    assert out_dir == tmp_path / "results" / "smoke" / cid


def test_run_refuses_to_send_an_empty_list_for_a_contender_that_must_have_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _make_audio(tmp_path)  # no config/ at all: the book file is missing
    monkeypatch.setenv("DEEPGRAM_API_KEY", FAKE_KEY)
    calls = []
    _mock_client(
        monkeypatch,
        lambda request: calls.append(request) or httpx.Response(200, json={}),
    )

    assert (
        main(["--root", str(tmp_path), "run", "deepgram-nova-3-book", "--smoke"]) == 1
    )

    assert calls == []  # nothing was sent, so nothing was billed
    assert "deepgram-nova-3-book: FAILED" in capsys.readouterr().err


# ---- cache staleness: the sidecar must notice an edited hints list -------------------------


def _part(tmp_path: Path, index: int = 0) -> Part:
    f = tmp_path / f"c{index}.mp3"
    f.write_bytes(b"ID3fake")
    return Part(index, 0.0, 60.0, f)


def _sha(hints: list[str]) -> str:
    return hashlib.sha256("\n".join(hints).encode()).hexdigest()


def test_original_contenders_keep_the_exact_sidecar_they_always_had(
    tmp_path: Path,
) -> None:
    """#CRITICAL: the paid caches under results/full were written with exactly this dict."""
    part = Part(0, 0.0, 7224.372, tmp_path / "work.mp3")
    for cid, c in CONTENDERS.items():
        if (
            cid == BOOK.id or c.api == "elevenlabs_stt"
        ):  # the native sidecar adds request_fields on purpose
            continue
        for hints in (None, [], ["Lobdell"]):
            meta = _meta_for(c, part, "whole", hints)
            assert "hints_sha256" not in meta, cid
            assert meta == {
                "parts_mode": "whole",
                "start": 0.0,
                "end": 7224.372,
                "name": "work.mp3",
                "contender": cid,
            }
            assert list(meta) == [
                "parts_mode",
                "start",
                "end",
                "name",
                "contender",
            ]  # key order too
            assert json.dumps(meta) == (
                '{"parts_mode": "whole", "start": 0.0, "end": 7224.372, '
                f'"name": "work.mp3", "contender": "{cid}"}}'
            )


def test_book_sidecar_records_a_digest_of_the_hints_actually_sent(
    tmp_path: Path,
) -> None:
    part = _part(tmp_path)
    hints = load_hints(ROOT / BOOK_FILE, BOOK.max_hints)
    meta = _meta_for(BOOK, part, "whole", hints)
    assert meta["hints_sha256"] == _sha(hints)
    assert meta != _meta_for(BOOK, part, "whole", [*hints, "Extra Term"])


def test_book_sidecar_needs_the_hints_so_a_caller_cannot_skip_the_check(
    tmp_path: Path,
) -> None:
    with pytest.raises(ValueError, match="hints"):
        _meta_for(BOOK, _part(tmp_path), "whole")


def _run_book(
    tmp_path: Path,
    hints: list[str],
    calls_out: list[httpx.Request] | None = None,
) -> tuple[Path, list[httpx.Request]]:
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(200, json={"results": {}})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    out = tmp_path / "out"
    run_contender(BOOK, [_part(tmp_path)], "k", hints, out, client, parts_mode="whole")
    return out, calls


def test_editing_the_book_hints_makes_the_cache_stale_and_build_refuses_it(
    tmp_path: Path,
) -> None:
    part = _part(tmp_path)
    old = ["Lobdell", "Akintore"]
    new = ["Lobdell", "Akintore", "Wickizer"]
    out, calls = _run_book(tmp_path, old)
    assert len(calls) == 1
    raw_path, meta_path = (
        out / "raw" / "part-000.json",
        out / "raw" / "part-000.meta.json",
    )

    assert (
        _load_cached(raw_path, meta_path, _meta_for(BOOK, part, "whole", old))
        is not None
    )
    assert (
        _load_cached(raw_path, meta_path, _meta_for(BOOK, part, "whole", new)) is None
    )  # stale
    with pytest.raises(StaleRawError, match="hints_sha256"):
        load_verified_raws(BOOK, [part], "whole", out / "raw", new)


def test_a_rerun_after_editing_the_book_hints_calls_the_vendor_again(
    tmp_path: Path,
) -> None:
    part = _part(tmp_path)
    out, calls = _run_book(tmp_path, ["Lobdell"])
    client = httpx.Client(
        transport=httpx.MockTransport(
            lambda request: (
                calls.append(request) or httpx.Response(200, json={"results": {}})
            )
        )
    )
    run_contender(
        BOOK, [part], "k", ["Lobdell", "Wickizer"], out, client, parts_mode="whole"
    )
    assert len(calls) == 2


def test_unchanged_book_hints_keep_the_cache_valid(tmp_path: Path) -> None:
    part = _part(tmp_path)
    hints = ["Lobdell", "Akintore"]
    out, calls = _run_book(tmp_path, hints)
    client = httpx.Client(
        transport=httpx.MockTransport(
            lambda request: (
                calls.append(request) or httpx.Response(200, json={"results": {}})
            )
        )
    )
    run_contender(BOOK, [part], "k", list(hints), out, client, parts_mode="whole")
    assert len(calls) == 1  # the rerun was served from the cache
    assert load_verified_raws(BOOK, [part], "whole", out / "raw", hints) == [
        {"results": {}}
    ]


def test_build_refuses_a_book_run_after_the_shipped_list_is_edited(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The CLI path: `build` derives the hints from the file on disk, like `run` does."""
    _make_audio(tmp_path)
    (tmp_path / "config").mkdir()
    book = tmp_path / "config" / "keyterms_book.txt"
    book.write_text("Lobdell\nAkintore\n")
    out = tmp_path / "results" / "smoke" / BOOK.id
    (out / "raw").mkdir(parents=True)
    part = Part(0, 0.0, 30.0, tmp_path / "audio" / "smoke.mp3")
    (out / "raw" / "part-000.json").write_text(json.dumps({"results": {}}))
    (out / "raw" / "part-000.meta.json").write_text(
        json.dumps(_meta_for(BOOK, part, "whole", ["Lobdell", "Akintore"]))
    )
    (out / "summary.json").write_text(json.dumps({"parts_mode": "whole"}))
    book.write_text("Lobdell\nAkintore\nWickizer\n")  # edited after the run

    assert main(["--root", str(tmp_path), "build", BOOK.id, "--smoke"]) == 1
    err = capsys.readouterr().err
    assert BOOK.id in err and "hints_sha256" in err


def test_every_contender_has_a_normalize_parser() -> None:
    """build must be able to normalize a result for every registered contender, the book variant included."""
    from asr_transcription.normalize import PARSERS

    assert set(PARSERS) == set(CONTENDERS)
