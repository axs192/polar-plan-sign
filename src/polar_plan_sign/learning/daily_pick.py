"""Deterministic per-day index selection, shared by resurface.py and goal_selector.py."""

from __future__ import annotations

import random
from datetime import date


def deterministic_index(today: date, count: int) -> int:
    """Deterministically pick an index in [0, count) that's stable for a given day.

    Not a bit-for-bit port of the Android app's Kotlin ``Random(today.toEpochDay())``
    (a different PRNG algorithm; the same seed does not mean the same output stream).
    The requirement satisfied here is determinism-per-day and internal stability, not
    matching the phone's exact pick for the same date.

    Args:
        today: The date to seed the pick with.
        count: Number of candidates to choose among.

    Returns:
        An index in ``[0, count)``, stable for a given ``(today, count)`` pair. Returns
        0 if ``count <= 0`` rather than raising -- callers are expected to check for an
        empty candidate list themselves before calling.
    """
    if count <= 0:
        return 0
    # Not security/cryptographic use -- just which nugget/goal to display today.
    return random.Random(today.toordinal()).randrange(count)  # nosec B311
