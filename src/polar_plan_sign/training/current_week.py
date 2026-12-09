"""Pure date arithmetic for resolving "the current week" within a season plan."""

from __future__ import annotations

from datetime import date, timedelta
from enum import StrEnum


class PlanStatus(StrEnum):
    """Which state the training plan is in relative to `today`.

    ``NO_PLAN`` means there is nothing to resolve: no plan is active, or the plan could not
    be fetched.
    """

    ACTIVE = "active"
    NOT_STARTED = "not_started"
    EXHAUSTED = "exhausted"
    NO_PLAN = "no_plan"


def resolve_plan_status(start_date: date, today: date, num_weeks: int) -> PlanStatus:
    """Classify a plan as not-yet-started, exhausted, or active for `today`.

    Args:
        start_date: The Monday the season's week 0 begins.
        today: The date to resolve status for.
        num_weeks: Number of weeks available in the plan.

    Returns:
        NOT_STARTED if `today` is before `start_date`; EXHAUSTED if `today` is
        past the last uploaded week; ACTIVE otherwise.
    """
    if today < start_date:
        return PlanStatus.NOT_STARTED
    if current_week_index(start_date, today, num_weeks) is None:
        return PlanStatus.EXHAUSTED
    return PlanStatus.ACTIVE


def current_week_index(start_date: date, today: date, num_weeks: int) -> int | None:
    """Resolve which week index of a season plan `today` falls in.

    Args:
        start_date: The Monday the season's week 0 begins.
        today: The date to resolve a week index for.
        num_weeks: Number of weeks available in the plan (``len(weekly_hours)``).

    Returns:
        The 0-indexed week number, or ``None`` if the plan hasn't started yet
        (``today`` is before ``start_date``) or has run out of uploaded weeks
        (the index would be ``>= num_weeks``).
    """
    if today < start_date:
        return None
    index = (today - start_date).days // 7
    if index >= num_weeks:
        return None
    return index


def week_start_for_index(start_date: date, index: int) -> date:
    """Return the Monday a given week index begins on.

    Args:
        start_date: The Monday the season's week 0 begins.
        index: The 0-indexed week number.

    Returns:
        The Monday that week begins on.
    """
    return start_date + timedelta(weeks=index)


def days_elapsed_in_week(week_start: date, today: date) -> int:
    """Return how many days have elapsed within the week, Monday = 0.

    Args:
        week_start: The Monday the week begins.
        today: The date to measure elapsed days for (assumed within the week).

    Returns:
        0 on the week's Monday, up to 6 on its Sunday.
    """
    return (today - week_start).days


def expected_hours_so_far(target_hr: float, days_elapsed: int) -> float:
    """Return the "if evenly paced" hours you should have logged by now.

    Args:
        target_hr: The week's planned target hours.
        days_elapsed: Days elapsed in the week so far (0-6, Monday = 0).

    Returns:
        ``target_hr`` scaled by ``days_elapsed / 7``.
    """
    return target_hr * days_elapsed / 7
