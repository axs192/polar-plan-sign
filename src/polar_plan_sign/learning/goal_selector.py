"""Picks the goal-of-the-day for the accountability screen.

Deliberately separate from resurface.py's random nugget pick: this is a
deterministic, fair rotation across in-progress goals (see the plan's
Behavioral design principles) -- goal-conflict research says surfacing every
goal at once, or always the single most-neglected one, dilutes follow-through
or reads as nagging, so v1 rotates fairly instead of weighting by progress.
"""

from __future__ import annotations

from datetime import date

from polar_plan_sign.learning.daily_pick import deterministic_index
from polar_plan_sign.learning.goal_models import Goal


def pick_goal_of_the_day(goals: list[Goal], today: date) -> Goal | None:
    """Deterministically pick one in-progress goal for today, stable across the day.

    Args:
        goals: In-progress goals only -- filtering by status is `goals_store.py`'s
            job, not this function's.
        today: Today's date, used to seed the deterministic pick.

    Returns:
        The picked goal, or None if there are no in-progress goals.
    """
    if not goals:
        return None
    stable = sorted(goals, key=lambda g: g.id)
    index = deterministic_index(today, len(stable))
    return stable[index]
