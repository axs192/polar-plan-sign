"""Builds and picks the "learning nugget of the day".

A pure, non-bit-for-bit-identical port of the Android app's ResurfaceSelector.kt --
with `goals` deliberately excluded from the pool, since goals get their own
dedicated accountability screen (see goal_selector.py) rather than surfacing
randomly among reflective content (see the plan's Behavioral design principles).
"""

from __future__ import annotations

import hashlib
import random
from datetime import date
from typing import Any

from polar_plan_sign.learning.age_format import relative_age
from polar_plan_sign.learning.daily_pick import deterministic_index
from polar_plan_sign.learning.models import ResurfaceCandidate


def _parse_date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def _stable_hash(text: str) -> int:
    """A hash stable across processes/restarts, unlike Python's randomized str hash()."""
    return int(hashlib.sha256(text.encode()).hexdigest(), 16)


def _dated_candidates(
    entries: list[dict[str, Any]], feature: str, snippet_field: str, today: date
) -> list[ResurfaceCandidate]:
    candidates = []
    for entry in entries:
        entry_date = _parse_date(entry.get("date"))
        snippet = entry.get(snippet_field, "")
        # A candidate with nothing beyond its title isn't a useful reflection
        # prompt (real data has some of these -- ~14% of entries in practice)
        # -- exclude it rather than showing a blank second line on the sign.
        if entry_date is not None and entry_date < today and snippet.strip():
            candidates.append(
                ResurfaceCandidate(
                    feature=feature,
                    id=entry["id"],
                    title=entry.get("title", ""),
                    snippet=snippet,
                    age_label=relative_age(entry_date, today),
                )
            )
    return candidates


def _character_candidate(trait: dict[str, Any], today: date) -> ResurfaceCandidate:
    """Alternate between an "embody" and "fall short" reflection prompt per trait.

    Deterministic per (today, trait id), independently seeded from the outer nugget
    pick so which prompt a trait shows never affects which candidate the day's pick
    lands on -- mirrors ResurfaceSelector.kt's characterCandidate in spirit, not a
    bit-for-bit port (different PRNG; see daily_pick.py).
    """
    trait_id = trait["id"]
    title = trait.get("title", "")
    seed = today.toordinal() + _stable_hash(trait_id)
    # Not security/cryptographic use -- just which reflection prompt to show today.
    embody_today = random.Random(seed).getrandbits(1) == 1  # nosec B311
    snippet = (
        f'When did you most embody "{title}" this week?'
        if embody_today
        else f'When did your behaviour fall short of "{title}"?'
    )
    return ResurfaceCandidate(
        feature="CHARACTER", id=trait_id, title=title, snippet=snippet, age_label=None
    )


def build_candidates(
    learning: list[dict[str, Any]],
    pain_events: list[dict[str, Any]],
    scrum_events: list[dict[str, Any]],
    principles: list[dict[str, Any]],
    character_traits: list[dict[str, Any]],
    today: date,
) -> list[ResurfaceCandidate]:
    """Build the eligible nugget candidates from raw Firestore documents.

    `goals` is deliberately not a parameter -- see module docstring.

    Args:
        learning: Raw `users/{uid}/learning` documents (each with `id`, `date`, `title`, `what`).
        pain_events: Raw `pain_events` documents (`id`, `date`, `title`, `what`).
        scrum_events: Raw `scrum_events` documents (`id`, `date`, `title`, `what`).
        principles: Raw `principles` documents (`id`, `title`, `description`); no date field.
        character_traits: Raw `characterTraits` documents (`id`, `title`); no date field.
        today: Today's date, used for eligibility and the character-trait sub-choice.

    Returns:
        All eligible candidates. Dated collections require `date < today`; principles
        and character traits (no date field) are always eligible.
    """
    candidates: list[ResurfaceCandidate] = []
    candidates += _dated_candidates(learning, "LEARNING", "what", today)
    candidates += _dated_candidates(pain_events, "PAIN", "what", today)
    candidates += _dated_candidates(scrum_events, "SCRUM", "what", today)
    candidates += [
        ResurfaceCandidate(
            feature="PRINCIPLES",
            id=p["id"],
            title=p.get("title", ""),
            snippet=p.get("description", ""),
            age_label=None,
        )
        for p in principles
        if p.get("description", "").strip()
    ]
    candidates += [_character_candidate(trait, today) for trait in character_traits]
    return candidates


def pick_nugget(candidates: list[ResurfaceCandidate], today: date) -> ResurfaceCandidate | None:
    """Deterministically pick one candidate for today, stable across the day.

    Args:
        candidates: The eligible candidates (see build_candidates).
        today: Today's date, used to seed the deterministic pick.

    Returns:
        The picked candidate, or None if there are no eligible candidates.
    """
    if not candidates:
        return None
    stable = sorted(candidates, key=lambda c: c.id)
    index = deterministic_index(today, len(stable))
    return stable[index]
