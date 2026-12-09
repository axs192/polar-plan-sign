"""Relative-age text formatting, ported from the Android app's AgeFormatting.kt."""

from __future__ import annotations

from datetime import date


def relative_age(entry_date: date, today: date) -> str:
    """Humanize a past date relative to `today` as "N day(s)/month(s)/year(s) ago".

    Args:
        entry_date: The date being described (assumed on or before `today`).
        today: The reference "now" date.

    Returns:
        A humanized relative-age string, e.g. "3 weeks ago" -> "21 days ago"
        (this port, like the Kotlin original, doesn't special-case weeks).
    """
    days = (today - entry_date).days
    if days < 30:
        return f"{days} day{'' if days == 1 else 's'} ago"
    if days < 365:
        months = days // 30
        return f"{months} month{'' if months == 1 else 's'} ago"
    years = days // 365
    return f"{years} year{'' if years == 1 else 's'} ago"
