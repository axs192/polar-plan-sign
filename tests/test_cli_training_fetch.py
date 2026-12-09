"""Tests for the CLI's training-state resolution, against moto's in-memory DynamoDB.

Covers what the sign shows when the plan is there, when no plan is active, and when AWS cannot
serve the request (here: the tables do not exist, which AWS reports as a ClientError).
"""

import os
import unittest
from dataclasses import replace
from datetime import date, datetime
from decimal import Decimal
from unittest import mock

import boto3
from moto import mock_aws

from polar_plan_sign.cli import _fetch_training
from polar_plan_sign.config import Config, load_config
from polar_plan_sign.training.current_week import PlanStatus

UID = "user-1"
TODAY = date(2026, 10, 21)  # a Wednesday; its week began Monday 19 Oct
NOW = datetime(2026, 10, 21, 12, 0)


def _table(name: str, hash_key: str, range_key: str) -> None:
    """Creates a table with a string hash key and string range key."""
    boto3.resource("dynamodb").create_table(
        TableName=name,
        KeySchema=[
            {"AttributeName": hash_key, "KeyType": "HASH"},
            {"AttributeName": range_key, "KeyType": "RANGE"},
        ],
        AttributeDefinitions=[
            {"AttributeName": hash_key, "AttributeType": "S"},
            {"AttributeName": range_key, "AttributeType": "S"},
        ],
        BillingMode="PAY_PER_REQUEST",
    )


class FetchTrainingTests(unittest.TestCase):
    def setUp(self) -> None:
        patcher = mock.patch.dict(os.environ, {"AWS_DEFAULT_REGION": "eu-west-2"})
        patcher.start()
        self.addCleanup(patcher.stop)
        aws = mock_aws()
        aws.start()
        self.addCleanup(aws.stop)
        self.config: Config = replace(
            load_config(use_fixtures=True),
            runplan_uid=UID,
            plans_dynamodb_table="test-plans",
            sessions_dynamodb_table="test-sessions",
            actuals_dynamodb_table="test-exercise-data",
        )

    def _create_tables(self) -> None:
        _table(self.config.plans_dynamodb_table, "uid", "planId")
        _table(self.config.sessions_dynamodb_table, "uid", "sk")
        _table(self.config.actuals_dynamodb_table, "uid", "sk")

    def _activate_plan_with_one_two_hour_run(self) -> None:
        boto3.resource("dynamodb").Table(self.config.plans_dynamodb_table).put_item(
            Item={"uid": UID, "planId": "#active", "activePlanId": "p1"}
        )
        session = {
            "id": "a",
            "date": "2026-10-20",
            "startTime": "07:00",
            "sport": "running",
            "name": "Run",
            "status": "planned",
            "version": 1,
            "steps": [{"kind": "segment", "name": "Run", "seconds": 7200}],
        }
        boto3.resource("dynamodb").Table(self.config.sessions_dynamodb_table).put_item(
            Item={
                "uid": UID,
                "sk": "2026-10-20#a",
                "planId": "p1",
                "version": 1,
                "session": session,
            }
        )

    def test_active_plan_gives_this_weeks_target_and_actuals(self) -> None:
        self._create_tables()
        self._activate_plan_with_one_two_hour_run()
        boto3.resource("dynamodb").Table(self.config.actuals_dynamodb_table).put_item(
            Item={
                "uid": UID,
                "sk": "2026-10-20T07:00:00",
                "sport": "RUNNING",
                "durationSec": Decimal(1800),
            }
        )
        status, week, start = _fetch_training(self.config, TODAY, NOW, use_fixtures=False)
        self.assertIs(status, PlanStatus.ACTIVE)
        assert week is not None
        self.assertEqual(start, date(2026, 10, 19))
        self.assertAlmostEqual(week.target_hr, 2.0)
        self.assertAlmostEqual(week.actual_hr, 0.5)

    def test_no_active_plan_shows_the_fallback(self) -> None:
        self._create_tables()
        self.assertEqual(
            _fetch_training(self.config, TODAY, NOW, use_fixtures=False),
            (PlanStatus.NO_PLAN, None, None),
        )

    def test_aws_failure_shows_the_fallback_instead_of_crashing(self) -> None:
        # No tables exist, so the first read fails with a ClientError.
        with self.assertLogs("polar_plan_sign.cli", level="WARNING"):
            result = _fetch_training(self.config, TODAY, NOW, use_fixtures=False)
        self.assertEqual(result, (PlanStatus.NO_PLAN, None, None))

    def test_fixtures_mode_makes_no_aws_calls_and_has_an_active_plan(self) -> None:
        status, week, _ = _fetch_training(self.config, TODAY, NOW, use_fixtures=True)
        self.assertIs(status, PlanStatus.ACTIVE)
        assert week is not None
        self.assertAlmostEqual(week.target_hr, 3.5)


if __name__ == "__main__":
    unittest.main()
