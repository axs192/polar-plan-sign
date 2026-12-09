"""Reads real completed-run hours from runplan's exercise-data DynamoDB table.

The table is keyed ``uid`` + ``sk``, where ``sk`` is the exercise's start time
(``"%Y-%m-%dT%H:%M:%S"``), so a week is one range query. Each item has ``sport`` (e.g.
``"RUNNING"``) and ``durationSec`` (seconds). This project does not import runplan's code.

Only ``actual_hours_this_week`` touches the external boundary (DynamoDB);
``sum_actual_hours`` is pure and unit-tested directly.
"""

from __future__ import annotations

import logging
from datetime import date, datetime
from typing import Any

import boto3
from boto3.dynamodb.conditions import Key

logger = logging.getLogger(__name__)

_DATE_FORMAT = "%Y-%m-%dT%H:%M:%S"


def sum_actual_hours(records: list[dict[str, Any]]) -> float:
    """Sum the running duration of a list of exercise records into hours.

    Args:
        records: Raw ``exercise_data`` items, as returned by a DynamoDB query.

    Returns:
        Total hours spent running across the given records, as a plain ``float``.
        Non-running records are ignored; a missing ``durationSec`` counts as 0.
    """
    # boto3's DynamoDB resource returns numeric attributes as decimal.Decimal
    # (to preserve precision) -- cast each value to float immediately so
    # the result is never a Decimal mixed with float target/expected hours
    # elsewhere in the training screen's math.
    total_seconds = sum(
        float(record.get("durationSec") or 0)
        for record in records
        if record.get("sport") == "RUNNING"
    )
    return total_seconds / 3600


def actual_hours_this_week(
    uid: str,
    week_start: date,
    now: datetime,
    table_name: str,
) -> float:
    """Query real completed-run hours for the current week, from `week_start` to `now`.

    Args:
        uid: The runplan user id whose records to query.
        week_start: The Monday the current week began.
        now: The current date/time (the query's upper bound).
        table_name: The DynamoDB table holding exercise records.

    Returns:
        Total hours actually run so far this week.
    """
    table = boto3.resource("dynamodb").Table(table_name)

    start = datetime.combine(week_start, datetime.min.time())
    logger.info("Querying %s actuals for uid=%s from %s to %s", table_name, uid, start, now)
    response = table.query(
        KeyConditionExpression=Key("uid").eq(uid)
        & Key("sk").between(start.strftime(_DATE_FORMAT), now.strftime(_DATE_FORMAT))
    )
    records: list[dict[str, Any]] = response.get("Items", [])
    return sum_actual_hours(records)
