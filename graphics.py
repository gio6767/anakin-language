"""Windows, drawing, buttons and animation for ANAKIN programs, built on Tkinter.

A program draws first; when its last line has run, the window stays open and
reacts to clicks, keys and timers until it is closed.
"""

from pathlib import Path
from xml.sax.saxutils import escape

from errors import AnakinError, AnakinRuntimeError
from objects import Shape
from values import format_value, type_name


def number(value: object) -> float:
    if type_name(value) != "number":
        raise ValueError(f"Expected a number, got a {type_name(value)}")
    return value


class Graphics:
    def __init__(self, interpreter) -> None:
        self.interpreter = interpreter
        self.tk = None  # imported only when a program opens a window
        self.root = None
        self.canvas = None
        self.failure: Exception | None = None
        self.keys: dict[str, tuple] = {}
        self.images: list = []  # Tk forgets pictures that nothing refers to

    # The window

    def window(self, node, title="ANAKIN", width=400, height=300, color="white") -> None:
        width, height = int(number(width)), int(number(height))
        if not (1 <= width <= 4000 and 1 <= height <= 4000):
            raise ValueError("A window must be between 1 and 4000 pixels")
        if not self.root:
            try:
                import tkinter
                self.root = tkinter.Tk()
            except Exception as problem:  # no Tkinter, or no screen
                raise ValueError(f"Cannot open a window: {problem}") from None
            self.tk = tkinter
            self.canvas = tkinter.Canvas(self.root, highlightthickness=0)
            self.canvas.pack()
            # The X button only ends the event loop; close() then tidies up.
            self.root.protocol("WM_DELETE_WINDOW", self.root.quit)
            self.root.report_callback_exception = lambda kind, problem, trace: self.stop(problem)
            self.root.bind("<Key>", self.key_pressed)
            self.root.attributes("-topmost", True)  # start in front of the editor
            self.root.after(300, lambda: self.root.attributes("-topmost", False))
            self.root.focus_force()
        self.root.title(format_value(title))
        self.canvas.configure(width=width, height=height, bg=self.color(color))

    def need_window(self):
        if not self.root:
            raise ValueError('Open a window first: window("My app", 400, 300)')
        return self.canvas

    def color(self, color: object) -> str:
        try:
            self.root.winfo_rgb(color)
        except Exception:
            raise ValueError(f"{format_value(color)!r} is not a color") from None
        return color

    def show(self) -> None:
        """Keep the window alive until it is closed, then report any error."""
        if self.root:
            try:
                self.root.mainloop()
            finally:
                self.close()
        if self.failure:
            failure, self.failure = self.failure, None
            raise failure

    def close(self) -> None:
        if self.root:
            root, self.root, self.canvas = self.root, None, None
            self.keys.clear()
            self.images.clear()
            for timer in root.tk.splitlist(root.tk.call("after", "info")):
                root.after_cancel(timer)
            root.destroy()

    def stop(self, problem: Exception) -> None:
        """An error inside a button or timer ends the window."""
        self.failure = self.failure or problem
        if self.root:
            self.root.quit()

    def run(self, node, function: object, *arguments: object) -> None:
        if not self.root:
            return
        try:
            self.interpreter.apply(function, list(arguments), node, "function")
        except AnakinError as problem:
            self.stop(problem)
        except RecursionError:
            self.stop(AnakinRuntimeError("Too much recursion", node.line, node.column))

    def callable(self, function: object) -> object:
        if type_name(function) not in ("function", "class"):
            raise ValueError("Expected a function")
        return function

    # Shapes

    def circle(self, node, x, y, radius, color="black"):
        canvas, x, y, r = self.need_window(), number(x), number(y), number(radius)
        return Shape(canvas.create_oval(x - r, y - r, x + r, y + r,
                                        fill=self.color(color), outline=""))

    def rectangle(self, node, x, y, width, height, color="black"):
        canvas, x, y = self.need_window(), number(x), number(y)
        return Shape(canvas.create_rectangle(x, y, x + number(width), y + number(height),
                                             fill=self.color(color), outline=""))

    def line(self, node, x1, y1, x2, y2, color="black", width=2):
        canvas = self.need_window()
        return Shape(canvas.create_line(number(x1), number(y1), number(x2), number(y2),
                                        fill=self.color(color), width=number(width)))

    def polygon(self, node, points, color="black"):
        canvas = self.need_window()
        if type_name(points) != "list" or len(points) < 6 or len(points) % 2:
            raise ValueError("Give at least three points as [x1, y1, x2, y2, x3, y3]")
        return Shape(canvas.create_polygon(*map(number, points), fill=self.color(color)))

    def draw_text(self, node, x, y, message, color="black", size=16):
        canvas = self.need_window()
        return Shape(canvas.create_text(
            number(x), number(y), text=format_value(message), fill=self.color(color),
            font=("Segoe UI", int(number(size)))))

    def picture(self, node, name, x, y):
        canvas = self.need_window()
        try:
            image = self.tk.PhotoImage(master=self.root,
                                       file=str(self.interpreter.folder / name))
        except Exception:
            raise ValueError(f"Cannot open the picture {name!r} (use PNG or GIF)") from None
        self.images.append(image)
        return Shape(canvas.create_image(number(x), number(y), image=image))

    # Changing shapes

    def shape(self, value: object) -> int:
        if not isinstance(value, Shape) or not self.need_window().coords(value.item):
            raise ValueError("Expected a shape that is still on the screen")
        return value.item

    def center(self, item: int) -> tuple[float, float]:
        coords = self.canvas.coords(item)
        xs, ys = coords[::2], coords[1::2]
        return (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2

    def move(self, node, shape, dx, dy) -> None:
        item = self.shape(shape)
        self.canvas.move(item, number(dx), number(dy))

    def move_to(self, node, shape, x, y) -> None:
        item = self.shape(shape)
        old_x, old_y = self.center(item)
        self.canvas.move(item, number(x) - old_x, number(y) - old_y)

    def position(self, node, shape) -> list:
        return [round(v, 2) for v in self.center(self.shape(shape))]

    def touching(self, node, first, second) -> bool:
        items = self.shape(first), self.shape(second)
        a, b = (self.canvas.bbox(item) for item in items)
        return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]

    def set_color(self, node, shape, color) -> None:
        item = self.shape(shape)
        self.canvas.itemconfigure(item, fill=self.color(color))

    def set_text(self, node, shape, message) -> None:
        item = self.shape(shape)
        widget = shape.widget
        if widget is None:
            self.canvas.itemconfigure(item, text=format_value(message))
        elif isinstance(widget, self.tk.Entry):
            widget.delete(0, "end")
            widget.insert(0, format_value(message))
        else:
            widget.configure(text=format_value(message))

    def erase(self, node, shape) -> None:
        item = self.shape(shape)
        self.canvas.delete(item)
        if shape.widget is not None:
            shape.widget.destroy()

    def clear(self, node) -> None:
        canvas = self.need_window()
        canvas.delete("all")
        for child in canvas.winfo_children():
            child.destroy()

    # Buttons and boxes

    def button(self, node, x, y, label, function):
        canvas, function = self.need_window(), self.callable(function)
        widget = self.tk.Button(canvas, text=format_value(label), font=("Segoe UI", 11),
                                padx=10, command=lambda: self.run(node, function))
        return Shape(canvas.create_window(number(x), number(y), window=widget), widget)

    def input_box(self, node, x, y, width=20):
        canvas = self.need_window()
        widget = self.tk.Entry(canvas, width=int(number(width)), font=("Segoe UI", 12))
        return Shape(canvas.create_window(number(x), number(y), window=widget), widget)

    def read_box(self, node, box) -> str:
        self.shape(box)
        if not isinstance(box.widget, self.tk.Entry):
            raise ValueError("read_box() needs an input box")
        return box.widget.get()

    # Keys, clicks and time

    def on_key(self, node, key, function) -> None:
        self.need_window()
        self.keys[format_value(key).lower()] = (node, self.callable(function))

    def key_pressed(self, event) -> None:
        if handler := self.keys.get(event.keysym.lower()):
            self.run(*handler)

    def on_click(self, node, function) -> None:
        canvas, function = self.need_window(), self.callable(function)
        canvas.bind("<Button-1>", lambda event: self.run(node, function, event.x, event.y))

    def every(self, node, seconds, function) -> None:
        delay = max(10, int(number(seconds) * 1000))
        self.need_window()
        function = self.callable(function)

        def tick() -> None:
            self.run(node, function)
            if self.root and not self.failure:
                self.root.after(delay, tick)

        self.root.after(delay, tick)

    def after(self, node, seconds, function) -> None:
        self.need_window()
        function = self.callable(function)
        self.root.after(max(0, int(number(seconds) * 1000)), lambda: self.run(node, function))

    def close_window(self, node) -> None:
        if self.root:
            self.root.quit()

    # Popups and saving

    def alert(self, node, message) -> None:
        self.dialog(lambda boxes, parent: boxes[0].showinfo(
            "ANAKIN", format_value(message), parent=parent))

    def prompt(self, node, question) -> str:
        answer = self.dialog(lambda boxes, parent: boxes[1].askstring(
            "ANAKIN", format_value(question), parent=parent))
        return answer or ""

    def dialog(self, show):
        """Popups work with or without an open window."""
        try:
            import tkinter
            from tkinter import messagebox, simpledialog
            parent = self.root or tkinter.Tk()
        except Exception as problem:
            raise ValueError(f"Cannot show a popup: {problem}") from None
        if not self.root:
            parent.withdraw()
        try:
            return show((messagebox, simpledialog), parent)
        finally:
            if parent is not self.root:
                parent.destroy()

    def save_picture(self, node, name) -> None:
        """Save the drawing as an SVG file (buttons and loaded pictures are left out)."""
        canvas = self.need_window()

        def hex_color(color: str) -> str:
            if not color:
                return "none"
            return "#" + "".join(f"{part // 257:02x}" for part in self.root.winfo_rgb(color))

        width, height = canvas["width"], canvas["height"]
        parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}">',
                 f'<rect width="100%" height="100%" fill="{hex_color(canvas["bg"])}"/>']
        for item in canvas.find_all():
            kind, c = canvas.type(item), canvas.coords(item)
            if kind not in ("oval", "rectangle", "line", "polygon", "text"):
                continue
            fill = hex_color(canvas.itemcget(item, "fill"))
            points = " ".join(f"{x},{y}" for x, y in zip(c[::2], c[1::2]))
            if kind == "oval":
                parts.append(f'<ellipse cx="{(c[0] + c[2]) / 2}" cy="{(c[1] + c[3]) / 2}" '
                             f'rx="{(c[2] - c[0]) / 2}" ry="{(c[3] - c[1]) / 2}" fill="{fill}"/>')
            elif kind == "rectangle":
                parts.append(f'<rect x="{c[0]}" y="{c[1]}" width="{c[2] - c[0]}" '
                             f'height="{c[3] - c[1]}" fill="{fill}"/>')
            elif kind == "line":
                parts.append(f'<polyline points="{points}" fill="none" stroke="{fill}" '
                             f'stroke-width="{canvas.itemcget(item, "width")}"/>')
            elif kind == "polygon":
                parts.append(f'<polygon points="{points}" fill="{fill}"/>')
            else:
                size = canvas.itemcget(item, "font").split()[-1]
                parts.append(f'<text x="{c[0]}" y="{c[1]}" fill="{fill}" font-size="{size}pt" '
                             f'font-family="Segoe UI, sans-serif" text-anchor="middle" '
                             f'dominant-baseline="middle">'
                             f'{escape(canvas.itemcget(item, "text"))}</text>')
        path: Path = self.interpreter.folder / name
        path.write_text("\n".join(parts + ["</svg>"]), encoding="utf-8")


# name: (fewest arguments, most arguments)
FUNCTIONS = {
    "window": (0, 4), "circle": (3, 4), "rectangle": (4, 5), "line": (4, 6),
    "polygon": (1, 2), "draw_text": (3, 5), "picture": (3, 3), "move": (3, 3),
    "move_to": (3, 3), "position": (1, 1), "touching": (2, 2), "set_color": (2, 2),
    "set_text": (2, 2), "erase": (1, 1), "clear": (0, 0), "button": (4, 4),
    "input_box": (2, 3), "read_box": (1, 1), "on_key": (2, 2), "on_click": (1, 1),
    "every": (2, 2), "after": (2, 2), "close_window": (0, 0), "alert": (1, 1),
    "prompt": (1, 1), "save_picture": (1, 1),
}
