"""Reads the active training plan from the runplan DynamoDB tables.

runplan stores a plan as a record in a *plans* table plus its dated sessions in a *sessions*
table. Exactly one plan is active at a time: a pointer item (``planId == "#active"``, with an
``activePlanId`` attribute) names it. A session has no hours field, only steps, so planned hours
are worked out from the steps.

``fetch_active_season_plan`` is the one function callers need. It hides the pointer lookup,
the paginated query, tombstones and the conversion into the weekly-hours ``SeasonPlan`` the rest
of the sign already understands. ``season_plan_from_sessions`` and ``session_hours`` are pure and
are exposed so they can be tested without DynamoDB.
"""

from __future__ import annotations

import logging
from collections import defaultdict
from collections.abc import Mapping, Sequence
from datetime import date, timedelta
from typing import Any

import boto3
from boto3.dynamodb.conditions import Attr, Key

from polar_plan_sign.training.models import SeasonPlan

logger = logging.getLogger(__name__)

_ACTIVE_POINTER = "#active"
_SECONDS_PER_HOUR = 3600


def _steps_seconds(steps: Sequence[Mapping[str, Any]]) -> float:
    """Total seconds of a step list, expanding repeats (and their ``between`` steps)."""
    total = 0.0
    for step in steps:
        if step["kind"] == "segment":
            total += float(step["seconds"])
        else:
            count = int(step["count"])
            total += count * _steps_seconds(step["steps"])
            total += (count - 1) * _steps_seconds(step.get("between", []))
    return total


def session_hours(session: Mapping[str, Any]) -> float:
    """Planned duration of one runplan session, in hours.

    Args:
        session: A runplan session. Its ``steps`` are segments (``seconds``) and repeats
            (``count`` passes of ``steps``, with ``between`` steps run between passes but not
            after the last one). Numbers may be ``Decimal``, as DynamoDB returns them.

    Returns:
        The total of every step, as a plain float number of hours.
    """
    return _steps_seconds(session["steps"]) / _SECONDS_PER_HOUR


def _monday(day: date) -> date:
    """The Monday of the week containing ``day``."""
    return day - timedelta(days=day.weekday())


def season_plan_from_sessions(sessions: Sequence[Mapping[str, Any]]) -> SeasonPlan | None:
    """Turns a plan's sessions into weekly target hours.

    Only planned running sessions count (strength sessions are not running, skipped sessions
    are not going to happen), because the sign compares the target with hours *run*.

    Args:
        sessions: Sessions of one plan, in any order, each with ``date`` (``YYYY-MM-DD``),
            ``sport``, ``status`` and ``steps``.

    Returns:
        A SeasonPlan whose week 0 is the Monday of the earliest counted session and whose
        weeks run to the last one (gap weeks are 0 hours); or None if no session counts, which
        callers treat as "no plan to show".
    """
    hours_by_monday: dict[date, float] = defaultdict(float)
    for session in sessions:
        if session["sport"] != "running" or session["status"] != "planned":
            continue
        week = _monday(date.fromisoformat(session["date"]))
        hours_by_monday[week] += session_hours(session)
    if not hours_by_monday:
        return None

    first, last = min(hours_by_monday), max(hours_by_monday)
    num_weeks = (last - first).days // 7 + 1
    weekly_hours = [hours_by_monday.get(first + timedelta(weeks=i), 0.0) for i in range(num_weeks)]
    return SeasonPlan(start_date=first, weekly_hours=weekly_hours)


def _active_plan_id(uid: str, plans_table: str) -> str | None:
    """The id of the user's active plan, or None if no plan is active."""
    table = boto3.resource("dynamodb").Table(plans_table)
    item = table.get_item(Key={"uid": uid, "planId": _ACTIVE_POINTER}).get("Item")
    if item is None:
        return None
    return str(item["activePlanId"])


def _plan_sessions(uid: str, plan_id: str, sessions_table: str) -> list[dict[str, Any]]:
    """Every live (not deleted) session of ``plan_id``, reading all pages of the query."""
    table = boto3.resource("dynamodb").Table(sessions_table)
    query: dict[str, Any] = {
        "KeyConditionExpression": Key("uid").eq(uid),
        # Deleted sessions stay as tombstones until their TTL, so they must be filtered out.
        "FilterExpression": Attr("planId").eq(plan_id)
        & (Attr("deleted").not_exists() | Attr("deleted").eq(False)),
    }
    sessions: list[dict[str, Any]] = []
    while True:
        response = table.query(**query)
        sessions.extend(item["session"] for item in response.get("Items", []))
        last_key = response.get("LastEvaluatedKey")
        if last_key is None:
            return sessions
        query["ExclusiveStartKey"] = last_key


def fetch_active_season_plan(uid: str, plans_table: str, sessions_table: str) -> SeasonPlan | None:
    """Fetches the user's active runplan plan as weekly target hours.

    Args:
        uid: The runplan user id (the Cognito ``sub``) that owns the plan.
        plans_table: Name of the DynamoDB plans table.
        sessions_table: Name of the DynamoDB sessions table.

    Returns:
        The active plan, or None if no plan is active or it has no planned running sessions.

    Raises:
        botocore.exceptions.BotoCoreError: On a connection or credential problem.
        botocore.exceptions.ClientError: If AWS rejects a call (for example access denied).
    """
    plan_id = _active_plan_id(uid, plans_table)
    if plan_id is None:
        logger.info("No active plan for uid=%s", uid)
        return None
    logger.info("Reading sessions of active plan %s from %s", plan_id, sessions_table)
    return season_plan_from_sessions(_plan_sessions(uid, plan_id, sessions_table))
