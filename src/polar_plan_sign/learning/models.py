"""Data models for the nugget and goal-of-the-day screens."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ResurfaceCandidate:
    """One eligible entry the nugget screen could show.

    Args:
        feature: Which collection this came from (e.g. "LEARNING", "PRINCIPLES").
            "GOALS" is deliberately never a value here -- goals get their own
            dedicated accountability screen instead of surfacing randomly.
        id: The Firestore document id.
        title: The entry's title.
        snippet: The text shown below the title.
        age_label: e.g. "3 weeks ago"; ``None`` for date-less collections
            (principles, character traits).
    """

    feature: str
    id: str
    title: str
    snippet: str
    age_label: str | None
