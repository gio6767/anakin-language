"""A small spinning hologram of the Earth, drawn with dots."""

import math
import random
import tkinter as tk

import widgets as ui

# Rough coastlines as (longitude, latitude) corners. Good enough at this size.
CONTINENTS = {
    "North America": [(-168, 65), (-156, 71), (-125, 70), (-95, 72), (-80, 73), (-62, 60),
                      (-55, 50), (-70, 43), (-76, 35), (-81, 25), (-90, 30), (-97, 26),
                      (-95, 18), (-87, 21), (-83, 9), (-78, 8), (-85, 11), (-105, 20),
                      (-117, 32), (-125, 42), (-125, 50), (-140, 60), (-165, 55)],
    "Greenland": [(-55, 60), (-43, 60), (-22, 70), (-20, 80), (-40, 83), (-65, 80), (-55, 70)],
    "South America": [(-80, 9), (-60, 10), (-50, 0), (-35, -6), (-40, -20), (-48, -26),
                      (-58, -38), (-65, -42), (-68, -55), (-75, -50), (-72, -30),
                      (-70, -18), (-81, -5)],
    "Africa": [(-17, 15), (-10, 30), (-5, 36), (10, 37), (20, 32), (33, 31), (43, 12),
               (51, 12), (40, -3), (40, -16), (33, -26), (20, -35), (12, -18), (9, 0),
               (8, 4), (-8, 5)],
    "Eurasia": [(-10, 36), (-9, 43), (-2, 48), (-5, 58), (10, 62), (25, 71), (60, 69),
                (80, 73), (105, 78), (140, 73), (180, 68), (180, 65), (160, 60), (142, 54),
                (135, 43), (127, 35), (121, 31), (108, 21), (109, 12), (103, 2), (98, 8),
                (95, 17), (90, 22), (80, 8), (73, 20), (62, 25), (57, 26), (59, 22),
                (45, 13), (35, 28), (36, 36), (27, 37), (24, 38), (19, 40), (13, 45),
                (16, 39), (8, 44), (0, 39), (-5, 36)],
    "Britain": [(-6, 50), (2, 52), (-2, 58), (-6, 56)],
    "Japan": [(130, 31), (141, 36), (145, 44), (140, 42), (133, 35)],
    "Borneo and Sumatra": [(96, 5), (106, -6), (118, -4), (118, 7), (104, 1)],
    "New Guinea": [(131, -1), (150, -10), (141, -9), (132, -4)],
    "Madagascar": [(43, -13), (50, -16), (45, -25), (43, -22)],
    "Australia": [(114, -22), (130, -12), (137, -12), (142, -11), (153, -27), (150, -37),
                  (140, -38), (130, -32), (115, -35)],
    "Antarctica": [(-180, -70), (180, -70), (180, -90), (-180, -90)],
}


# Where each continent's beam starts
BEAMS = (("N. AMERICA", -100, 45), ("S. AMERICA", -60, -15), ("EUROPE", 15, 50),
         ("AFRICA", 20, 5), ("ASIA", 95, 40), ("AUSTRALIA", 134, -25),
         ("ANTARCTICA", 20, -78))


def inside(lon: float, lat: float, shape: list[tuple[int, int]]) -> bool:
    """Ray casting: an odd number of edge crossings means the point is inside."""
    result = False
    for (x1, y1), (x2, y2) in zip(shape, shape[1:] + shape[:1]):
        if (y1 > lat) != (y2 > lat) and lon < x1 + (lat - y1) * (x2 - x1) / (y2 - y1):
            result = not result
    return result


def is_land(lon: float, lat: float) -> bool:
    return any(inside(lon, lat, shape) for shape in CONTINENTS.values())


