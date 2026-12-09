"""Fetches in-progress goals from Firestore (external boundary)."""

from __future__ import annotations

import logging

from polar_plan_sign.learning.firestore_store import fetch_collection
from polar_plan_sign.learning.goal_models import Goal

logger = logging.getLogger(__name__)

_IN_PROGRESS = "IN_PROGRESS"


def fetch_in_progress_goals(uid: str, service_account_path: str) -> list[Goal]:
    """Fetch in-progress goals from the `goals` Firestore collection.

    Args:
        uid: The Firebase Auth uid whose goals to read.
        service_account_path: Path to the Firebase Admin SDK service-account JSON key.

    Returns:
        Goals whose `status` field is "IN_PROGRESS" (the Kotlin `GoalStatus` enum's
        default Firestore serialization is its member name -- verify this against a
        real document during the first dry-run against live data).
    """
    logger.info("Fetching in-progress goals for uid=%s", uid)
    raw_goals = fetch_collection(uid, "goals", service_account_path)
    return [
        Goal(
            id=goal["id"],
            title=goal.get("title", ""),
            progress_bar=float(goal.get("progressBar", 0.0)),
            if_then_plan=goal.get("ifThenPlan", ""),
            obstacle=goal.get("obstacle", ""),
            date_set=goal.get("date", ""),
            timeframe=goal.get("dateRange", ""),
        )
        for goal in raw_goals
        if goal.get("status", _IN_PROGRESS) == _IN_PROGRESS
    ]
