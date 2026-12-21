"""The audit sample's own Mersenne Twister must match the standard library's, or old samples would change.

`crosscheck.audit_sample` once used `random.Random(seed).shuffle`. It now uses a hand-written MT19937 so
the module needs no `random` import (bandit B311). These tests pin the two together on every Python version
CI runs, so a change in the standard library's seeding or shuffle would fail here instead of silently
selecting different spans for human labelling.
"""

from __future__ import annotations

import random

import pytest

from asr_transcription import crosscheck as cc

SEEDS = [0, 1, 2, 7, 42, 1234, 2**31 - 1, 2**32, 2**32 + 5, 2**64 + 3, 10**30]
SIZES = [0, 1, 2, 3, 10, 31, 32, 33, 100, 1000]
BIT_COUNTS = [1, 2, 7, 8, 31, 32, 33, 64, 100]


@pytest.mark.parametrize("seed", SEEDS)
@pytest.mark.parametrize("size", SIZES)
def test_shuffle_matches_random_random_shuffle(seed: int, size: int) -> None:
    """The same seed and list give the same order as the standard library."""
    expected = list(range(size))
    random.Random(seed).shuffle(expected)
    actual = list(range(size))
    cc._mt_shuffle(cc._mt_words(seed), actual)
    assert actual == expected


@pytest.mark.parametrize("seed", SEEDS)
def test_getrandbits_matches_random_random_getrandbits(seed: int) -> None:
    """Successive draws of mixed widths agree, including widths over one 32-bit word."""
    reference = random.Random(seed)
    words = cc._mt_words(seed)
    for k in BIT_COUNTS * 3:
        assert cc._mt_getrandbits(words, k) == reference.getrandbits(k)


def test_negative_seed_uses_the_absolute_value() -> None:
    """`random.Random` seeds from `abs(seed)`; the replacement must too."""
    expected = list(range(50))
    random.Random(-99).shuffle(expected)
    actual = list(range(50))
    cc._mt_shuffle(cc._mt_words(-99), actual)
    assert actual == expected