def land_points(step: float = 4.0) -> list[tuple[float, float]]:
    """Evenly spread dots over land, as (longitude, latitude)."""
    points = []
    for row in range(int(170 / step) + 1):
        lat = -84 + row * step
        count = max(1, round(360 / step * math.cos(math.radians(lat))))
        for column in range(count):
            lon = -180 + 360 * (column + 0.5) / count
            if is_land(lon, lat):
                points.append((lon, lat))
    return points


def project(lon: float, lat: float, spin: float) -> tuple[float, float, float]:
    """Onto a globe of radius 1 seen from the front: x right, y down, z near."""
    a, b = math.radians(lon + spin), math.radians(lat)
    x, y, z = math.cos(b) * math.sin(a), math.sin(b), math.cos(b) * math.cos(a)
    tilt = math.radians(18)
    y, z = y * math.cos(tilt) - z * math.sin(tilt), y * math.sin(tilt) + z * math.cos(tilt)
    return x, -y, z


class Globe(tk.Canvas):
    def __init__(self, parent: tk.Widget, size: int = 250) -> None:
        self.size = ui.scale(parent, size)
        super().__init__(parent, width=self.size, height=self.size, bg=parent["bg"],
                         highlightthickness=0)
        self.points = land_points()
        self.spin = -20.0  # start facing Europe and Africa
        self.phase = 0.0
        self.running = True
        self.centre = self.size / 2
        self.radius = self.size * 0.33  # leaves room for the beams
        self.draw_frame()
        self.lines = [self.create_line(0, 0, 0, 0, fill="#1c5a99") for _ in range(6)]
        self.dots = [self.create_oval(0, 0, 0, 0, outline="") for _ in self.points]
        self.scan = self.create_line(0, 0, 0, 0, fill="#8ff0ff")
        self.beams = []
        for name, lon, lat in BEAMS:
            beam = self.create_line(0, 0, 0, 0, fill="#5ee7ff")
            tip = self.create_oval(0, 0, 0, 0, outline="#5ee7ff")
            pulse = self.create_oval(0, 0, 0, 0, fill="#e6fbff", outline="")
            label = self.create_text(0, 0, text=name, fill="#a9e4ff",
                                     font=("Segoe UI", 7, "bold"))
            self.beams.append((lon, lat, beam, tip, pulse, label))
        self.orbit = self.create_line(0, 0, 0, 0, fill="#2b6fb3", smooth=True, dash=(2, 4))
        self.satellites = [self.create_oval(0, 0, 0, 0, fill="#e6fbff", outline="#5ee7ff",
                                            width=2) for _ in range(2)]
        self.draw()
        self.tick()

    def orbit_point(self, angle: float) -> tuple[float, float]:
        """A point on the tilted orbit around the globe."""
        x, y = math.cos(angle) * self.radius * 1.42, math.sin(angle) * self.radius * .42
        tilt = -0.35
        return (self.centre + x * math.cos(tilt) - y * math.sin(tilt),
                self.centre + x * math.sin(tilt) + y * math.cos(tilt))

    def draw_orbit(self) -> None:
        # Only the near half is drawn, so the orbit seems to pass behind the Earth.
        points = [v for step in range(25) for v in self.orbit_point(step * math.pi / 24)]
        self.coords(self.orbit, *points)
        for index, item in enumerate(self.satellites):
            angle = (self.phase * 1.1 + index * math.pi) % (2 * math.pi)
            x, y = self.orbit_point(angle)
            behind = angle > math.pi and math.hypot(x - self.centre, y - self.centre) < self.radius
            self.itemconfigure(item, state="hidden" if behind else "normal")
            size = 3 if angle <= math.pi else 1.5
            self.coords(item, x - size, y - size, x + size, y + size)

    def draw_frame(self) -> None:
        c, r = self.centre, self.radius
        for extra, colour in ((9, "#0b1f42"), (5, "#12396e"), (1, "#38a8ff")):
            self.create_oval(c - r - extra, c - r - extra, c + r + extra, c + r + extra,
                             outline=colour, width=2)
        for latitude in (-30, 0, 30):  # circles of latitude
            self.create_line(*self.path([(lon, latitude) for lon in range(-180, 181, 12)], 0),
                             fill="#17406f")

    def path(self, places: list[tuple[float, float]], spin: float) -> list[float]:
        """Screen coordinates of the front-facing part of a line on the globe."""
        coords: list[float] = []
        for lon, lat in places:
            x, y, z = project(lon, lat, spin)
            if z >= 0:
                coords += [self.centre + x * self.radius, self.centre + y * self.radius]
        return coords if len(coords) >= 4 else [-5, -5, -5, -5]

    def draw(self) -> None:
        c, r = self.centre, self.radius
        for index, line in enumerate(self.lines):  # meridians
            front = [(index * 60, lat) for lat in range(-90, 91, 10)]
            self.coords(line, *self.path(front, self.spin))
        dot = self.size / 190
        for item, (lon, lat) in zip(self.dots, self.points):
            x, y, z = project(lon, lat, self.spin)
            px, py = c + x * r, c + y * r
            # Far-side land shows faintly through the hologram.
            size = dot if z > 0 else dot * 0.6
            colour = "#b8f6ff" if z > 0.6 else "#45bdf0" if z > 0 else "#173f6b"
            self.coords(item, px - size, py - size, px + size, py + size)
            self.itemconfigure(item, fill=colour)
        self.draw_orbit()
        height = -0.95 + (self.phase % 1.9)
        half = math.sqrt(max(0.0, 1 - height * height)) * r
        self.coords(self.scan, c - half, c + height * r, c + half, c + height * r)
        for number, (lon, lat, beam, tip, pulse, label) in enumerate(self.beams):
            x, y, z = project(lon, lat, self.spin)
            visible = z > -0.15  # a continent shoots its beam while it faces us
            for item in (beam, tip, pulse, label):
                self.itemconfigure(item, state="normal" if visible else "hidden")
            if not visible:
                continue
            sx, sy = c + x * r, c + y * r
            ex, ey = c + x * r * 1.34, c + y * r * 1.34
            self.coords(beam, sx, sy, ex, ey)
            self.coords(tip, ex - 2, ey - 2, ex + 2, ey + 2)
            t = (self.phase * 1.4 + number * 0.23) % 1.0  # a spark travelling outward
            qx, qy = sx + (ex - sx) * t, sy + (ey - sy) * t
            self.coords(pulse, qx - 2, qy - 2, qx + 2, qy + 2)
            self.coords(label, c + x * r * 1.45, c + y * r * 1.45)
            left, _, right, _ = self.bbox(label)  # keep long names inside the canvas
            self.move(label, max(0, 1 - left) - max(0, right - self.size + 1), 0)

    def tick(self) -> None:
        # Skip the drawing work while hidden or switched off.
        if self.running and self.winfo_viewable():
            self.spin = (self.spin + 1.4) % 360
            self.phase += 0.025
            self.draw()
        self.after(45, self.tick)


