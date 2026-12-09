"""Unit tests for polar_plan_sign.training.models (pure logic, no mocking)."""

import unittest
from datetime import date

from polar_plan_sign.training.models import CurrentWeek


class CurrentWeekRemainingHrTests(unittest.TestCase):
    def test_remaining_is_target_minus_actual(self) -> None:
        week = CurrentWeek(date(2026, 1, 19), target_hr=8.0, actual_hr=3.2, days_elapsed=2)
        self.assertAlmostEqual(week.remaining_hr, 4.8)

    def test_remaining_never_goes_negative(self) -> None:
        week = CurrentWeek(date(2026, 1, 19), target_hr=8.0, actual_hr=9.5, days_elapsed=6)
        self.assertEqual(week.remaining_hr, 0.0)


class CurrentWeekGoalMetTests(unittest.TestCase):
    def test_not_met_when_actual_below_target(self) -> None:
        week = CurrentWeek(date(2026, 1, 19), target_hr=8.0, actual_hr=3.2, days_elapsed=2)
        self.assertFalse(week.goal_met)

    def test_met_when_actual_reaches_target(self) -> None:
        week = CurrentWeek(date(2026, 1, 19), target_hr=8.0, actual_hr=8.0, days_elapsed=6)
        self.assertTrue(week.goal_met)

    def test_zero_target_rest_week_is_always_met(self) -> None:
        week = CurrentWeek(date(2026, 1, 19), target_hr=0.0, actual_hr=0.0, days_elapsed=0)
        self.assertTrue(week.goal_met)


if __name__ == "__main__":
    unittest.main()
