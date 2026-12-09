"""Pure screen-rotation logic: which screens are active, and which is showing now."""

from __future__ import annotations

from polar_plan_sign.display.layout import Screen


def active_screens(
    training_screen: Screen, goal_screen: Screen, nugget_screen: Screen
) -> list[Screen]:
    """Return only the screens with actual content, in display order.

    Args:
        training_screen: Always included -- it always has fallback content
            even when there's no active plan.
        goal_screen: Omitted when empty (no in-progress goals) rather than
            showing a blank frame every cycle.
        nugget_screen: Omitted when empty (no eligible nugget candidates).

    Returns:
        The screens to rotate through, training screen first.
    """
    screens = [training_screen]
    if goal_screen:
        screens.append(goal_screen)
    if nugget_screen:
        screens.append(nugget_screen)
    return screens


def screen_index_at(elapsed_seconds: float, page_duration_seconds: float, num_screens: int) -> int:
    """Return which screen index is active at a given elapsed time, cycling.

    Args:
        elapsed_seconds: Seconds elapsed since rotation started.
        page_duration_seconds: How long each screen is shown for.
        num_screens: Number of screens in the current rotation.

    Returns:
        The active screen's index, or 0 if there are no screens.
    """
    if num_screens <= 0 or page_duration_seconds <= 0:
        return 0
    return int(elapsed_seconds // page_duration_seconds) % num_screens
