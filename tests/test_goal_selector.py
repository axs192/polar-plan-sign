"""Unit tests for polar_plan_sign.learning.goal_selector (pure, no mocking)."""

import unittest
from datetime import date

from polar_plan_sign.learning.goal_models import Goal
from polar_plan_sign.learning.goal_selector import pick_goal_of_the_day

TODAY = date(2026, 6, 15)


def _goal(goal_id: str) -> Goal:
    return Goal(id=goal_id, title=f"Goal {goal_id}", progress_bar=0.5, if_then_plan="", obstacle="")


class PickGoalOfTheDayTests(unittest.TestCase):
    def test_same_day_and_goals_gives_the_same_pick(self) -> None:
        goals = [_goal("a"), _goal("b"), _goal("c")]
        first = pick_goal_of_the_day(goals, TODAY)
        second = pick_goal_of_the_day(goals, TODAY)
        self.assertEqual(first, second)

    def test_different_day_can_give_a_different_pick(self) -> None:
        goals = [_goal("a"), _goal("b"), _goal("c"), _goal("d"), _goal("e")]
        picks = {pick_goal_of_the_day(goals, date(2026, 1, d)) for d in range(1, 29)}
        self.assertGreater(len(picks), 1)

    def test_empty_goal_list_returns_none(self) -> None:
        self.assertIsNone(pick_goal_of_the_day([], TODAY))

    def test_pick_is_always_one_of_the_given_goals(self) -> None:
        goals = [_goal("a"), _goal("b")]
        picked = pick_goal_of_the_day(goals, TODAY)
        self.assertIn(picked, goals)

    def test_single_goal_is_always_picked(self) -> None:
        goals = [_goal("only")]
        self.assertEqual(pick_goal_of_the_day(goals, TODAY), goals[0])


if __name__ == "__main__":
    unittest.main()
