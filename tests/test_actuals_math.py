"""Unit tests for the pure math in polar_plan_sign.training.actuals_store (no mocking)."""

import unittest
from decimal import Decimal

from polar_plan_sign.training.actuals_store import sum_actual_hours
from polar_plan_sign.training.current_week import expected_hours_so_far


class SumActualHoursTests(unittest.TestCase):
    def test_sums_duration_sec_to_hours_for_running_records(self) -> None:
        records = [
            {"sport": "RUNNING", "durationSec": 3600},
            {"sport": "RUNNING", "durationSec": 1800},
        ]
        self.assertAlmostEqual(sum_actual_hours(records), 1.5)

    def test_returns_a_plain_float_even_for_decimal_input(self) -> None:
        # boto3's DynamoDB resource returns numeric attributes as decimal.Decimal,
        # not int/float -- caught by testing against real production data, where
        # the result crashed when later divided against a plain float target_hr.
        records = [{"sport": "RUNNING", "durationSec": Decimal("3600")}]
        result = sum_actual_hours(records)
        self.assertIsInstance(result, float)
        self.assertAlmostEqual(result, 1.0)

    def test_ignores_non_running_sports(self) -> None:
        records = [
            {"sport": "RUNNING", "durationSec": 3600},
            {"sport": "CYCLING", "durationSec": 7200},
        ]
        self.assertAlmostEqual(sum_actual_hours(records), 1.0)

    def test_empty_records_returns_zero(self) -> None:
        self.assertEqual(sum_actual_hours([]), 0.0)

    def test_missing_duration_sec_is_treated_as_zero(self) -> None:
        records = [{"sport": "RUNNING"}]
        self.assertEqual(sum_actual_hours(records), 0.0)


class ExpectedHoursSoFarTests(unittest.TestCase):
    def test_table(self) -> None:
        cases = [
            (0, 0.0),
            (1, 8.0 / 7),
            (3, 8.0 * 3 / 7),
            (6, 8.0 * 6 / 7),
        ]
        for days_elapsed, expected in cases:
            with self.subTest(days_elapsed=days_elapsed):
                self.assertAlmostEqual(expected_hours_so_far(8.0, days_elapsed), expected)

    def test_zero_target_is_always_zero_expected(self) -> None:
        self.assertEqual(expected_hours_so_far(0.0, 4), 0.0)


if __name__ == "__main__":
    unittest.main()
