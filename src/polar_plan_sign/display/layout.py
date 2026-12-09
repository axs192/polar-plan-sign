"""Builds each screen's draw operations, hardware-agnostic and pure.

Colors and copy are chosen per the plan's Behavioral design principles: no
shame-based framing (no "BEHIND" text, no red-for-failure), the dominant
training-screen number is hours *remaining* (goal-gradient effect), and
hitting the goal gets a distinct positive "GOAL MET" state rather than going
silent on success.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

from polar_plan_sign.display.fonts import FONT_LABEL, FONT_LARGE, FONT_SMALL
from polar_plan_sign.learning.goal_models import Goal
from polar_plan_sign.learning.models import ResurfaceCandidate
from polar_plan_sign.training.current_week import PlanStatus
from polar_plan_sign.training.models import CurrentWeek

Color = tuple[int, int, int]

COLOR_TEXT = (215, 225, 255)  # soft pale blue-white -- pure white (255,255,255) reads as
# harsh/glaring at close range on this panel; kept visually distinct from the
# amber tick and green reward below so nothing else is mistaken for body text.
COLOR_LABEL = (100, 110, 140)  # dim, for structural words (AIM/DONE/TARGET/SET/IF/STUCK/TO GO)
# so the eye lands on the bright COLOR_TEXT values next to them, not the labels.
COLOR_TIME = (255, 225, 40)  # yellow, for the training screen's hour/minute values specifically --
# kept more purely yellow (less orange) than COLOR_TICK below so the two don't blur together.
COLOR_BAR_OUTLINE = (90, 90, 90)
COLOR_BAR_FILL = (70, 200, 110)  # green -- actual progress completed so far
COLOR_TICK = (255, 90, 170)  # pink marker for "where you should be at an even pace today",
# kept a clearly different hue from the green fill so the two don't blur together
COLOR_REWARD = (60, 200, 100)  # the one "good news" color, used only for GOAL MET


@dataclass(frozen=True)
class TextOp:
    x: int
    y: int
    text: str
    color: Color
    font: str


@dataclass(frozen=True)
class LineOp:
    x0: int
    y0: int
    x1: int
    y1: int
    color: Color


Screen = list[TextOp | LineOp]

_WIDTH = 64
_HEIGHT = 32
_BAR_X0 = 2
_BAR_X1 = 61
_BAR_Y0 = 13
_BAR_Y1 = 22

_SMALL_CHAR_WIDTH = 4  # FONT_SMALL ("4x6") is a fixed-width BDF font, 4px per glyph
_LABEL_CHAR_WIDTH = 5  # FONT_LABEL ("5x7") is fixed-width too, 5px per glyph


def _after(x: int, text: str, char_width: int = _SMALL_CHAR_WIDTH) -> int:
    """The x-coordinate immediately after `text` if drawn at `x`.

    Used to place a second, differently-colored TextOp directly following a
    first one on the same line (e.g. a dim label then a bright value). Pass
    `char_width=_LABEL_CHAR_WIDTH` if the first op used FONT_LABEL rather
    than the default FONT_SMALL.
    """
    return x + len(text) * char_width


def _truncate(text: str, max_chars: int) -> str:
    """Truncate `text` to `max_chars`, adding "..." if it was cut short."""
    if len(text) <= max_chars:
        return text
    if max_chars <= 3:
        return text[:max_chars]
    return text[: max_chars - 3] + "..."


def _wrap_all(text: str, max_chars: int) -> list[str]:
    """Word-wrap `text` into lines of `max_chars`, with no limit on line count.

    A single word longer than `max_chars` is hard-split.
    """
    lines: list[str] = []
    current = ""
    for word in text.split():
        candidate = f"{current} {word}".strip()
        if len(candidate) <= max_chars:
            current = candidate
            continue
        if current:
            lines.append(current)
        current = word
        while len(current) > max_chars:
            lines.append(current[:max_chars])
            current = current[max_chars:]
    if current:
        lines.append(current)
    return lines


def _wrap_lines(text: str, max_chars: int, max_lines: int) -> list[str]:
    """Word-wrap `text` into at most `max_lines` lines of `max_chars` each.

    If the wrapped text overflows `max_lines`, the last visible line is
    truncated with "..." (via `_truncate`) so it's clear more content was
    cut, rather than silently dropping it. For paged/scrolling content where
    nothing should be dropped, use `_paginate` instead.
    """
    lines = _wrap_all(text, max_chars)
    if len(lines) <= max_lines:
        return lines
    visible, overflow = lines[:max_lines], lines[max_lines:]
    visible[-1] = _truncate(f"{visible[-1]} {' '.join(overflow)}", max_chars)
    return visible


def _paginate(text: str, max_chars: int, lines_per_page: int) -> list[list[str]]:
    """Word-wrap `text` and split it into pages of `lines_per_page` lines each.

    Unlike `_wrap_lines`, nothing is truncated -- the last page is just
    shorter if the text doesn't fill it. Always returns at least one
    (possibly empty) page so callers don't need to special-case empty text.
    """
    lines = _wrap_all(text, max_chars)
    if not lines:
        return [[]]
    return [lines[i : i + lines_per_page] for i in range(0, len(lines), lines_per_page)]


def _format_hours(hours: float) -> str:
    """Format decimal hours as e.g. "2h 24m", "3h", or "45m" -- friendlier than "2.4H"."""
    total_minutes = round(hours * 60)
    h, m = divmod(total_minutes, 60)
    if h and m:
        return f"{h}h {m}m"
    if h:
        return f"{h}h"
    return f"{m}m"


def _format_date_set(date_set: str) -> str:
    """Format an ISO date string as e.g. "AUG 20" (no year -- rarely needed here).

    Returns "" if `date_set` is empty or not a valid ISO date, so callers can
    treat it the same as "field not set" rather than showing garbage.
    """
    if not date_set:
        return ""
    try:
        parsed = date.fromisoformat(date_set)
    except ValueError:
        return ""
    return parsed.strftime("%b %d").upper()


_TIMEFRAME_ABBREVIATIONS = [
    (re.compile(r"\bweeks?\b", re.IGNORECASE), "wk"),
    (re.compile(r"\bmonths?\b", re.IGNORECASE), "mo"),
    (re.compile(r"\byears?\b", re.IGNORECASE), "yr"),
    (re.compile(r"\bdays?\b", re.IGNORECASE), "d"),
    (re.compile(r"\s*-\s*"), "-"),
    (re.compile(r"\s+"), ""),
]


def _abbreviate_timeframe(timeframe: str) -> str:
    """Compress a free-text horizon bucket like "1 month - 1 year" to "1mo-1yr".

    The app's timeframe buckets aren't a fixed enum this codebase can rely on,
    so this abbreviates known unit words and otherwise leaves text as-is --
    an unrecognized bucket just doesn't get shorter, it doesn't break.
    """
    result = timeframe
    for pattern, replacement in _TIMEFRAME_ABBREVIATIONS:
        result = pattern.sub(replacement, result)
    return result


def _fill_fraction(current_week: CurrentWeek) -> float:
    if current_week.target_hr <= 0:
        return 1.0
    return min(current_week.actual_hr / current_week.target_hr, 1.0)


def _pace_fraction(current_week: CurrentWeek) -> float:
    if current_week.target_hr <= 0:
        return 1.0
    expected = current_week.target_hr * current_week.days_elapsed / 7
    return min(expected / current_week.target_hr, 1.0)


def _bar_ops(current_week: CurrentWeek) -> Screen:
    ops: Screen = [
        LineOp(_BAR_X0, _BAR_Y0, _BAR_X1, _BAR_Y0, COLOR_BAR_OUTLINE),
        LineOp(_BAR_X0, _BAR_Y1, _BAR_X1, _BAR_Y1, COLOR_BAR_OUTLINE),
        LineOp(_BAR_X0, _BAR_Y0, _BAR_X0, _BAR_Y1, COLOR_BAR_OUTLINE),
        LineOp(_BAR_X1, _BAR_Y0, _BAR_X1, _BAR_Y1, COLOR_BAR_OUTLINE),
    ]

    interior_width = _BAR_X1 - _BAR_X0 - 1
    fill_width = round(interior_width * _fill_fraction(current_week))
    if fill_width > 0:
        fill_x1 = _BAR_X0 + fill_width
        for y in range(_BAR_Y0 + 1, _BAR_Y1):
            ops.append(LineOp(_BAR_X0 + 1, y, fill_x1, y, COLOR_BAR_FILL))

    # The tick marks "where you should be today at an even pace" -- rendered
    # taller than the bar itself (a marker poking through, not a bar segment)
    # so it doesn't read as just another fill boundary next to COLOR_BAR_FILL.
    tick_x = _BAR_X0 + 1 + round(interior_width * _pace_fraction(current_week))
    ops.append(LineOp(tick_x, _BAR_Y0 - 2, tick_x, _BAR_Y1 + 2, COLOR_TICK))

    return ops


def build_training_screen(
    status: PlanStatus,
    current_week: CurrentWeek | None,
    plan_start_date: date | None,
) -> Screen:
    """Build the this-week training screen: goal -> gap -> on-track pace.

    Args:
        status: Whether there is no plan, it hasn't started yet, is exhausted, or is active.
        current_week: The current week's target/actual/pace, required (and only
            meaningful) when `status` is ACTIVE.
        plan_start_date: The plan's start date, shown in the NOT_STARTED state. None when
            there is no plan.

    Returns:
        The screen's draw operations.

    Raises:
        ValueError: If `status` is ACTIVE without `current_week`, or NOT_STARTED without
            `plan_start_date`.
    """
    if status is PlanStatus.NO_PLAN:
        return [
            TextOp(2, 8, "NO ACTIVE", COLOR_TEXT, FONT_LARGE),
            TextOp(2, 20, "PLAN", COLOR_TEXT, FONT_LARGE),
        ]

    if status is PlanStatus.NOT_STARTED:
        if plan_start_date is None:
            raise ValueError("build_training_screen: status is NOT_STARTED but no start date")
        return [
            TextOp(2, 8, "PLAN STARTS", COLOR_TEXT, FONT_LARGE),
            TextOp(2, 20, plan_start_date.isoformat(), COLOR_TEXT, FONT_SMALL),
        ]

    if status is PlanStatus.EXHAUSTED:
        return [
            TextOp(2, 8, "PLAN ENDED", COLOR_TEXT, FONT_LARGE),
            TextOp(2, 20, "ACTIVATE NEXT", COLOR_TEXT, FONT_SMALL),
        ]

    if current_week is None:
        # A raised exception here beats `assert` since it survives `python -O`.
        raise ValueError("build_training_screen: status is ACTIVE but current_week is None")
    # Done/aim as a compact ratio on one header line, ahead of the bar -- not a
    # separate line below it, which left only ~3px of clearance from the bar
    # (a proven-safe gap there is closer to 9px) and visibly overlapped it.
    # "RUN " is folded into this same line (not a line of its own) so the
    # screen reads as a training/running screen without spending any of the
    # tight vertical budget that caused that overlap in the first place.
    done_compact = _format_hours(current_week.actual_hr).replace(" ", "")
    aim_compact = _format_hours(current_week.target_hr).replace(" ", "")
    run_label = "RUN "
    ratio_value = f"{done_compact}/{aim_compact}"
    ops: Screen = [
        TextOp(2, 8, run_label, COLOR_LABEL, FONT_LABEL),
        TextOp(_after(2, run_label, _LABEL_CHAR_WIDTH), 8, ratio_value, COLOR_TIME, FONT_SMALL),
    ]
    ops.extend(_bar_ops(current_week))
    if current_week.goal_met:
        ops.append(TextOp(2, 31, "GOAL MET", COLOR_REWARD, FONT_SMALL))
    else:
        remaining_value = _format_hours(current_week.remaining_hr)
        ops.append(TextOp(2, 31, remaining_value, COLOR_TIME, FONT_SMALL))
        ops.append(TextOp(_after(2, remaining_value), 31, " TO GO", COLOR_LABEL, FONT_SMALL))
    return ops


def build_goal_screen(goal: Goal | None) -> Screen:
    """Build the goal-of-the-day accountability screen.

    Args:
        goal: The goal to display, or None (the scheduler is expected to skip
            this screen from rotation entirely when there are no in-progress
            goals, rather than render an empty frame every cycle).

    Returns:
        The screen's draw operations, or an empty list if `goal` is None.
    """
    if goal is None:
        return []

    # No if_then_plan/obstacle line -- a single truncated line of it wasn't
    # actionable enough to earn its place, so the other three lines (title,
    # progress, target) get the freed-up space instead, at a more generous
    # pitch than when a fourth line had to be squeezed in underneath them.
    percent = round(goal.progress_bar * 100)
    ops: Screen = []
    title_lines = _wrap_lines(goal.title, 16, max_lines=1)
    ops.append(TextOp(2, 8, title_lines[0] if title_lines else "", COLOR_TEXT, FONT_SMALL))

    date_set = _format_date_set(goal.date_set)
    percent_text = f"{percent}%"
    if date_set:
        ops.append(TextOp(2, 18, percent_text, COLOR_TEXT, FONT_SMALL))
        ops.append(TextOp(_after(2, percent_text), 18, f" SET {date_set}", COLOR_LABEL, FONT_SMALL))
    else:
        ops.append(TextOp(2, 18, f"{percent_text} DONE", COLOR_TEXT, FONT_SMALL))

    timeframe = _abbreviate_timeframe(goal.timeframe) if goal.timeframe else ""
    if timeframe:
        target_label = "TARGET "
        target_value = _truncate(timeframe, 16 - len(target_label))
        ops.append(TextOp(2, 28, target_label, COLOR_LABEL, FONT_SMALL))
        ops.append(TextOp(_after(2, target_label), 28, target_value, COLOR_TEXT, FONT_SMALL))
    return ops


_NUGGET_LINES_PER_PAGE = 3


def nugget_page_count(candidate: ResurfaceCandidate | None) -> int:
    """Return how many pages `candidate`'s snippet needs at 3 lines per page.

    Used by the render loop to decide whether the nugget screen needs to
    page/scroll through its content over time, rather than showing it once
    and cutting the rest off.
    """
    if candidate is None:
        return 0
    return len(_paginate(candidate.snippet, 16, _NUGGET_LINES_PER_PAGE))


def build_nugget_screen(candidate: ResurfaceCandidate | None, page: int = 0) -> Screen:
    """Build the learning-nugget-of-the-day screen.

    Args:
        candidate: The nugget to display, or None if there were no eligible
            candidates (the scheduler skips this screen in that case).
        page: Which 3-line page of the snippet to show, for snippets too long
            to fit on one page -- wraps around via modulo, so callers can pass
            an ever-increasing counter without checking `nugget_page_count`
            themselves.

    Returns:
        The screen's draw operations, or an empty list if `candidate` is None.
    """
    if candidate is None:
        return []

    header = (
        f"{candidate.feature} - {candidate.age_label}" if candidate.age_label else candidate.feature
    )
    ops: Screen = [TextOp(2, 7, _truncate(header, 16), COLOR_TEXT, FONT_SMALL)]
    pages = _paginate(candidate.snippet, 16, _NUGGET_LINES_PER_PAGE)
    for i, line in enumerate(pages[page % len(pages)]):
        ops.append(TextOp(2, 15 + i * 8, line, COLOR_TEXT, FONT_SMALL))
    return ops
