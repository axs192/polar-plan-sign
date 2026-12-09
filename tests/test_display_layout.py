"""Unit tests for polar_plan_sign.display.layout (pure, no mocking, no hardware)."""

import unittest
from datetime import date

from polar_plan_sign.display.layout import (
    COLOR_REWARD,
    LineOp,
    TextOp,
    build_goal_screen,
    build_nugget_screen,
    build_training_screen,
    nugget_page_count,
)
from polar_plan_sign.learning.goal_models import Goal
from polar_plan_sign.learning.models import ResurfaceCandidate
from polar_plan_sign.training.current_week import PlanStatus
from polar_plan_sign.training.models import CurrentWeek


class TrainingScreenFallbackTests(unittest.TestCase):
    def test_not_started_shows_plan_start_date(self) -> None:
        screen = build_training_screen(PlanStatus.NOT_STARTED, None, date(2026, 9, 7))
        texts = [op.text for op in screen if isinstance(op, TextOp)]
        self.assertIn("PLAN STARTS", texts)
        self.assertIn("2026-09-07", texts)
        self.assertFalse(any(isinstance(op, LineOp) for op in screen))

    def test_exhausted_says_the_plan_ended_and_asks_for_the_next_one(self) -> None:
        screen = build_training_screen(PlanStatus.EXHAUSTED, None, date(2026, 9, 7))
        texts = [op.text for op in screen if isinstance(op, TextOp)]
        self.assertEqual(texts, ["PLAN ENDED", "ACTIVATE NEXT"])

    def test_active_status_without_current_week_raises(self) -> None:
        with self.assertRaises(ValueError):
            build_training_screen(PlanStatus.ACTIVE, None, date(2026, 9, 7))


class TrainingScreenActiveTests(unittest.TestCase):
    def test_shows_run_title_ratio_and_remaining_in_friendly_hour_format(self) -> None:
        # Labels and values are separate (differently-colored) ops on the
        # same line -- join them to check each line reads correctly.
        week = CurrentWeek(date(2026, 9, 7), target_hr=8.0, actual_hr=3.2, days_elapsed=2)
        screen = build_training_screen(PlanStatus.ACTIVE, week, date(2026, 9, 7))
        texts = [op.text for op in screen if isinstance(op, TextOp)]
        joined = "".join(texts)
        self.assertIn("RUN 3h12m/8h", joined)
        self.assertIn("4h 48m TO GO", joined)

    def test_goal_met_shows_reward_state_not_zero_to_go(self) -> None:
        week = CurrentWeek(date(2026, 9, 7), target_hr=8.0, actual_hr=8.0, days_elapsed=6)
        screen = build_training_screen(PlanStatus.ACTIVE, week, date(2026, 9, 7))
        texts = [op.text for op in screen if isinstance(op, TextOp)]
        self.assertIn("GOAL MET", texts)
        self.assertFalse(any("TO GO" in t for t in texts))
        reward_op = next(op for op in screen if isinstance(op, TextOp) and op.text == "GOAL MET")
        self.assertEqual(reward_op.color, COLOR_REWARD)

    def test_no_text_state_word_for_behind_schedule(self) -> None:
        # Ahead/behind must be read from the bar + tick only -- no judgmental text.
        week = CurrentWeek(date(2026, 9, 7), target_hr=8.0, actual_hr=0.0, days_elapsed=5)
        screen = build_training_screen(PlanStatus.ACTIVE, week, date(2026, 9, 7))
        texts = [op.text.upper() for op in screen if isinstance(op, TextOp)]
        self.assertFalse(any("BEHIND" in t for t in texts))

    def test_bar_has_outline_fill_and_tick(self) -> None:
        week = CurrentWeek(date(2026, 9, 7), target_hr=8.0, actual_hr=4.0, days_elapsed=3)
        screen = build_training_screen(PlanStatus.ACTIVE, week, date(2026, 9, 7))
        lines = [op for op in screen if isinstance(op, LineOp)]
        # 4 outline lines + at least one fill row + one tick line
        self.assertGreaterEqual(len(lines), 6)

    def test_zero_target_rest_week_is_immediately_goal_met(self) -> None:
        week = CurrentWeek(date(2026, 9, 7), target_hr=0.0, actual_hr=0.0, days_elapsed=0)
        screen = build_training_screen(PlanStatus.ACTIVE, week, date(2026, 9, 7))
        texts = [op.text for op in screen if isinstance(op, TextOp)]
        self.assertIn("GOAL MET", texts)


