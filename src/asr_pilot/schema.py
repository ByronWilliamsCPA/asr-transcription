"""Common transcript shape that every vendor response is normalized into."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field


@dataclass(frozen=True)
class Segment:
    start: float
    end: float
    speaker: str | None
    text: str
    kind: str = "speech"  # "speech" or "cue" (non-speech sound)
    timed: bool = True  # False: the vendor gave no timing; start is only the part start


@dataclass
class Transcript:
    contender_id: str
    segments: list[Segment]
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> Transcript:
        return cls(
            data["contender_id"],
            [Segment(**s) for s in data["segments"]],
            list(data.get("notes", [])),
        )
