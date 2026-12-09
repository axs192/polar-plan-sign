"""Unit tests for polar_plan_sign.learning.daily_pick (pure, no mocking)."""

import unittest
from datetime import date

from polar_plan_sign.learning.daily_pick import deterministic_index


class DeterministicIndexTests(unittest.TestCase):
    def test_same_day_and_count_always_returns_the_same_index(self) -> None:
        today = date(2026, 6, 15)
        first = deterministic_index(today, 7)
        second = deterministic_index(today, 7)
        self.assertEqual(first, second)

    def test_index_is_within_bounds(self) -> None:
        today = date(2026, 6, 15)
        index = deterministic_index(today, 5)
        self.assertGreaterEqual(index, 0)
        self.assertLess(index, 5)

    def test_different_days_can_give_different_indices(self) -> None:
        indices = {deterministic_index(date(2026, 1, d), 100) for d in range(1, 29)}
        self.assertGreater(len(indices), 1)

    def test_zero_count_returns_zero_without_raising(self) -> None:
        self.assertEqual(deterministic_index(date(2026, 6, 15), 0), 0)

    def test_negative_count_returns_zero_without_raising(self) -> None:
        self.assertEqual(deterministic_index(date(2026, 6, 15), -3), 0)


if __name__ == "__main__":
    unittest.main()
