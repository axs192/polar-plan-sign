"""Data models for the training screen."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class SeasonPlan:
    """The active training plan, reduced to weekly target hours.

    Args:
        start_date: The Monday the season's week 0 begins.
        weekly_hours: Target hours for each week, indexed from week 0.
    """

    start_date: date
    weekly_hours: list[float]


@dataclass(frozen=True)
class CurrentWeek:
    """The current week's training target and progress so far.

    Args:
        week_start: The Monday this week began.
        target_hr: Planned hours for this week.
        actual_hr: Hours actually logged so far this week.
        days_elapsed: Days elapsed in the week so far (0-6, Monday = 0).
    """

    week_start: date
    target_hr: float
    actual_hr: float
    days_elapsed: int

    @property
    def remaining_hr(self) -> float:
        """Hours remaining to hit this week's target (never negative)."""
        return max(self.target_hr - self.actual_hr, 0.0)

    @property
    def goal_met(self) -> bool:
        """Whether this week's target has already been reached.

        A target of ``0`` hours (a rest/gap week) is trivially met.
        """
        return self.actual_hr >= self.target_hr
