"""Unit tests for polar_plan_sign.training.current_week (pure logic, no mocking)."""

import unittest
from datetime import date, timedelta

from polar_plan_sign.training.current_week import (
    PlanStatus,
    current_week_index,
    days_elapsed_in_week,
    resolve_plan_status,
    week_start_for_index,
)


class CurrentWeekIndexTests(unittest.TestCase):
    def test_returns_correct_index_partway_through_plan(self) -> None:
        start = date(2025, 12, 29)
        today = start + timedelta(weeks=3)
        self.assertEqual(current_week_index(start, today, num_weeks=10), 3)

    def test_today_before_start_returns_none(self) -> None:
        start = date(2025, 12, 29)
        today = start - timedelta(days=1)
        self.assertIsNone(current_week_index(start, today, num_weeks=10))

    def test_index_past_last_week_returns_none(self) -> None:
        start = date(2025, 12, 29)
        today = start + timedelta(weeks=10)
        self.assertIsNone(current_week_index(start, today, num_weeks=10))

    def test_last_day_of_final_week_is_still_in_range(self) -> None:
        start = date(2025, 12, 29)
        today = start + timedelta(weeks=10) - timedelta(days=1)
        self.assertEqual(current_week_index(start, today, num_weeks=10), 9)

    def test_exact_start_date_is_week_zero(self) -> None:
        start = date(2025, 12, 29)
        self.assertEqual(current_week_index(start, start, num_weeks=1), 0)


class WeekStartForIndexTests(unittest.TestCase):
    def test_computes_the_right_monday(self) -> None:
        start = date(2025, 12, 29)
        self.assertEqual(week_start_for_index(start, 3), start + timedelta(weeks=3))


class DaysElapsedInWeekTests(unittest.TestCase):
    def test_monday_is_zero_days_elapsed(self) -> None:
        week_start = date(2026, 1, 19)
        self.assertEqual(days_elapsed_in_week(week_start, week_start), 0)

    def test_sunday_is_six_days_elapsed(self) -> None:
        week_start = date(2026, 1, 19)
        self.assertEqual(days_elapsed_in_week(week_start, week_start + timedelta(days=6)), 6)


class ResolvePlanStatusTests(unittest.TestCase):
    def test_before_start_is_not_started(self) -> None:
        start = date(2025, 12, 29)
        today = start - timedelta(days=1)
        self.assertEqual(resolve_plan_status(start, today, num_weeks=10), PlanStatus.NOT_STARTED)

    def test_past_last_week_is_exhausted(self) -> None:
        start = date(2025, 12, 29)
        today = start + timedelta(weeks=10)
        self.assertEqual(resolve_plan_status(start, today, num_weeks=10), PlanStatus.EXHAUSTED)

    def test_within_range_is_active(self) -> None:
        start = date(2025, 12, 29)
        today = start + timedelta(weeks=3)
        self.assertEqual(resolve_plan_status(start, today, num_weeks=10), PlanStatus.ACTIVE)

    def test_exact_start_date_is_active(self) -> None:
        start = date(2025, 12, 29)
        self.assertEqual(resolve_plan_status(start, start, num_weeks=1), PlanStatus.ACTIVE)


if __name__ == "__main__":
    unittest.main()
