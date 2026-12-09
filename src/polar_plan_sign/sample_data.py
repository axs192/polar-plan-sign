"""Small built-in sample data for `--fixtures` dry-run mode -- no AWS/Firebase creds needed."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

SAMPLE_ACTUAL_HOURS = 1.5


def sample_runplan_sessions(today: date) -> list[dict[str, Any]]:
    """Runplan-shaped sessions for this week and next, so fixtures mode always has a live plan.

    Args:
        today: The date the sample plan is built around.

    Returns:
        Three planned running sessions this week (about 3.5 h) and two next week.
    """
    monday = today - timedelta(days=today.weekday())
    easy = [{"kind": "segment", "name": "Run", "seconds": 3600}]
    long_run = [{"kind": "segment", "name": "Long run", "seconds": 5400}]
    offsets = [(0, easy), (2, easy), (5, long_run), (7, easy), (10, long_run)]
    return [
        {
            "id": f"sample-{i}",
            "date": (monday + timedelta(days=offset)).isoformat(),
            "startTime": "07:00",
            "sport": "running",
            "name": "Sample run",
            "status": "planned",
            "version": 1,
            "steps": steps,
        }
        for i, (offset, steps) in enumerate(offsets)
    ]


SAMPLE_LEARNING: list[dict[str, Any]] = [
    {
        "id": "l1",
        "date": "2026-01-01",
        "title": "Sample learning entry",
        "what": "Learned something useful",
    },
]
SAMPLE_PAIN: list[dict[str, Any]] = []
SAMPLE_SCRUM: list[dict[str, Any]] = []
SAMPLE_PRINCIPLES: list[dict[str, Any]] = [
    {"id": "p1", "title": "Sample principle", "description": "Do the smallest useful thing first"},
]
SAMPLE_CHARACTER_TRAITS: list[dict[str, Any]] = []

SAMPLE_GOALS: list[dict[str, Any]] = [
    {
        "id": "g1",
        "title": "Run a marathon",
        "progressBar": 0.4,
        "status": "IN_PROGRESS",
        "ifThenPlan": "If it's Tuesday, run 5k",
        "obstacle": "",
    },
]
