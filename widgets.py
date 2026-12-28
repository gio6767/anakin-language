"""The look of ANAKIN Studio: colours, fonts and rounded buttons."""

import math
import tkinter as tk
from tkinter import font as tkfont
from typing import Callable

# Surfaces: deep space navy
BASE = "#03060f"
EDITOR = "#081124"
PANEL = "#0b1630"
SIDEBAR = "#0a142b"
RAISED = "#13254a"
ACTIVE = "#1a3566"
BORDER = "#1f3b6e"
# Text and accents
TEXT = "#e3e9f7"
MUTED = "#7887ad"
SKY = "#8fd6ff"
CYAN = "#5ee7ff"
ACCENT = "#2e9bff"
GREEN = "#37c46b"
DANGER = "#4d1b2c"

SYNTAX = {"keyword": "#59b0ff", "flow": "#c58bff", "string": "#f2c063",
          "comment": "#647394", "number": "#ff9e7a"}


def family(*choices: str) -> str:
    available = set(tkfont.families())
    return next((name for name in choices if name in available), choices[-1])


def scale(widget: tk.Misc, pixels: float) -> int:
    """Grow a size designed for 96 DPI to suit the screen."""
    return round(pixels * widget.winfo_fpixels("1i") / 96)


def blend(first: str, second: str, amount: float) -> str:
    """The colour part of the way (0 to 1) from first to second."""
    amount = max(0.0, min(1.0, amount))
    pairs = ((int(first[i:i + 2], 16), int(second[i:i + 2], 16)) for i in (1, 3, 5))
    return "#" + "".join(f"{round(a + (b - a) * amount):02x}" for a, b in pairs)


def rounded(canvas: tk.Canvas, x1: float, y1: float, x2: float, y2: float,
            radius: float, **style) -> int:
    """A rectangle with rounded corners, which plain Tkinter does not have."""
    r = max(0, min(radius, (x2 - x1) / 2, (y2 - y1) / 2))
    # A smoothed polygon with doubled points gives straight sides, round corners.
    points = (x1 + r, y1, x1 + r, y1, x2 - r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
              x2, y1 + r, x2, y2 - r, x2, y2 - r, x2, y2, x2 - r, y2, x2 - r, y2,
              x1 + r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y2 - r, x1, y1 + r,
              x1, y1 + r, x1, y1)
    return canvas.create_polygon(points, smooth=True, **style)


class Card(tk.Canvas):
    """A rounded panel. Put its contents in .body."""

    def __init__(self, parent: tk.Widget, fill: str, radius: int = 16,
                 border: str = BORDER, inset: int = 7, width: int = 0,
                 fit_height: bool = False) -> None:
        super().__init__(parent, bg=parent["bg"], highlightthickness=0,
                         width=scale(parent, width) if width else 1, height=1)
        self.fill, self.border, self.fit_height = fill, border, fit_height
        self.radius, self.inset = scale(parent, radius), scale(parent, inset)
        self.body = tk.Frame(self, bg=fill)
        self.window = self.create_window(self.inset, self.inset, window=self.body,
                                         anchor="nw")
        self.bind("<Configure>", self.redraw)

    def fit(self) -> None:
        """Make a fit_height card as tall as its contents. Call after filling it."""
        self.update_idletasks()
        self.configure(height=self.body.winfo_reqheight() + 2 * self.inset)

    def redraw(self, _event: object = None) -> None:
        width, height = self.winfo_width(), self.winfo_height()
        self.delete("shape")
        rounded(self, 0, 0, width - 1, height - 1, self.radius, fill=self.fill,
                outline=self.border, tags="shape")
        self.tag_lower("shape")
        self.itemconfigure(self.window, width=max(1, width - 2 * self.inset))
        if not self.fit_height:  # otherwise the contents decide the height
            self.itemconfigure(self.window, height=max(1, height - 2 * self.inset))


class Button(tk.Canvas):
    """A flat button with rounded corners."""

    def __init__(
        self,
        parent: tk.Widget,
        text: str,
        command: Callable[[], object],
        fill: str = RAISED,
        hover: str = ACTIVE,
        font: tuple[str, int, str] = ("Segoe UI", 10, "normal"),
        width: int = 0,
        colour: str = TEXT,
    ) -> None:
        measure = tkfont.Font(parent, font=font)
        width = scale(parent, width) if width else measure.measure(text) + scale(parent, 26)
        height = measure.metrics("linespace") + scale(parent, 12)
        super().__init__(parent, width=width, height=height, bg=parent["bg"],
                         highlightthickness=0, cursor="hand2")
        shape = rounded(self, 0, 0, width - 1, height - 1, scale(parent, 12), fill=fill)
        self.create_text(width // 2, height // 2, text=text, fill=colour, font=font)
        self.shape, self.fill, self.hover = shape, fill, hover
        self.level, self.target, self.job = 0.0, 0.0, None
        self.bind("<Enter>", lambda _: self.fade_to(1.0))
        self.bind("<Leave>", lambda _: self.fade_to(0.0))
        self.bind("<Destroy>", lambda _: self.job and self.after_cancel(self.job))
        self.bind("<ButtonRelease-1>", lambda _: command())

    def fade_to(self, target: float) -> None:
        self.target = target
        if not self.job:
            self.step()

    def step(self) -> None:
        self.job = None
        move = max(-0.2, min(0.2, self.target - self.level))
        self.level += move
        self.itemconfigure(self.shape, fill=blend(self.fill, self.hover, self.level))
        if abs(self.target - self.level) > 0.01:
            self.job = self.after(16, self.step)


ICONS = ("explorer", "search", "run", "guide", "settings")


def draw_icon(canvas: tk.Canvas, name: str, x: float, y: float, size: float,
              colour: str) -> None:
    """Simple line icons, so that no image files or icon fonts are needed."""
    h = size / 2
    line = {"fill": colour, "width": max(1, size / 11)}
    edge = {"outline": colour, "width": max(1, size / 11)}
    if name == "explorer":
        canvas.create_rectangle(x - h * .7, y - h, x + h * .7, y + h, **edge)
        for dy in (-.45, 0, .45):
            canvas.create_line(x - h * .35, y + h * dy, x + h * .35, y + h * dy, **line)
    elif name == "search":
        canvas.create_oval(x - h, y - h, x + h * .45, y + h * .45, **edge)
        canvas.create_line(x + h * .3, y + h * .3, x + h, y + h, **line)
    elif name == "run":
        canvas.create_polygon(x - h * .6, y - h, x + h, y, x - h * .6, y + h,
                              fill="", **edge)
    elif name == "guide":
        canvas.create_rectangle(x - h, y - h * .8, x, y + h * .8, **edge)
        canvas.create_rectangle(x, y - h * .8, x + h, y + h * .8, **edge)
    elif name == "settings":
        canvas.create_oval(x - h * .65, y - h * .65, x + h * .65, y + h * .65, **edge)
        canvas.create_oval(x - h * .2, y - h * .2, x + h * .2, y + h * .2, **edge)
        for step in range(8):
            a = step * math.pi / 4
            canvas.create_line(x + math.cos(a) * h * .65, y + math.sin(a) * h * .65,
                               x + math.cos(a) * h, y + math.sin(a) * h, **line)
