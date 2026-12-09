"""Tests for polar_plan_sign.training.runplan_store.

The pure parts (hours from steps, weekly bucketing) run on a real runplan sample plan
(tests/fixtures/runplan_week.json). The DynamoDB boundary runs real boto3 calls against moto's
in-memory DynamoDB, with tables created using the same key schema as the runplan Terraform.
"""

import json
import os
import unittest
from datetime import date
from pathlib import Path
from typing import Any
from unittest import mock

import boto3
from moto import mock_aws

from polar_plan_sign.training.runplan_store import (
    fetch_active_season_plan,
    season_plan_from_sessions,
    session_hours,
)

FIXTURE_PATH = Path(__file__).parent / "fixtures" / "runplan_week.json"
UID = "user-1"
PLANS = "test-plans"
SESSIONS = "test-sessions"


def _session(
    day: str,
    steps: list[dict[str, Any]],
    *,
    sport: str = "running",
    status: str = "planned",
    session_id: str = "s",
) -> dict[str, Any]:
    """Builds a minimal runplan session."""
    return {
        "id": session_id,
        "date": day,
        "startTime": "07:00",
        "sport": sport,
        "name": "Run",
        "status": status,
        "version": 1,
        "steps": steps,
    }


def _segment(seconds: int) -> dict[str, Any]:
    """Builds a plain segment step."""
    return {"kind": "segment", "name": "Run", "seconds": seconds}


class SessionHoursTests(unittest.TestCase):
    def test_sums_segments(self) -> None:
        session = _session("2026-10-20", [_segment(1800), _segment(1800)])
        self.assertAlmostEqual(session_hours(session), 1.0)

    def test_repeat_multiplies_its_steps(self) -> None:
        repeat = {"kind": "repeat", "count": 4, "steps": [_segment(240)]}
        self.assertAlmostEqual(session_hours(_session("2026-10-20", [repeat])), 960 / 3600)

    def test_between_runs_one_fewer_time_than_the_passes(self) -> None:
        repeat = {
            "kind": "repeat",
            "count": 4,
            "steps": [_segment(240)],
            "between": [_segment(180)],
        }
        self.assertAlmostEqual(
            session_hours(_session("2026-10-20", [repeat])), (4 * 240 + 3 * 180) / 3600
        )

    def test_nested_repeats(self) -> None:
        inner = {"kind": "repeat", "count": 3, "steps": [_segment(60)]}
        outer = {"kind": "repeat", "count": 2, "steps": [inner, _segment(30)]}
        self.assertAlmostEqual(session_hours(_session("2026-10-20", [outer])), 2 * 210 / 3600)

    def test_accepts_decimal_seconds_as_dynamodb_returns_them(self) -> None:
        from decimal import Decimal

        step = {"kind": "segment", "name": "Run", "seconds": Decimal("3600")}
        self.assertAlmostEqual(session_hours(_session("2026-10-20", [step])), 1.0)


class SeasonPlanFromSessionsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.sample = json.loads(FIXTURE_PATH.read_text())["sessions"]

    def test_sample_week_starts_on_its_monday_and_skips_skipped_sessions(self) -> None:
        plan = season_plan_from_sessions(self.sample)
        assert plan is not None
        self.assertEqual(plan.start_date, date(2026, 10, 19))
        # 2700 + 3300 + 2100 planned seconds; the fourth session is skipped.
        self.assertEqual(len(plan.weekly_hours), 1)
        self.assertAlmostEqual(plan.weekly_hours[0], 8100 / 3600)

    def test_strength_sessions_do_not_count(self) -> None:
        sessions = [
            _session("2026-10-20", [_segment(3600)]),
            _session("2026-10-21", [_segment(3600)], sport="strength"),
        ]
        plan = season_plan_from_sessions(sessions)
        assert plan is not None
        self.assertAlmostEqual(plan.weekly_hours[0], 1.0)

    def test_gap_weeks_are_zero_and_the_plan_runs_to_the_last_session(self) -> None:
        sessions = [
            _session("2026-10-20", [_segment(3600)]),  # week of Mon 19 Oct
            _session("2026-11-03", [_segment(7200)]),  # week of Mon 2 Nov
        ]
        plan = season_plan_from_sessions(sessions)
        assert plan is not None
        self.assertEqual(plan.start_date, date(2026, 10, 19))
        self.assertEqual(plan.weekly_hours, [1.0, 0.0, 2.0])

    def test_sessions_in_any_order(self) -> None:
        plan = season_plan_from_sessions(list(reversed(self.sample)))
        assert plan is not None
        self.assertEqual(plan.start_date, date(2026, 10, 19))

    def test_sunday_belongs_to_the_week_that_began_on_the_preceding_monday(self) -> None:
        plan = season_plan_from_sessions([_session("2026-10-25", [_segment(3600)])])
        assert plan is not None
        self.assertEqual(plan.start_date, date(2026, 10, 19))

    def test_no_sessions_means_no_plan(self) -> None:
        self.assertIsNone(season_plan_from_sessions([]))

    def test_only_unplannable_sessions_means_no_plan(self) -> None:
        sessions = [_session("2026-10-20", [_segment(3600)], status="skipped")]
        self.assertIsNone(season_plan_from_sessions(sessions))


