"""Unit tests for polar_plan_sign.learning.age_format (pure, port of AgeFormatting.kt)."""

import unittest
from datetime import date, timedelta

from polar_plan_sign.learning.age_format import relative_age


class RelativeAgeTests(unittest.TestCase):
    def test_table(self) -> None:
        today = date(2026, 6, 15)
        cases = [
            (0, "0 days ago"),
            (1, "1 day ago"),
            (29, "29 days ago"),
            (30, "1 month ago"),
            (364, "12 months ago"),
            (365, "1 year ago"),
        ]
        for days_ago, expected in cases:
            with self.subTest(days_ago=days_ago):
                entry_date = today - timedelta(days=days_ago)
                self.assertEqual(relative_age(entry_date, today), expected)


if __name__ == "__main__":
    unittest.main()
