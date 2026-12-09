"""Unit tests for polar_plan_sign.learning.resurface (pure, no mocking)."""

import unittest
from datetime import date

from polar_plan_sign.learning.models import ResurfaceCandidate
from polar_plan_sign.learning.resurface import build_candidates, pick_nugget

TODAY = date(2026, 6, 15)


class BuildCandidatesTests(unittest.TestCase):
    def test_past_dated_entries_are_eligible(self) -> None:
        learning = [{"id": "l1", "date": "2026-06-01", "title": "T", "what": "W"}]
        candidates = build_candidates(learning, [], [], [], [], TODAY)
        self.assertEqual(len(candidates), 1)
        self.assertEqual(candidates[0].feature, "LEARNING")
        self.assertEqual(candidates[0].age_label, "14 days ago")

    def test_future_dated_entries_are_excluded(self) -> None:
        learning = [{"id": "l1", "date": "2026-06-16", "title": "T", "what": "W"}]
        candidates = build_candidates(learning, [], [], [], [], TODAY)
        self.assertEqual(candidates, [])

    def test_todays_own_entry_is_excluded(self) -> None:
        learning = [{"id": "l1", "date": TODAY.isoformat(), "title": "T", "what": "W"}]
        candidates = build_candidates(learning, [], [], [], [], TODAY)
        self.assertEqual(candidates, [])

    def test_entry_with_empty_snippet_is_excluded(self) -> None:
        # Real data has entries with a title but no body text -- these aren't a
        # useful reflection prompt, so they're excluded rather than shown blank.
        learning = [{"id": "l1", "date": "2026-06-01", "title": "T", "what": ""}]
        whitespace_only = [{"id": "l2", "date": "2026-06-01", "title": "T", "what": "   "}]
        self.assertEqual(build_candidates(learning, [], [], [], [], TODAY), [])
        self.assertEqual(build_candidates(whitespace_only, [], [], [], [], TODAY), [])

    def test_principles_have_no_date_and_are_always_eligible(self) -> None:
        principles = [{"id": "p1", "title": "Title", "description": "Desc"}]
        candidates = build_candidates([], [], [], principles, [], TODAY)
        self.assertEqual(len(candidates), 1)
        self.assertEqual(candidates[0].feature, "PRINCIPLES")
        self.assertIsNone(candidates[0].age_label)
        self.assertEqual(candidates[0].snippet, "Desc")

    def test_principle_with_empty_description_is_excluded(self) -> None:
        principles = [{"id": "p1", "title": "Title", "description": ""}]
        self.assertEqual(build_candidates([], [], [], principles, [], TODAY), [])

    def test_character_traits_have_no_date_and_are_always_eligible(self) -> None:
        traits = [{"id": "c1", "title": "Discipline"}]
        candidates = build_candidates([], [], [], [], traits, TODAY)
        self.assertEqual(len(candidates), 1)
        self.assertEqual(candidates[0].feature, "CHARACTER")
        self.assertIn("Discipline", candidates[0].snippet)

    def test_character_trait_prompt_is_stable_for_the_same_day(self) -> None:
        traits = [{"id": "c1", "title": "Discipline"}]
        first = build_candidates([], [], [], [], traits, TODAY)[0].snippet
        second = build_candidates([], [], [], [], traits, TODAY)[0].snippet
        self.assertEqual(first, second)

    def test_pain_and_scrum_use_the_what_field(self) -> None:
        pain = [{"id": "pa1", "date": "2026-06-01", "title": "T", "what": "pain-what"}]
        scrum = [{"id": "sc1", "date": "2026-06-01", "title": "T", "what": "scrum-what"}]
        candidates = build_candidates([], pain, scrum, [], [], TODAY)
        by_feature = {c.feature: c.snippet for c in candidates}
        self.assertEqual(by_feature["PAIN"], "pain-what")
        self.assertEqual(by_feature["SCRUM"], "scrum-what")


class PickNuggetTests(unittest.TestCase):
    def _candidates(self) -> list[ResurfaceCandidate]:
        return [
            ResurfaceCandidate("LEARNING", "z-id", "A", "snippet-a", "1 day ago"),
            ResurfaceCandidate("PRINCIPLES", "a-id", "B", "snippet-b", None),
            ResurfaceCandidate("PAIN", "m-id", "C", "snippet-c", "2 days ago"),
        ]

    def test_same_day_and_candidates_gives_the_same_pick(self) -> None:
        candidates = self._candidates()
        first = pick_nugget(candidates, TODAY)
        second = pick_nugget(candidates, TODAY)
        self.assertEqual(first, second)

    def test_different_day_can_give_a_different_pick(self) -> None:
        candidates = self._candidates()
        picks = {pick_nugget(candidates, date(2026, 1, d)) for d in range(1, 29)}
        self.assertGreater(len(picks), 1)

    def test_empty_candidates_returns_none(self) -> None:
        self.assertIsNone(pick_nugget([], TODAY))

    def test_pick_is_always_one_of_the_given_candidates(self) -> None:
        candidates = self._candidates()
        picked = pick_nugget(candidates, TODAY)
        self.assertIn(picked, candidates)


if __name__ == "__main__":
    unittest.main()
