"""Tests for polar_plan_sign.config.load_config's handling of the DynamoDB table names.

The names are deliberately not in the (public) repo: there are no defaults, so they have to
come from the environment, which on the Pi is the out-of-repo env file.
"""

import os
import unittest
from unittest import mock

from polar_plan_sign.config import load_config

REQUIRED = {
    "PLANS_DYNAMODB_TABLE": "my-plans",
    "SESSIONS_DYNAMODB_TABLE": "my-sessions",
    "ACTUALS_DYNAMODB_TABLE": "my-actuals",
    "RUNPLAN_UID": "user-1",
    "FIREBASE_SERVICE_ACCOUNT_PATH": "/some/key.json",
    "FIREBASE_UID": "fb-1",
}


class LoadConfigTableNameTests(unittest.TestCase):
    def _load(self, env: dict[str, str], *, use_fixtures: bool = False):  # noqa: ANN202
        with mock.patch.dict(os.environ, env, clear=True):
            return load_config(use_fixtures=use_fixtures)

    def test_table_names_come_from_the_environment(self) -> None:
        config = self._load(REQUIRED)
        self.assertEqual(config.plans_dynamodb_table, "my-plans")
        self.assertEqual(config.sessions_dynamodb_table, "my-sessions")
        self.assertEqual(config.actuals_dynamodb_table, "my-actuals")

    def test_each_table_name_is_required(self) -> None:
        for name in ("PLANS_DYNAMODB_TABLE", "SESSIONS_DYNAMODB_TABLE", "ACTUALS_DYNAMODB_TABLE"):
            with self.subTest(missing=name):
                env = {k: v for k, v in REQUIRED.items() if k != name}
                with self.assertRaises(KeyError):
                    self._load(env)

    def test_fixtures_mode_needs_no_table_names(self) -> None:
        config = self._load({}, use_fixtures=True)
        self.assertTrue(config.plans_dynamodb_table)
        self.assertTrue(config.sessions_dynamodb_table)
        self.assertTrue(config.actuals_dynamodb_table)


if __name__ == "__main__":
    unittest.main()
