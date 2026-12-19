"""Small readers for the config and scoring text files."""

from __future__ import annotations

import json
from pathlib import Path

from .schema import JSON


MEETING_TITLE = "Oregon Investment Council meeting, October 21, 2026"
MAX_HINTS = 50
_UNSAFE = set("<>\r\n")


def _lines(path: Path) -> list[str]:
    if not path.is_file():
        return []
    out = []
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            out.append(line)
    return out


def load_hints(path: Path, limit: int = MAX_HINTS) -> list[str]:
    """Hint terms sent to the models. Unsafe characters are dropped (OpenAI
    rejects the whole request for < > or line breaks); capped at `limit`."""
    return [t for t in _lines(path) if not (_UNSAFE & set(t))][:limit]


def load_terms(path: Path) -> list[str]:
    """Held-out spot-check terms. Never sent to any model."""
    return _lines(path)


def load_agenda(path: Path) -> list[JSON]:
    """Optional agenda: [{"start": seconds, "title": "..."}], sorted by start."""
    if not path.is_file():
        return []
    return sorted(json.loads(path.read_text()), key=lambda a: a["start"])
