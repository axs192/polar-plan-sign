"""Console PanelDriver -- logs each screen's draw ops as text instead of touching hardware.

Used by unit tests (indirectly, via layout.py's pure Screen output), `--dry-run`, and
local development on a non-Pi machine.
"""

from __future__ import annotations

import logging

from polar_plan_sign.display.layout import Color

logger = logging.getLogger(__name__)


class ConsoleDriver:
    """A PanelDriver that logs what it would have drawn, instead of driving hardware."""

    def __init__(self, width: int = 64, height: int = 32) -> None:
        self.width = width
        self.height = height
        self._pending: list[str] = []

    def clear(self) -> None:
        self._pending = []

    def draw_text(self, x: int, y: int, text: str, color: Color, font: str) -> None:
        self._pending.append(f"TEXT ({x},{y}) [{font}] {text!r}")

    def draw_line(self, x0: int, y0: int, x1: int, y1: int, color: Color) -> None:
        self._pending.append(f"LINE ({x0},{y0})-({x1},{y1})")

    def swap(self) -> None:
        for line in self._pending:
            logger.info(line)

    def set_brightness(self, percent: int) -> None:
        logger.info("Brightness set to %d%%", percent)
