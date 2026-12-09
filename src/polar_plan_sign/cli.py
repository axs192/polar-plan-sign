"""Command-line entrypoint: wires data sources, layout, and the display driver together.

This orchestration layer is deliberately thin and untested by unit tests -- every
piece of real logic it calls into (date math, parsing, selection, layout) is pure
and already covered. This module is instead verified by actually running it, per
the plan's verification steps (`--dry-run --fixtures --once`, then against real
data, then on the Pi).
"""

from __future__ import annotations

import argparse
import logging
import time
from collections.abc import Callable
from datetime import date, datetime

from botocore.exceptions import BotoCoreError, ClientError

from polar_plan_sign import sample_data
from polar_plan_sign.config import Config, load_config
from polar_plan_sign.display.console_driver import ConsoleDriver
from polar_plan_sign.display.driver import PanelDriver, render_screen
from polar_plan_sign.display.layout import Screen, build_goal_screen, build_training_screen
from polar_plan_sign.learning import goals_store
from polar_plan_sign.learning.goal_models import Goal
from polar_plan_sign.learning.goal_selector import pick_goal_of_the_day
from polar_plan_sign.scheduler import active_screens, screen_index_at
from polar_plan_sign.training import actuals_store
from polar_plan_sign.training.current_week import (
    PlanStatus,
    current_week_index,
    days_elapsed_in_week,
    resolve_plan_status,
    week_start_for_index,
)
from polar_plan_sign.training.models import CurrentWeek
from polar_plan_sign.training.runplan_store import (
    fetch_active_season_plan,
    season_plan_from_sessions,
)

logger = logging.getLogger(__name__)


def _resolve_current_week(
    plan_start: date,
    weekly_hours: list[float],
    today: date,
    fetch_actual_hours: Callable[[date], float],
) -> tuple[PlanStatus, CurrentWeek | None]:
    status = resolve_plan_status(plan_start, today, len(weekly_hours))
    if status is not PlanStatus.ACTIVE:
        return status, None

    index = current_week_index(plan_start, today, len(weekly_hours))
    if index is None:
        # Unreachable given status is ACTIVE for the same (plan_start, today, count) --
        # a RuntimeError here beats `assert` since it survives `python -O`.
        raise RuntimeError("current_week_index() returned None while plan status was ACTIVE")
    week_start = week_start_for_index(plan_start, index)
    days_elapsed = days_elapsed_in_week(week_start, today)
    return status, CurrentWeek(
        week_start, weekly_hours[index], fetch_actual_hours(week_start), days_elapsed
    )


def _fetch_training(
    config: Config, today: date, now: datetime, use_fixtures: bool
) -> tuple[PlanStatus, CurrentWeek | None, date | None]:
    """Resolve the training screen's state, degrading to NO_PLAN if the plan is unavailable.

    No plan being active, or AWS being unreachable or refusing access (for example the Wi-Fi
    is down when the sign boots), shows the "no active plan" screen and is retried at the
    next refresh instead of crashing the sign.
    """
    try:
        if use_fixtures:
            plan = season_plan_from_sessions(sample_data.sample_runplan_sessions(today))

            def fetch_actual_hours(week_start: date) -> float:
                return sample_data.SAMPLE_ACTUAL_HOURS

        else:
            plan = fetch_active_season_plan(
                config.runplan_uid, config.plans_dynamodb_table, config.sessions_dynamodb_table
            )

            def fetch_actual_hours(week_start: date) -> float:
                return actuals_store.actual_hours_this_week(
                    config.runplan_uid, week_start, now, config.actuals_dynamodb_table
                )

        if plan is None:
            return PlanStatus.NO_PLAN, None, None
        status, current_week = _resolve_current_week(
            plan.start_date, plan.weekly_hours, today, fetch_actual_hours
        )
    except (BotoCoreError, ClientError):
        logger.warning("Could not fetch the training plan; showing the fallback", exc_info=True)
        return PlanStatus.NO_PLAN, None, None
    return status, current_week, plan.start_date


