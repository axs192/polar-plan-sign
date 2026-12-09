# polar_plan_sign

A desk LED sign for a Raspberry Pi driving a Waveshare HUB75 RGB matrix panel (the
same panel [FlightTracker](https://github.com/ColinWaddell/FlightTracker) drives).
It rotates through two screens:

1. **This week's training** — this week's goal (planned running hours from the
   active plan in runplan), hours remaining to hit it, and a visual pace indicator
   for whether you're on track. With no active plan, or if AWS can't be reached, it
   shows "NO ACTIVE PLAN" and tries again at the next refresh.
2. **Goal of the day** — one in-progress goal from the `Learning_Application`
   Android app's Firestore data, with its concrete next action.

A third **learning nugget of the day** screen was tried and dropped -- a single short
line of a longer reflection didn't carry enough content to be worth a rotation slot. The
code (`display.layout.build_nugget_screen`, `learning.resurface`) is still there and
tested, just not wired into `cli.py`'s screen rotation.

Plans come from runplan (DynamoDB, account `runplan_dev`); exactly one plan is active at a
time. The sign keeps no state and, once set up, runs from RAM so switching it off at the
mains can't corrupt the SD card.

## Setting up and running it

**[`docs/runbook.md`](docs/runbook.md)** is the single guide: creating the credentials,
installing on the Pi, making it power-loss safe, day-to-day operation, troubleshooting,
rollback, and the configuration reference. `lessons_learnt.md` records the hardware
bring-up problems it refers to.

## Try it without any credentials

```bash
uv sync
uv run python -m polar_plan_sign --dry-run --fixtures --once
```

Logs each screen's rendered text using built-in sample data — no AWS or Firebase access
needed. Drop `--fixtures` (keeping `--dry-run --once`) to run against real data while
still rendering to the console instead of hardware; that needs the config file the runbook
sets up in `~/.config/polar-plan-sign/` (configuration and keys live outside the repo, so
pulling a fresh copy never overwrites them).

## Development

```bash
uv run python -m unittest discover       # tests
uv run ruff check .                      # lint
uv run ruff format .                     # format
uv run mypy                              # types
uv run bandit -c pyproject.toml -r src   # security
semgrep --config auto src                # security (if installed)
pre-commit install                       # run all of the above on every commit
```
