"""Environment-variable configuration, os.getenv-with-defaults style.

Matches the plain config pattern already used elsewhere in the user's RPi
display projects (see train-departure-display/src/config.py) rather than
introducing a new configuration framework.
"""

from __future__ import annotations

import os
from dataclasses import dataclass


def _get_int(name: str, default: int) -> int:
    return int(os.getenv(name, str(default)))


def _get_float(name: str, default: float) -> float:
    return float(os.getenv(name, str(default)))


@dataclass(frozen=True)
class Config:
    """All runtime configuration for the sign, loaded once at startup."""

    plans_dynamodb_table: str
    sessions_dynamodb_table: str
    actuals_dynamodb_table: str
    runplan_uid: str

    firebase_service_account_path: str
    firebase_uid: str

    panel_rows: int
    panel_cols: int
    panel_brightness: int
    panel_gpio_slowdown: int
    panel_hardware_mapping: str

    refresh_interval_seconds: float
    page_duration_seconds: float
    log_level: str


def load_config(use_fixtures: bool = False) -> Config:
    """Load configuration from environment variables.

    Args:
        use_fixtures: When True (the CLI's `--fixtures` flag), the fields that
            only matter for real AWS/Firebase calls (DynamoDB table names, runplan
            user id, Firebase identifiers) fall back to harmless placeholders
            instead of being required -- fixtures mode never reads them.

    Returns:
        The loaded Config.

    Raises:
        KeyError: If a required environment variable is not set and
            `use_fixtures` is False.
    """
    identity_default = "unused-in-fixtures-mode" if use_fixtures else None

    def _required(name: str) -> str:
        if identity_default is not None:
            return os.getenv(name, identity_default)
        return os.environ[name]

    return Config(
        # No defaults: the table names are deliberately kept out of the (public) repo and
        # come from the out-of-repo env file.
        plans_dynamodb_table=_required("PLANS_DYNAMODB_TABLE"),
        sessions_dynamodb_table=_required("SESSIONS_DYNAMODB_TABLE"),
        actuals_dynamodb_table=_required("ACTUALS_DYNAMODB_TABLE"),
        runplan_uid=_required("RUNPLAN_UID"),
        firebase_service_account_path=_required("FIREBASE_SERVICE_ACCOUNT_PATH"),
        firebase_uid=_required("FIREBASE_UID"),
        panel_rows=_get_int("PANEL_ROWS", 32),
        panel_cols=_get_int("PANEL_COLS", 64),
        panel_brightness=_get_int("PANEL_BRIGHTNESS", 50),
        panel_gpio_slowdown=_get_int("PANEL_GPIO_SLOWDOWN", 1),
        panel_hardware_mapping=os.getenv("PANEL_HARDWARE_MAPPING", "adafruit-hat"),
        refresh_interval_seconds=_get_float("REFRESH_INTERVAL_SECONDS", 1800),
        page_duration_seconds=_get_float("PAGE_DURATION_SECONDS", 7),
        log_level=os.getenv("LOG_LEVEL", "INFO"),
    )