def _fetch_goal(config: Config, today: date, use_fixtures: bool) -> Goal | None:
    if use_fixtures:
        goals = [
            Goal(
                id=g["id"],
                title=g["title"],
                progress_bar=g.get("progressBar", 0.0),
                if_then_plan=g.get("ifThenPlan", ""),
                obstacle=g.get("obstacle", ""),
            )
            for g in sample_data.SAMPLE_GOALS
            if g.get("status") == "IN_PROGRESS"
        ]
    else:
        goals = goals_store.fetch_in_progress_goals(
            config.firebase_uid, config.firebase_service_account_path
        )
    return pick_goal_of_the_day(goals, today)


def build_driver(config: Config, use_hardware: bool) -> PanelDriver:
    """Build the console driver for --dry-run/tests, or the real hardware driver."""
    if not use_hardware:
        return ConsoleDriver(config.panel_cols, config.panel_rows)

    from polar_plan_sign.display.rgbmatrix_driver import RGBMatrixPanelDriver

    return RGBMatrixPanelDriver(
        rows=config.panel_rows,
        cols=config.panel_cols,
        brightness=config.panel_brightness,
        gpio_slowdown=config.panel_gpio_slowdown,
        hardware_mapping=config.panel_hardware_mapping,
    )


def _build_all_screens(config: Config, use_fixtures: bool) -> list[Screen]:
    today = date.today()
    now = datetime.now()

    status, current_week, plan_start_date = _fetch_training(config, today, now, use_fixtures)
    training_screen = build_training_screen(status, current_week, plan_start_date)
    goal_screen = build_goal_screen(_fetch_goal(config, today, use_fixtures))
    # No nugget/learning screen -- it didn't carry enough content to be worth a page.
    return active_screens(training_screen, goal_screen, [])


def run_once(config: Config, driver: PanelDriver, use_fixtures: bool) -> None:
    """Fetch fresh data, build every active screen, and render each of them once."""
    for screen in _build_all_screens(config, use_fixtures):
        render_screen(driver, screen)


def run_forever(config: Config, driver: PanelDriver, use_fixtures: bool) -> None:
    """Rotate through the active screens indefinitely, refreshing data periodically.

    Only re-renders when the active screen actually changes (a page transition,
    or fresh data just arrived) rather than redrawing the same frame every poll
    tick -- avoids needless repeated hardware writes for content that hasn't
    changed.
    """
    screens = _build_all_screens(config, use_fixtures)
    last_fetch = time.monotonic()
    rotation_start = time.monotonic()
    last_rendered_index: int | None = None

    while True:
        now_monotonic = time.monotonic()
        if now_monotonic - last_fetch >= config.refresh_interval_seconds:
            screens = _build_all_screens(config, use_fixtures)
            last_fetch = now_monotonic
            last_rendered_index = None  # force a redraw with the fresh data

        elapsed = now_monotonic - rotation_start
        index = screen_index_at(elapsed, config.page_duration_seconds, len(screens))
        if index != last_rendered_index:
            render_screen(driver, screens[index])
            last_rendered_index = index
        time.sleep(min(config.page_duration_seconds, 1.0))


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="polar_plan_sign")
    parser.add_argument(
        "--dry-run", action="store_true", help="Render to the console instead of real hardware"
    )
    parser.add_argument(
        "--once", action="store_true", help="Build and render each active screen once, then exit"
    )
    parser.add_argument(
        "--fixtures", action="store_true", help="Use built-in sample data instead of AWS/Firebase"
    )
    parser.add_argument("--log-level", default="INFO")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    """CLI entrypoint: `python -m polar_plan_sign [--dry-run] [--once] [--fixtures]`."""
    args = _parse_args(argv)
    logging.basicConfig(
        level=args.log_level.upper(), format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )

    config = load_config(use_fixtures=args.fixtures)
    driver = build_driver(config, use_hardware=not args.dry_run)

    if args.once:
        run_once(config, driver, args.fixtures)
    else:
        run_forever(config, driver, args.fixtures)
