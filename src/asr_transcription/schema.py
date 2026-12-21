"""Common transcript shape that every vendor response is normalized into."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

# A decoded JSON object: vendor responses, sidecars, summaries and other untyped documents.
JSON = dict[str, Any]


@dataclass(frozen=True)
class Segment:
    """One stretch of a transcript: its time span, speaker and text."""

    start: float
    end: float
    speaker: str | None
    text: str
    kind: str = "speech"  # "speech" or "cue" (non-speech sound)
    timed: bool = True  # False: the vendor gave no timing; start is only the part start
    # Mean of the vendor's per-word confidence over the segment, when it gave one. Not written when None,
    # so a transcript from a vendor without word confidence serializes exactly as before.
    confidence: float | None = None


@dataclass
class Transcript:
    """The normalized transcript of one contender: its segments and any notes about the run."""

    contender_id: str
    segments: list[Segment]
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> JSON:
        """Convert to plain dicts and lists, dropping each segment's confidence when it is None.

        Returns:
            JSON: The transcript as a JSON-ready dict.
        """
        data = asdict(self)
        for segment in data["segments"]:
            if segment["confidence"] is None:
                del segment["confidence"]
        return data

    @classmethod
    def from_dict(cls, data: JSON) -> Transcript:
        """Rebuild a transcript from the dict that `to_dict` produces.

        Args:
            data (JSON): A dict with `contender_id`, `segments` and, optionally, `notes`.

        Returns:
            Transcript: The rebuilt transcript.
        """
        return cls(
            data["contender_id"],
            [Segment(**s) for s in data["segments"]],
            list(data.get("notes", [])),
        )
