"""Data model for the goal-of-the-day accountability screen."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Goal:
    """One in-progress goal from the Android app's `goals` Firestore collection.

    Mirrors the fields this sign actually uses from the app's `Goal.kt` model --
    not every field on that model (e.g. `why`, `keyResult`, `characterTraitIds`)
    is needed here.

    Args:
        id: The Firestore document id.
        title: The goal's title.
        progress_bar: Self-reported progress, 0.0-1.0.
        if_then_plan: The goal's implementation intention ("if X, I will Y"),
            shown as the concrete next action -- empty string if not set.
        obstacle: What's in the way of the goal, used as a fallback display line
            when `if_then_plan` is empty -- empty string if not set either.
        date_set: The goal's `date` field, an ISO date string -- in practice this
            is when the goal was created, not a deadline (there is no due-date
            field in the app's model). Empty string if not set.
        timeframe: The goal's `dateRange` field, a free-text horizon bucket like
            "1 month - 1 year" rather than a specific date. Empty string if not set.
    """

    id: str
    title: str
    progress_bar: float
    if_then_plan: str
    obstacle: str
    date_set: str = ""
    timeframe: str = ""