def _create_tables() -> None:
    """Creates the plans and sessions tables with the runplan key schema."""
    dynamodb = boto3.resource("dynamodb")
    dynamodb.create_table(
        TableName=PLANS,
        KeySchema=[
            {"AttributeName": "uid", "KeyType": "HASH"},
            {"AttributeName": "planId", "KeyType": "RANGE"},
        ],
        AttributeDefinitions=[
            {"AttributeName": "uid", "AttributeType": "S"},
            {"AttributeName": "planId", "AttributeType": "S"},
        ],
        BillingMode="PAY_PER_REQUEST",
    )
    dynamodb.create_table(
        TableName=SESSIONS,
        KeySchema=[
            {"AttributeName": "uid", "KeyType": "HASH"},
            {"AttributeName": "sk", "KeyType": "RANGE"},
        ],
        AttributeDefinitions=[
            {"AttributeName": "uid", "AttributeType": "S"},
            {"AttributeName": "sk", "AttributeType": "S"},
        ],
        BillingMode="PAY_PER_REQUEST",
    )


def _put_session(
    plan_id: str, session: dict[str, Any], uid: str = UID, *, deleted: bool = False
) -> None:
    """Stores one session the way runplan's plans-api does."""
    item: dict[str, Any] = {
        "uid": uid,
        "sk": f"{session['date']}#{session['id']}",
        "planId": plan_id,
        "version": 1,
        "session": session,
    }
    if deleted:
        item["deleted"] = True
    boto3.resource("dynamodb").Table(SESSIONS).put_item(Item=item)


def _activate(plan_id: str, uid: str = UID) -> None:
    """Writes the "#active" pointer item naming `plan_id`."""
    boto3.resource("dynamodb").Table(PLANS).put_item(
        Item={"uid": uid, "planId": "#active", "activePlanId": plan_id}
    )


class FetchActiveSeasonPlanTests(unittest.TestCase):
    def setUp(self) -> None:
        env = {"AWS_DEFAULT_REGION": "eu-west-2"}
        patcher = mock.patch.dict(os.environ, env)
        patcher.start()
        self.addCleanup(patcher.stop)
        aws = mock_aws()
        aws.start()
        self.addCleanup(aws.stop)
        _create_tables()

    def _fetch(self) -> Any:
        return fetch_active_season_plan(UID, PLANS, SESSIONS)

    def test_no_active_pointer_means_no_plan(self) -> None:
        _put_session("p1", _session("2026-10-20", [_segment(3600)]))
        self.assertIsNone(self._fetch())

    def test_reads_the_sessions_of_the_active_plan(self) -> None:
        _activate("p1")
        _put_session("p1", _session("2026-10-20", [_segment(3600)], session_id="a"))
        _put_session("p1", _session("2026-10-22", [_segment(1800)], session_id="b"))
        plan = self._fetch()
        self.assertEqual(plan.start_date, date(2026, 10, 19))
        self.assertAlmostEqual(plan.weekly_hours[0], 1.5)

    def test_ignores_sessions_of_other_plans(self) -> None:
        _activate("p1")
        _put_session("p1", _session("2026-10-20", [_segment(3600)], session_id="a"))
        _put_session("draft", _session("2026-10-21", [_segment(7200)], session_id="b"))
        self.assertAlmostEqual(self._fetch().weekly_hours[0], 1.0)

    def test_ignores_deleted_sessions(self) -> None:
        _activate("p1")
        _put_session("p1", _session("2026-10-20", [_segment(3600)], session_id="a"))
        _put_session("p1", _session("2026-10-21", [_segment(7200)], session_id="b"), deleted=True)
        self.assertAlmostEqual(self._fetch().weekly_hours[0], 1.0)

    def test_ignores_other_users(self) -> None:
        _activate("p1")
        _put_session("p1", _session("2026-10-20", [_segment(3600)]), uid="someone-else")
        self.assertIsNone(self._fetch())

    def test_active_plan_with_no_sessions_means_no_plan(self) -> None:
        _activate("p1")
        self.assertIsNone(self._fetch())

    def test_reads_every_page_of_sessions(self) -> None:
        _activate("p1")
        # Big descriptions push the query past DynamoDB's 1 MB page limit.
        padding = "x" * 3000
        for i in range(400):
            day = date.fromordinal(date(2026, 10, 19).toordinal() + i % 7)
            session = _session(day.isoformat(), [_segment(3600)], session_id=f"s{i}")
            session["description"] = padding
            _put_session("p1", session)
        self.assertAlmostEqual(self._fetch().weekly_hours[0], 400.0)


if __name__ == "__main__":
    unittest.main()
