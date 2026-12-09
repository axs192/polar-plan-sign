"""Unit tests for polar_plan_sign.scheduler (pure, no mocking, no real sleeping)."""

import unittest

from polar_plan_sign.display.layout import TextOp
from polar_plan_sign.scheduler import active_screens, screen_index_at

_TRAINING = [TextOp(0, 0, "training", (255, 255, 255), "6x10")]
_GOAL = [TextOp(0, 0, "goal", (255, 255, 255), "6x10")]
_NUGGET = [TextOp(0, 0, "nugget", (255, 255, 255), "6x10")]


class ActiveScreensTests(unittest.TestCase):
    def test_training_screen_is_always_included(self) -> None:
        screens = active_screens(_TRAINING, [], [])
        self.assertEqual(screens, [_TRAINING])

    def test_empty_goal_screen_is_skipped(self) -> None:
        screens = active_screens(_TRAINING, [], _NUGGET)
        self.assertEqual(screens, [_TRAINING, _NUGGET])

    def test_empty_nugget_screen_is_skipped(self) -> None:
        screens = active_screens(_TRAINING, _GOAL, [])
        self.assertEqual(screens, [_TRAINING, _GOAL])

    def test_all_three_present(self) -> None:
        screens = active_screens(_TRAINING, _GOAL, _NUGGET)
        self.assertEqual(screens, [_TRAINING, _GOAL, _NUGGET])


class ScreenIndexAtTests(unittest.TestCase):
    def test_first_page_duration_shows_screen_zero(self) -> None:
        self.assertEqual(screen_index_at(0.0, page_duration_seconds=7, num_screens=3), 0)
        self.assertEqual(screen_index_at(6.9, page_duration_seconds=7, num_screens=3), 0)

    def test_advances_to_next_screen_after_page_duration(self) -> None:
        self.assertEqual(screen_index_at(7.0, page_duration_seconds=7, num_screens=3), 1)
        self.assertEqual(screen_index_at(14.0, page_duration_seconds=7, num_screens=3), 2)

    def test_wraps_around_after_the_last_screen(self) -> None:
        self.assertEqual(screen_index_at(21.0, page_duration_seconds=7, num_screens=3), 0)

    def test_zero_screens_returns_zero_without_raising(self) -> None:
        self.assertEqual(screen_index_at(10.0, page_duration_seconds=7, num_screens=0), 0)


if __name__ == "__main__":
    unittest.main()
