"""Small readers for the config and scoring text files."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path

    from .schema import JSON

MEETING_TITLE = "Oregon Investment Council meeting, October 21, 2026"
MAX_HINTS = 50
_UNSAFE = set("<>\r\n")


def _lines(path: Path) -> list[str]:
    """Read the non-blank, non-comment lines of a text file, stripped.

    Args:
        path (Path): The file; a missing file counts as empty.

    Returns:
        list[str]: The stripped lines that are not empty and do not start with "#".
    """
    if not path.is_file():
        return []
    out = []
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if line and not line.startswith("#"):
            out.append(line)
    return out


def load_hints(path: Path, limit: int = MAX_HINTS) -> list[str]:
    """Hint terms sent to the models.

    A term with an unsafe character is dropped (OpenAI rejects the whole request for < > or line
    breaks), and the list is capped at `limit`.

    Args:
        path (Path): The terms file, one term per line.
        limit (int): The most terms to return.

    Returns:
        list[str]: The safe terms in file order; empty when the file is missing.
    """
    return [t for t in _lines(path) if not (_UNSAFE & set(t))][:limit]


def load_terms(path: Path) -> list[str]:
    """Held-out spot-check terms. Never sent to any model.

    Args:
        path (Path): The terms file, one term per line.

    Returns:
        list[str]: The terms in file order; empty when the file is missing.
    """
    return _lines(path)


def load_agenda(path: Path) -> list[JSON]:
    """Optional agenda: [{"start": seconds, "title": "..."}], sorted by start.

    Args:
        path (Path): The agenda JSON file.

    Returns:
        list[JSON]: The agenda entries sorted by `start`; empty when the file is missing.
    """
    if not path.is_file():
        return []
    return sorted(
        json.loads(path.read_text(encoding="utf-8")), key=lambda a: a["start"]
    )
