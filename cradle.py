"""The loading screen: a Newton's cradle in falling snow."""

import math
import random
import tkinter as tk
from pathlib import Path
from tkinter import font as tkfont
from typing import Callable

import widgets as ui

ASSETS = Path(__file__).resolve().parent / "assets"
BALLS = 5
SWING = math.radians(40)
PERIOD = 1.4      # seconds for one left swing plus one right swing
DURATION = 5.0    # seconds the loading screen stays up
FRAME = 0.02
WORD = "LOADING"
FLAKES = 170
WORD_FLAKES = 70


def angles(time: float) -> list[float]:
    """Each string's angle from vertical; negative is to the left.

    The left ball swings out and returns, then its momentum passes through
    the three resting balls and the right ball does the same.
    """
    phase = (time / PERIOD + 0.25) % 1.0  # start with the left ball at its highest
    result = [0.0] * BALLS
    if phase < 0.5:
        result[0] = -SWING * math.sin(phase * 2 * math.pi)
    else:
        result[-1] = SWING * math.sin((phase - 0.5) * 2 * math.pi)
    return result


def settle(pile: list[float], column: int, amount: float, deepest: float) -> None:
    """Add a flake to a snow pile, spreading a little to its neighbours."""
    for offset, share in ((-2, .3), (-1, .7), (0, 1.0), (1, .7), (2, .3)):
        if 0 <= column + offset < len(pile):
            pile[column + offset] = min(deepest, pile[column + offset] + amount * share)


