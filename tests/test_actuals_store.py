"""Tests for actual_hours_this_week against moto's in-memory DynamoDB.

The table uses the runplan exercise-data key schema: ``uid`` + ``sk``, where ``sk`` is the
exercise's start time.
"""

import os
import unittest
from datetime import date, datetime
from decimal import Decimal
from unittest import mock

import boto3
from moto import mock_aws

from polar_plan_sign.training.actuals_store import actual_hours_this_week

TABLE = "test-exercise-data"
UID = "user-1"


def _put(uid: str, start: str, sport: str, seconds: int) -> None:
    """Stores one exercise item the way runplan's Polar ingest does."""
    boto3.resource("dynamodb").Table(TABLE).put_item(
        Item={"uid": uid, "sk": start, "sport": sport, "durationSec": Decimal(seconds)}
    )


class ActualHoursThisWeekTests(unittest.TestCase):
    def setUp(self) -> None:
        patcher = mock.patch.dict(os.environ, {"AWS_DEFAULT_REGION": "eu-west-2"})
        patcher.start()
        self.addCleanup(patcher.stop)
        aws = mock_aws()
        aws.start()
        self.addCleanup(aws.stop)
        boto3.resource("dynamodb").create_table(
            TableName=TABLE,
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

    def _hours(self) -> float:
        return actual_hours_this_week(UID, date(2026, 10, 19), datetime(2026, 10, 22, 12, 0), TABLE)

    def test_sums_running_between_week_start_and_now(self) -> None:
        _put(UID, "2026-10-20T07:00:00", "RUNNING", 3600)
        _put(UID, "2026-10-21T07:00:00", "RUNNING", 1800)
        self.assertAlmostEqual(self._hours(), 1.5)

    def test_excludes_other_weeks_other_sports_and_other_users(self) -> None:
        _put(UID, "2026-10-18T07:00:00", "RUNNING", 3600)  # last week
        _put(UID, "2026-10-23T07:00:00", "RUNNING", 3600)  # after now
        _put(UID, "2026-10-20T07:00:00", "CYCLING", 3600)
        _put("someone-else", "2026-10-20T07:00:00", "RUNNING", 3600)
        self.assertAlmostEqual(self._hours(), 0.0)


if __name__ == "__main__":
    unittest.main()
