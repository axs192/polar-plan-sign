"""Real hardware PanelDriver using hzeller's rpi-rgb-led-matrix Python bindings.

`rgbmatrix` is not a normal PyPI dependency (see the plan) -- it's built from
source on the Pi and copied into the venv's site-packages, so importing this
*module* must never fail on a non-Pi dev machine; only instantiating
RGBMatrixPanelDriver (which imports rgbmatrix lazily) can.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from polar_plan_sign.display.fonts import resolve_font_path
from polar_plan_sign.display.layout import Color

if TYPE_CHECKING:
    from rgbmatrix import RGBMatrix

logger = logging.getLogger(__name__)


class RGBMatrixPanelDriver:
    """PanelDriver backed by a real HUB75 RGB LED matrix panel."""

    def __init__(
        self,
        rows: int = 32,
        cols: int = 64,
        brightness: int = 50,
        gpio_slowdown: int = 1,
        hardware_mapping: str = "adafruit-hat-pwm",
    ) -> None:
        from rgbmatrix import RGBMatrix, RGBMatrixOptions

        options = RGBMatrixOptions()
        options.hardware_mapping = hardware_mapping
        options.rows = rows
        options.cols = cols
        options.chain_length = 1
        options.parallel = 1
        options.pwm_bits = 11
        options.brightness = brightness
        options.pwm_lsb_nanoseconds = 130
        options.led_rgb_sequence = "RGB"
        options.gpio_slowdown = gpio_slowdown
        options.disable_hardware_pulsing = True
        options.drop_privileges = True

        self.width = cols
        self.height = rows
        self._matrix: RGBMatrix = RGBMatrix(options=options)
        self._canvas = self._matrix.CreateFrameCanvas()
        self._fonts: dict[str, Any] = {}

    def _font(self, name: str) -> Any:
        from rgbmatrix import graphics

        if name not in self._fonts:
            font = graphics.Font()
            font.LoadFont(str(resolve_font_path(name)))
            self._fonts[name] = font
        return self._fonts[name]

    def clear(self) -> None:
        self._canvas.Clear()

    def draw_text(self, x: int, y: int, text: str, color: Color, font: str) -> None:
        from rgbmatrix import graphics

        graphics.DrawText(self._canvas, self._font(font), x, y, graphics.Color(*color), text)

    def draw_line(self, x0: int, y0: int, x1: int, y1: int, color: Color) -> None:
        from rgbmatrix import graphics

        graphics.DrawLine(self._canvas, x0, y0, x1, y1, graphics.Color(*color))

    def swap(self) -> None:
        self._canvas = self._matrix.SwapOnVSync(self._canvas)

    def set_brightness(self, percent: int) -> None:
        self._matrix.brightness = percent