class Splash(tk.Canvas):
    """Covers the window while it animates. A click or key press skips it."""

    def __init__(self, root: tk.Tk, on_done: Callable[[], None]) -> None:
        super().__init__(root, bg="#040916", highlightthickness=0, takefocus=True)
        self.on_done = on_done
        self.elapsed = 0.0
        self.job: str | None = None
        self.leaving = False
        self.size = (0, 0)
        self.place(x=0, y=0, relwidth=1, relheight=1)
        self.bind("<Button-1>", lambda _: self.finish())
        self.bind("<Key>", lambda _: self.finish())
        self.focus_set()
        ball = min((60, 90, 120), key=lambda n: abs(n - ui.scale(self, 60)))
        try:
            self.ball = tk.PhotoImage(master=self, file=str(ASSETS / f"ball{ball}.png"))
        except tk.TclError:
            self.ball = None
        self.tick()

    def s(self, value: float) -> int:
        return ui.scale(self, value)

    def tick(self) -> None:
        size = (max(self.winfo_width(), self.s(600)), max(self.winfo_height(), self.s(420)))
        if size != self.size:
            self.size = size
            self.build()
        self.animate()
        self.elapsed += FRAME
        if self.elapsed >= DURATION:
            self.finish()
        else:
            self.job = self.after(int(FRAME * 1000), self.tick)

    def build(self) -> None:
        """Create everything once; each frame then only moves it."""
        self.delete("all")
        s = self.s
        width, height = self.size
        centre = width / 2
        self.centre, self.top = centre, height / 2 - s(180)
        self.length, self.radius = s(165), self.ball.width() * 0.38 if self.ball else s(23)

        for step in range(14, 0, -1):  # a soft blue light behind the cradle
            shade = f"#{4 + (14 - step) // 3:02x}{9 + (14 - step):02x}{22 + (14 - step) * 3:02x}"
            rx, ry = s(24) * step, s(15) * step
            self.create_oval(centre - rx, self.top + s(90) - ry, centre + rx,
                             self.top + s(90) + ry, fill=shade, outline="")

        half, floor = s(170), self.top + self.length + s(55)
        for side in (-1, 1):  # the stand
            x = centre + side * half
            self.create_line(x, self.top, x + side * s(18), floor, fill="#35507f",
                             width=s(5), capstyle="round")
        self.create_line(centre - half - s(36), floor, centre + half + s(36), floor,
                         fill="#35507f", width=s(6), capstyle="round")
        self.create_line(centre - half, self.top, centre + half, self.top, fill="#5f86c4",
                         width=s(7), capstyle="round")

        self.ripple = self.create_oval(0, 0, 0, 0, outline="#bfe6ff", width=s(2),
                                       state="hidden")
        self.strings = [[self.create_line(0, 0, 0, 0, fill="#7fa4d6") for _ in range(2)]
                        for _ in range(BALLS)]
        if self.ball:
            self.balls = [self.create_image(0, 0, image=self.ball) for _ in range(BALLS)]
        else:
            self.balls = [self.create_oval(0, 0, 0, 0, fill=ui.ACCENT, outline=ui.SKY)
                          for _ in range(BALLS)]

        base = floor + s(58)
        self.create_text(centre, base - s(34), text="A N A K I N", fill=ui.SKY,
                         font=("Segoe UI", 12, "bold"))
        self.word_font = tkfont.Font(self, family="Segoe UI", size=34, weight="bold")
        gap = s(8)
        widths = [self.word_font.measure(letter) for letter in WORD]
        x = centre - (sum(widths) + gap * (len(WORD) - 1)) / 2
        line = self.word_font.metrics("linespace")
        ascent = self.word_font.metrics("ascent")
        roof = base + ascent - int(ascent * 0.74)
        self.piles = []  # (left edge, top of the letter, depth of snow per column, item)
        self.column = max(2, s(3))
        for letter, letter_width in zip(WORD, widths):
            self.create_text(x, base, text=letter, anchor="nw", fill=ui.TEXT,
                             font=self.word_font)
            depths = [0.0] * max(1, letter_width // self.column)
            item = self.create_polygon(0, 0, 0, 0, 0, 0, fill="#eef8ff", outline="",
                                       smooth=True, state="hidden")
            self.piles.append((x, roof, depths, item))
            x += letter_width + gap

        bar, y = s(280), base + line + s(18)
        self.create_line(centre - bar / 2, y, centre + bar / 2, y, fill="#14233f",
                         width=s(6), capstyle="round")
        self.bar = (centre - bar / 2, y, bar)
        self.progress = self.create_line(0, 0, 0, 0, fill=ui.CYAN, width=s(6),
                                         capstyle="round")

        self.flakes = []
        word_left, word_right = self.piles[0][0], x - gap
        for number in range(FLAKES + WORD_FLAKES):
            over_word = number >= FLAKES  # extra snow so that LOADING collects some
            depth = 1.0 if over_word else random.choice((0.5, 0.75, 1.0))  # far is small
            colour = {0.5: "#3d5a86", 0.75: "#8fb4e0", 1.0: "#eef8ff"}[depth]
            item = self.create_oval(0, 0, 0, 0, fill=colour, outline="")
            span = (word_left, word_right) if over_word else (0, width)
            start = (base - random.uniform(0, height * .8) if over_word
                     else random.uniform(-height, height))
            self.flakes.append([random.uniform(*span), start, depth,
                                random.uniform(0, 6.3), item, span])

    def animate(self) -> None:
        s = self.s
        current = angles(self.elapsed)
        for index, angle in enumerate(current):
            pivot = self.centre + (index - BALLS // 2) * self.radius * 2
            x = pivot + self.length * math.sin(angle)
            y = self.top + self.length * math.cos(angle)
            for line, spread in zip(self.strings[index], (-s(9), s(9))):
                self.coords(line, pivot + spread, self.top, x, y - self.radius * .8)
            if self.ball:
                self.coords(self.balls[index], x, y)
            else:
                self.coords(self.balls[index], x - self.radius, y - self.radius,
                            x + self.radius, y + self.radius)
        self.animate_ripple()
        self.animate_snow()
        left, y, bar = self.bar
        done = max(1, bar * min(1.0, self.elapsed / DURATION))
        self.coords(self.progress, left, y, left + done, y)

    def animate_ripple(self) -> None:
        """A ring that spreads from the point of each strike."""
        half = PERIOD / 2
        since = (self.elapsed + PERIOD / 4) % half
        if since > 0.22 or self.elapsed < PERIOD / 4:
            self.itemconfigure(self.ripple, state="hidden")
            return
        side = -1 if int((self.elapsed + PERIOD / 4) / half) % 2 else 1
        x, y = self.centre + side * self.radius * 3, self.top + self.length
        r = self.s(6) + since * self.s(120)
        self.coords(self.ripple, x - r, y - r, x + r, y + r)
        self.itemconfigure(self.ripple, state="normal")

    def animate_snow(self) -> None:
        width, height = self.size
        for flake in self.flakes:
            x, y, depth, sway, item, span = flake
            y += self.s(2.6) * depth
            x += math.sin(self.elapsed * 1.7 + sway) * 0.7 * depth
            if depth == 1.0 and self.land(x, y):
                x, y = random.uniform(*span), random.uniform(-height * .1, height * .3)
            if y > height:
                x, y = random.uniform(*span), -self.s(6)
            flake[0], flake[1] = x, y
            r = self.s(2.6) * depth
            self.coords(item, x - r, y - r, x + r, y + r)

    def land(self, x: float, y: float) -> bool:
        """Whether a flake came to rest on a letter of LOADING."""
        for left, roof, depths, item in self.piles:
            column = int((x - left) // self.column)
            if 0 <= column < len(depths):
                surface = roof - depths[column]
                if surface <= y < surface + self.s(4):
                    settle(depths, column, self.s(2.4), self.s(13))
                    self.draw_pile(left, roof, depths, item)
                    return True
        return False

    def draw_pile(self, left: float, roof: float, depths: list[float], item: int) -> None:
        points = [left, roof + 2]
        for column, depth in enumerate(depths):
            points += [left + (column + .5) * self.column, roof + 1 - depth]
        points += [left + len(depths) * self.column, roof + 2]
        self.coords(item, *points)
        self.itemconfigure(item, state="normal")
        self.tag_raise(item)

    def finish(self) -> None:
        if self.job:
            self.after_cancel(self.job)
            self.job = None
        if not self.leaving:
            self.leaving = True
            self.slide(0.0)

    def slide(self, progress: float) -> None:
        """Lift the loading screen away, slowing gently at each end."""
        if progress >= 1:
            self.destroy()
            self.on_done()
            return
        eased = progress * progress * (3 - 2 * progress)
        self.place_configure(y=-round(eased * self.winfo_height()))
        self.after(16, self.slide, progress + 0.06)