class GoalScreenTests(unittest.TestCase):
    def test_none_goal_returns_empty_screen(self) -> None:
        self.assertEqual(build_goal_screen(None), [])

    def test_shows_title_and_progress(self) -> None:
        goal = Goal(
            id="g1", title="Run a marathon", progress_bar=0.62, if_then_plan="", obstacle=""
        )
        screen = build_goal_screen(goal)
        texts = [op.text for op in screen if isinstance(op, TextOp)]
        self.assertIn("Run a marathon", texts)
        self.assertIn("62% DONE", texts)

    def test_if_then_plan_and_obstacle_are_not_shown(self) -> None:
        # A single truncated line of these wasn't actionable enough to be
        # worth a row -- confirm neither ever reaches the screen.
        goal = Goal(
            id="g1",
            title="Run",
            progress_bar=0.5,
            if_then_plan="If Tue, run 5k",
            obstacle="No time either way",
        )
        screen = build_goal_screen(goal)
        joined = " ".join(op.text for op in screen if isinstance(op, TextOp))
        self.assertNotIn("If Tue", joined)
        self.assertNotIn("No time", joined)
        self.assertNotIn("IF:", joined)
        self.assertNotIn("STUCK:", joined)

    def test_shows_date_set_and_abbreviated_timeframe_when_present(self) -> None:
        goal = Goal(
            id="g1",
            title="Read 12 books",
            progress_bar=0.06,
            if_then_plan="",
            obstacle="",
            date_set="2026-08-20",
            timeframe="1 month - 1 year",
        )
        screen = build_goal_screen(goal)
        joined = "".join(op.text for op in screen if isinstance(op, TextOp))
        self.assertIn("6% SET AUG 20", joined)
        self.assertIn("TARGET 1mo-1yr", joined)

    def test_missing_date_fields_fall_back_to_plain_percent_line(self) -> None:
        goal = Goal(id="g1", title="Run", progress_bar=0.5, if_then_plan="", obstacle="")
        screen = build_goal_screen(goal)
        texts = [op.text for op in screen if isinstance(op, TextOp)]
        self.assertIn("50% DONE", texts)
        self.assertFalse(any(t.startswith("TARGET") for t in texts))

    def test_omits_target_row_when_no_timeframe(self) -> None:
        goal = Goal(id="g1", title="Run a marathon", progress_bar=0.5, if_then_plan="", obstacle="")
        screen = build_goal_screen(goal)
        self.assertEqual(len(screen), 2)

    def test_overlong_title_is_truncated_to_one_line(self) -> None:
        goal = Goal(
            id="g1",
            title="A very long goal title indeed that keeps going",
            progress_bar=0.1,
            if_then_plan="",
            obstacle="",
        )
        screen = build_goal_screen(goal)
        title_op = screen[0]
        self.assertLessEqual(len(title_op.text), 16)
        self.assertTrue(title_op.text.endswith("..."))


class NuggetScreenTests(unittest.TestCase):
    def test_none_candidate_returns_empty_screen(self) -> None:
        self.assertEqual(build_nugget_screen(None), [])

    def test_shows_feature_and_age_in_header_row(self) -> None:
        # "PAIN - 1 day ago" is exactly 16 chars -- fits without truncation,
        # so this test can assert the full header text rather than a prefix.
        candidate = ResurfaceCandidate("PAIN", "l1", "Title", "A short snippet", "1 day ago")
        screen = build_nugget_screen(candidate)
        header, snippet = screen
        self.assertEqual(header.text, "PAIN - 1 day ago")
        self.assertEqual(snippet.text, "A short snippet")

    def test_dateless_candidate_omits_age(self) -> None:
        candidate = ResurfaceCandidate("PRINCIPLES", "p1", "Title", "Snippet", None)
        screen = build_nugget_screen(candidate)
        header = screen[0]
        self.assertEqual(header.text, "PRINCIPLES")

    def test_medium_snippet_wraps_across_multiple_lines_instead_of_truncating(self) -> None:
        candidate = ResurfaceCandidate(
            "LEARNING", "l1", "Title", "A very long snippet that will not fit", "1 day ago"
        )
        screen = build_nugget_screen(candidate)
        header, *snippet_lines = screen
        self.assertGreater(len(snippet_lines), 1)
        for line in snippet_lines:
            self.assertLessEqual(len(line.text), 16)
        # Wrapping should preserve the actual words, not cut them off mid-way.
        self.assertIn("snippet", " ".join(line.text for line in snippet_lines))

    def test_long_snippet_pages_through_content_instead_of_truncating(self) -> None:
        long_snippet = " ".join(f"word{i}" for i in range(30))
        candidate = ResurfaceCandidate("LEARNING", "l1", "Title", long_snippet, "1 day ago")

        self.assertGreater(nugget_page_count(candidate), 1)

        page0 = build_nugget_screen(candidate, page=0)
        page1 = build_nugget_screen(candidate, page=1)
        header0, *lines0 = page0
        header1, *lines1 = page1

        self.assertEqual(header0.text, header1.text)  # header stays put across pages
        self.assertNotEqual([line.text for line in lines0], [line.text for line in lines1])
        for line in lines0 + lines1:
            self.assertLessEqual(len(line.text), 16)
            self.assertFalse(line.text.endswith("..."))  # nothing is cut, it's just on another page

    def test_page_count_wraps_around_out_of_range_pages(self) -> None:
        candidate = ResurfaceCandidate("LEARNING", "l1", "Title", "A short snippet", "1 day ago")
        self.assertEqual(nugget_page_count(candidate), 1)
        # Out-of-range page indices wrap rather than raising -- the render
        # loop can pass an ever-increasing counter without bounds-checking.
        self.assertEqual(
            build_nugget_screen(candidate, page=5), build_nugget_screen(candidate, page=0)
        )

    def test_page_count_is_zero_for_no_candidate(self) -> None:
        self.assertEqual(nugget_page_count(None), 0)


class TrainingScreenNoPlanTests(unittest.TestCase):
    def test_no_plan_needs_no_start_date_and_says_so(self) -> None:
        screen = build_training_screen(PlanStatus.NO_PLAN, None, None)
        texts = [op.text for op in screen if isinstance(op, TextOp)]
        self.assertEqual(texts, ["NO ACTIVE", "PLAN"])
        self.assertFalse(any(isinstance(op, LineOp) for op in screen))

    def test_not_started_without_a_start_date_raises(self) -> None:
        with self.assertRaises(ValueError):
            build_training_screen(PlanStatus.NOT_STARTED, None, None)


if __name__ == "__main__":
    unittest.main()
