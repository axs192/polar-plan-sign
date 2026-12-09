"""The hardware-agnostic panel interface layout logic renders against."""

from __future__ import annotations

from typing import Protocol

from polar_plan_sign.display.layout import Color, LineOp, Screen, TextOp


class PanelDriver(Protocol):
    """Structural interface a display backend must implement.

    Implemented by the real hardware driver (rgbmatrix_driver.RGBMatrixPanelDriver)
    and the console/test driver (console_driver.ConsoleDriver), so layout.py never
    depends on which one is in use.
    """

    width: int
    height: int

    def clear(self) -> None: ...

    def draw_text(self, x: int, y: int, text: str, color: Color, font: str) -> None: ...

    def draw_line(self, x0: int, y0: int, x1: int, y1: int, color: Color) -> None: ...

    def swap(self) -> None: ...

    def set_brightness(self, percent: int) -> None: ...


def render_screen(driver: PanelDriver, screen: Screen) -> None:
    """Dispatch a Screen's draw operations to a PanelDriver and present the frame.

    Hardware-touching code stays reduced to exactly this: call draw_text/draw_line
    per pre-built operation, nothing more -- verified via ConsoleDriver in practice,
    not unit-mocked (see the plan's TDD section).

    Args:
        driver: The panel backend to render to (real hardware or console/test).
        screen: The screen's draw operations, as built by display.layout.
    """
    driver.clear()
    for op in screen:
        if isinstance(op, TextOp):
            driver.draw_text(op.x, op.y, op.text, op.color, op.font)
        elif isinstance(op, LineOp):
            driver.draw_line(op.x0, op.y0, op.x1, op.y1, op.color)
    driver.swap()
