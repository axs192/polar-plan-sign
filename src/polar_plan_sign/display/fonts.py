"""Resolves the vendored BDF font files used by the display layer."""

from __future__ import annotations

from pathlib import Path

FONT_LARGE = "6x10"
FONT_SMALL = "4x6"
FONT_LABEL = "5x7"  # one pixel wider than FONT_SMALL -- diagonal-stroke letters (N, M, W...)
# get clipped at 4px wide; used sparingly (e.g. the training screen's "RUN" label) where
# that matters, not as the default body font, since it costs meaningfully more width per char.

_ASSETS_DIR = Path(__file__).parent.parent / "assets" / "fonts"


def resolve_font_path(name: str) -> Path:
    """Return the on-disk path to a vendored BDF font by name.

    Args:
        name: A font name, e.g. FONT_LARGE ("6x10") or FONT_SMALL ("4x6").

    Returns:
        The path to `assets/fonts/{name}.bdf`.

    Raises:
        FileNotFoundError: If no such font file has been vendored.
    """
    path = _ASSETS_DIR / f"{name}.bdf"
    if not path.exists():
        raise FileNotFoundError(
            f"Font {name!r} not found at {path} -- vendor it from rpi-rgb-led-matrix's fonts/ dir"
        )
    return path