# The ANAKIN logo's strokes, measured from the artwork: x and y run from -1 to 1.
OUTLINE = ((0, -.69), (-1, .69), (-.64, .69), (0, -.16), (.64, .69), (1, .69), (0, -.69))
CHEVRON = ((-.35, .69), (0, .27), (.35, .69))
SPINE = ((0, -.69), (0, .27))
DEPTH = .14  # half the thickness of the 3D letter


def turn(x: float, y: float, z: float, angle: float) -> tuple[float, float]:
    """Rotate about the upright axis, then view with a little perspective."""
    across = x * math.cos(angle) + z * math.sin(angle)
    near = -x * math.sin(angle) + z * math.cos(angle)
    scale = 3.2 / (3.2 - near)
    return across * scale, y * scale


class LogoHologram(tk.Canvas):
    """The ANAKIN logo turning in 3D above a projector."""

    def __init__(self, parent: tk.Widget, height: int = 215) -> None:
        self.tall = ui.scale(parent, height)
        super().__init__(parent, width=1, height=self.tall, bg=parent["bg"],
                         highlightthickness=0)
        self.phase = 0.0
        self.running = True
        self.beam = [self.create_polygon(0, 0, 0, 0, 0, 0, fill=colour, outline="")
                     for colour in ("#09152d", "#0a1933", "#0c1e3c")]
        self.rings = [self.create_oval(0, 0, 0, 0, outline="#38a8ff") for _ in range(3)]
        thick = self.tall / 215
        style = {"capstyle": "round", "joinstyle": "round"}

        def line(colour: str, width: float) -> int:
            return self.create_line(0, 0, 0, 0, fill=colour, width=max(1, width * thick),
                                    **style)

        shapes = (OUTLINE, CHEVRON)
        # Drawn in this order: back face, edges, glow, front face.
        self.back = [(line("#23479a", 3), shape) for shape in shapes]
        self.edges = [(line("#2a62c0", 1), point) for point in OUTLINE[:-1] + CHEVRON]
        self.glow = [(line(colour, width), shape)
                     for width, colour in ((13, "#10285a"), (9, "#1c4a94")) for shape in shapes]
        self.front = [(line("#7fc4ff", 5), shape) for shape in shapes]
        self.shine = [(line("#e3f6ff", 1.4), shape) for shape in shapes]
        self.spine = line("#4f8fe0", 1.4)
        self.motes = [(self.create_oval(0, 0, 0, 0, fill="#9fe8ff", outline=""),
                       random.uniform(-1, 1), random.random(), random.uniform(.5, 1.3))
                      for _ in range(18)]
        self.scan = self.create_line(0, 0, 0, 0, fill="#bdf3ff")
        self.bind("<Configure>", lambda _: self.draw())
        self.tick()

    def draw(self) -> None:
        cx, tall = self.winfo_width() / 2, self.tall
        floor = tall * 0.92
        for index, item in enumerate(self.beam):
            top, bottom = tall * (.45 - index * .11), tall * (.11 - index * .03)
            self.coords(item, cx - bottom, floor, cx - top, tall * .14, cx + top,
                        tall * .14, cx + bottom, floor)
        for index, item in enumerate(self.rings):  # rings ripple out from the projector
            grow = (self.phase * .35 + index / 3) % 1.0
            rx, ry = tall * (.2 + grow * .3), tall * (.025 + grow * .045)
            self.coords(item, cx - rx, floor - ry, cx + rx, floor + ry)

        angle = self.phase * .9
        size = tall * .36
        middle = tall * .45 + math.sin(self.phase * 1.8) * tall * .018

        def screen(points, z: float) -> list[float]:
            coords: list[float] = []
            for x, y in points:
                px, py = turn(x, y, z, angle)
                coords += [cx + px * size, middle + py * size]
            return coords

        for item, shape in self.back:
            self.coords(item, *screen(shape, -DEPTH))
        for item, point in self.edges:
            self.coords(item, *screen([point], -DEPTH), *screen([point], DEPTH))
        for item, shape in self.glow + self.front + self.shine:
            self.coords(item, *screen(shape, DEPTH))
        self.coords(self.spine, *screen(SPINE, DEPTH))
        for item, side, start, speed in self.motes:
            rise = (start + self.phase * .12 * speed) % 1.0
            x, y = cx + side * tall * (.26 + .16 * rise), floor - rise * tall * .78
            r = 1.8 * (1 - rise)
            self.coords(item, x - r, y - r, x + r, y + r)
        y = tall * (.16 + (self.phase * .22) % .66)
        self.coords(self.scan, cx - tall * .4, y, cx + tall * .4, y)

    def tick(self) -> None:
        if self.running and self.winfo_viewable():
            self.phase += 0.038
            self.draw()
        self.after(40, self.tick)
