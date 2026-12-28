"""ANAKIN Studio: the workspace for writing and running .ani programs."""

import math
import os
import queue
import re
import sys
import tempfile
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import settings
import widgets as ui
from cradle import Splash
from editor import Editor
from hologram import Globe, LogoHologram
from runner import Runner

ASSETS = Path(__file__).resolve().parent / "assets"
VERSION = "0.1.0"
FILE_TYPES = [("ANAKIN programs", "*.ani"), ("All files", "*.*")]
HIDDEN = {"__pycache__"}
MAX_OUTPUT_LINES = 2000
ERROR_LINE = re.compile(r"(?:Syntax|Runtime) error at line (\d+)")
STARTER = ('# Hello, World! in Anakin\n\nname = ask "What is your name? "\n\n'
           'say "Welcome to Anakin, " + name\n\nrepeat 3:\n'
           '    say "May the Force be with you!"\n')
SNIPPETS = {
    "say": 'say "Hello"\n',
    "ask": 'answer = ask "Question: "\n',
    "if / else": 'if answer == "yes":\n    say "Great"\nelse:\n    say "Okay"\n',
    "repeat": 'repeat 5:\n    say "Hello"\n',
    "while": 'count = 3\nwhile count > 0:\n    say count\n    count = count - 1\n',
    "for": 'for item in ["a", "b", "c"]:\n    say item\n',
    "try / catch": 'try:\n    say number(ask "Number: ")\ncatch problem:\n    say problem\n',
    "window app": ('window("My app", 400, 250, "#0b1630")\n'
                   'title = draw_text(200, 80, "Hello!", "#8fd6ff", 28)\n\n'
                   'func clicked():\n    set_text(title, "You clicked!")\n\n'
                   'button(200, 170, "Click me", clicked)\n'),
    "animation": ('window("Bounce", 400, 300, "#0b1630")\nball = circle(50, 150, 20, "#38a8ff")\n'
                  'speed = 4\n\nfunc step():\n    global speed\n    move(ball, speed, 0)\n'
                  '    x, y = position(ball)\n    if x > 380 or x < 20:\n        speed = -speed\n\n'
                  'every(0.02, step)\n'),
    "class": ('class Dog:\n    func init(self, name):\n        self.name = name\n'
              '    func bark(self):\n        say f"{self.name} says woof"\n\nDog("Rex").bark()\n'),
    "function": 'func greet(name):\n    say "Hello, " + name\n',
}
GUIDE = """BASICS
say "Hi"                       print
name = ask "Name? "            read what the user types
age = number(ask "Age? ")      read a number
x += 1      -=  *=  /=         change a variable
+ - * / // % **                maths
== != < <= > >= and or not in  tests
true  false  nothing           special values

FLOW
if x > 1:  elif x == 1:  else:
repeat 5:            while x < 9:
for item in items:   for i in range(10):
break   continue

LISTS AND DICTIONARIES
items = [1, 2, 3]        items[0]   items[1:]
ages = {"Ana": 16}       ages["Ana"] = 17

FUNCTIONS
func add(a, b=1):        add(2)   add(2, b=5)
double = func(x) => x * 2
global score             change an outer variable

CLASSES
class Dog(Animal):
    func init(self, name):
        self.name = name

MORE
f"Hi {name}"             a, b = b, a
x if x > 0 else -x       [n * 2 for n in items if n > 1]
items.append(4)          "hi".upper()
try:  catch e:  finally: fail("message")
use "tools.ani"          use "tools.ani" as tools

BUILT IN
length text number kind range enumerate zip items
append insert remove pop sort reverse copy find
sum min max abs round floor ceil sqrt random choice
upper lower strip split join replace starts_with ends_with
keys values map filter
read_file write_file append_file file_exists
wait time fetch to_json from_json

APPS AND DRAWING
window("Title", 400, 300, "white")
circle(x, y, radius, color)     rectangle(x, y, w, h, color)
line(x1, y1, x2, y2, color)     polygon([x1, y1, ...], color)
draw_text(x, y, words, color, size)     picture("a.png", x, y)
button(x, y, label, function)   input_box(x, y)  read_box(box)
move move_to position touching set_color set_text erase clear
on_key("Left", f)  on_click(f)  every(seconds, f)  after(s, f)
alert(message)  prompt(question)  save_picture("art.svg")"""


class Studio:
    def __init__(self, root: tk.Tk, start: Path | None = None, splash: bool = True) -> None:
        self.root = root
        self.preferences = settings.load()
        self.editors: list[Editor] = []
        self.current: Editor | None = None
        self.runner: Runner | None = None
        self.repl: Runner | None = None
        self.scratch = tempfile.TemporaryDirectory()
        documents = Path.home() / "Documents" / "ANAKIN"
        self.folder = documents if documents.is_dir() else Path.cwd()
        self.ui_font = ui.family("Segoe UI", "DejaVu Sans")
        self.code_font = ui.family("Cascadia Code", "Consolas", "DejaVu Sans Mono")
        self.build_window()
        if start:
            self.folder = start.resolve().parent
            self.open_path(start)
        if not self.current:
            self.new(STARTER, "welcome.ani")
        self.show_side("explorer")
        root.protocol("WM_DELETE_WINDOW", self.close)
        if splash and self.preferences["splash"]:
            Splash(root, lambda: self.current.text.focus_set())

    # Small building blocks

    def px(self, pixels: float) -> int:
        return ui.scale(self.root, pixels)

    def font(self, size: int = 10, weight: str = "normal") -> tuple[str, int, str]:
        return (self.ui_font, size, weight)

    def label(self, parent: tk.Widget, text: str, size: int = 9,
              colour: str = ui.MUTED, weight: str = "normal") -> tk.Label:
        return tk.Label(parent, text=text, bg=parent["bg"], fg=colour,
                        font=self.font(size, weight))

    def link(self, parent: tk.Widget, text: str, command, size: int = 10,
             colour: str = ui.MUTED) -> tk.Label:
        label = self.label(parent, text, size, colour)
        label.configure(cursor="hand2", padx=self.px(8))
        label.bind("<Button-1>", lambda _: command())
        label.bind("<Enter>", lambda _: label.configure(fg=ui.SKY))
        label.bind("<Leave>", lambda _: label.configure(fg=colour))
        return label

    def button(self, parent: tk.Widget, text: str, command, **style) -> ui.Button:
        style.setdefault("font", self.font())
        return ui.Button(parent, text, command, **style)

    def menu(self, **options) -> tk.Menu:
        return tk.Menu(self.root, tearoff=False, bg=ui.PANEL, fg=ui.TEXT,
                       activebackground=ui.ACTIVE, activeforeground=ui.SKY,
                       borderwidth=0, font=self.font(), **options)

    def line(self, parent: tk.Widget, side: str) -> None:
        horizontal = side in ("top", "bottom")
        tk.Frame(parent, bg=ui.BORDER, height=1, width=1).pack(
            side=side, fill="x" if horizontal else "y")

    def load_logo(self, size: int) -> tk.PhotoImage | None:
        try:
            return tk.PhotoImage(master=self.root, file=str(ASSETS / f"logo{size}.png"))
        except tk.TclError:
            return None  # the editor still works without its picture

    # Layout

    def build_window(self) -> None:
        width = min(self.px(1280), self.root.winfo_screenwidth())
        height = min(self.px(760), self.root.winfo_screenheight() - self.px(80))
        self.root.geometry(f"{width}x{height}")
        self.root.minsize(self.px(860), self.px(560))
        self.root.configure(bg=ui.BASE)
        self.root.title("ANAKIN Studio")
        self.icon = self.load_logo(256)
        if self.icon:
            self.root.iconphoto(True, self.icon)
        small = self.load_logo(48)
        self.file_icon = small.subsample(3) if small else None
        self.style_widgets()
        gap = self.px(6)
        self.build_menu_bar(gap)
        self.build_status_bar(gap)
        middle = tk.Frame(self.root, bg=ui.BASE)
        middle.pack(side="top", fill="both", expand=True, padx=gap)
        self.build_activity_bar(middle)
        self.build_side_bar(middle, height)
        panes = tk.PanedWindow(middle, orient="horizontal", sashwidth=gap,
                               borderwidth=0, bg=ui.BASE)
        panes.pack(side="left", fill="both", expand=True, padx=(gap, 0))
        space = width - self.px(84 + 290) - 5 * gap  # beside the two side cards
        panes.add(self.build_editor_area(panes), width=round(space * 0.6),
                  minsize=self.px(300), stretch="always")
        panes.add(self.build_output_area(panes), width=round(space * 0.4),
                  minsize=self.px(240), stretch="always")
        keys = {"<F5>": self.run, "<Control-Return>": self.run, "<Control-s>": self.save,
                "<Control-o>": self.open, "<Control-n>": self.new,
                "<Control-w>": self.close_current}
        self.shortcuts = keys
        for key, command in keys.items():
            self.root.bind(key, lambda event, run=command: (run(), "break")[1])

    def style_widgets(self) -> None:
        style = ttk.Style(self.root)
        style.theme_use("clam")
        style.layout("Vertical.TScrollbar", [("Vertical.Scrollbar.trough", {
            "sticky": "ns", "children": [("Vertical.Scrollbar.thumb", {"expand": "1"})]})])
        style.configure("Vertical.TScrollbar", background=ui.ACTIVE, troughcolor=ui.EDITOR,
                        bordercolor=ui.EDITOR, lightcolor=ui.ACTIVE, darkcolor=ui.ACTIVE,
                        borderwidth=0, width=self.px(9))
        style.map("Vertical.TScrollbar",
                  background=[("disabled", ui.EDITOR), ("active", ui.ACCENT)],
                  troughcolor=[("disabled", ui.EDITOR)],
                  bordercolor=[("disabled", ui.EDITOR)],
                  lightcolor=[("disabled", ui.EDITOR)],
                  darkcolor=[("disabled", ui.EDITOR)])

    def build_menu_bar(self, gap: int) -> None:
        card = ui.Card(self.root, ui.PANEL, fit_height=True, inset=6)
        card.pack(side="top", fill="x", padx=gap, pady=gap)
        bar = card.body
        self.logo = self.load_logo(32)
        if self.logo:
            tk.Label(bar, image=self.logo, bg=ui.PANEL).pack(
                side="left", padx=(self.px(8), self.px(6)))
        self.label(bar, "A N A K I N", 11, ui.SKY, "bold").pack(
            side="left", padx=(0, self.px(24)))

        def edit(event: str):
            return lambda: self.current.text.event_generate(event)

        insert = self.menu()
        for name, code in SNIPPETS.items():
            insert.add_command(label=name,
                               command=lambda c=code: self.current.insert_snippet(c))
        menus = {
            "File": [("New", "Ctrl+N", self.new), ("Open...", "Ctrl+O", self.open),
                     ("Open folder...", "", self.choose_folder), ("Save", "Ctrl+S", self.save),
                     ("Close tab", "Ctrl+W", self.close_current), ("Exit", "", self.close)],
            "Edit": [("Undo", "Ctrl+Z", edit("<<Undo>>")), ("Redo", "", edit("<<Redo>>")),
                     ("Cut", "Ctrl+X", edit("<<Cut>>")), ("Copy", "Ctrl+C", edit("<<Copy>>")),
                     ("Paste", "Ctrl+V", edit("<<Paste>>"))],
            "Run": [("Run program", "F5", self.run), ("Stop", "", self.stop)],
            "View": [("Explorer", "", lambda: self.show_side("explorer")),
                     ("Search", "", lambda: self.show_side("search")),
                     ("Output", "", lambda: self.show_panel("output")),
                     ("Terminal", "", lambda: self.show_panel("terminal"))],
            "Help": [("Language guide", "", self.show_guide), ("About", "", self.about)],
        }
        for title, entries in menus.items():
            menu = self.menu()
            for name, keys, command in entries:
                menu.add_command(label=name, accelerator=keys, command=command)
            if title == "Edit":
                menu.add_cascade(label="Insert", menu=insert)

            def show(m=menu) -> None:
                m.tk_popup(*self.root.winfo_pointerxy())

            self.button(bar, title, show, fill=ui.PANEL).pack(side="left", padx=self.px(2))
        card.fit()

    def build_status_bar(self, gap: int) -> None:
        card = ui.Card(self.root, ui.PANEL, radius=12, inset=4, fit_height=True)
        card.pack(side="bottom", fill="x", padx=gap, pady=gap)
        bar = card.body
        size = self.px(12)
        self.dot = tk.Canvas(bar, width=size, height=size, bg=ui.PANEL, highlightthickness=0)
        self.dot.pack(side="left", padx=(self.px(12), self.px(6)))
        self.dot.create_oval(1, 1, size - 1, size - 1, fill=ui.GREEN, outline="")
        self.status = self.label(bar, "Ready", 9, ui.TEXT)
        self.status.pack(side="left")
        self.link(bar, "\u25b7", self.run, 11).pack(side="right", padx=self.px(8))
        self.kind = self.label(bar, "ANI", colour=ui.CYAN)
        self.kind.pack(side="right", padx=self.px(10))
        for text in ("UTF-8", "Spaces: 4"):
            self.label(bar, text).pack(side="right", padx=self.px(10))
        self.position = self.label(bar, "Ln 1, Col 1")
        self.position.pack(side="right", padx=self.px(10))
        card.fit()

    def set_status(self, text: str, colour: str = ui.GREEN) -> None:
        self.status.configure(text=text)
        self.dot.itemconfigure(1, fill=colour)

    def pulse(self, step: int = 0) -> None:
        """The status light breathes while a program runs."""
        if not self.runner:
            return
        amount = (1 - math.cos(step / 6)) / 2
        self.dot.itemconfigure(1, fill=ui.blend("#14417a", ui.CYAN, amount))
        self.root.after(50, self.pulse, step + 1)

    def build_activity_bar(self, parent: tk.Widget) -> None:
        card = ui.Card(parent, ui.PANEL, width=84)
        card.pack(side="left", fill="y")
        self.activity: dict[str, tk.Canvas] = {}
        actions = {"explorer": lambda: self.show_side("explorer"),
                   "search": lambda: self.show_side("search"), "run": self.run,
                   "guide": self.show_guide,
                   "settings": lambda: self.show_side("settings")}
        for name in ui.ICONS:
            item = tk.Canvas(card.body, width=self.px(70), height=self.px(66), bg=ui.PANEL,
                             highlightthickness=0, cursor="hand2")
            item.pack(side="top", pady=self.px(2))
            item.bind("<Button-1>", lambda _, run=actions[name]: run())
            self.activity[name] = item
        self.paint_activity("explorer")

    def paint_activity(self, active: str) -> None:
        for name, item in self.activity.items():
            item.delete("all")
            chosen = name == active
            colour = ui.CYAN if chosen else ui.MUTED
            if chosen:
                ui.rounded(item, self.px(3), 0, self.px(67), self.px(65), self.px(14),
                           fill=ui.ACTIVE, outline=ui.ACCENT)
            ui.draw_icon(item, name, self.px(35), self.px(24), self.px(21), colour)
            item.create_text(self.px(35), self.px(50), text=name.title(), fill=colour,
                             font=self.font(8))

    def build_side_bar(self, parent: tk.Widget, height: int) -> None:
        card = ui.Card(parent, ui.SIDEBAR, width=290)
        card.pack(side="left", fill="y", padx=(self.px(6), 0))
        side = card.body
        side.pack_propagate(False)

        brand = tk.Frame(side, bg=ui.SIDEBAR)
        brand.pack(side="bottom", fill="x")
        title = tk.Frame(brand, bg=ui.SIDEBAR)
        title.pack(side="top")
        self.brand_logo = self.load_logo(32)
        if self.brand_logo:
            tk.Label(title, image=self.brand_logo, bg=ui.SIDEBAR).pack(
                side="left", padx=self.px(8))
        self.label(title, "A N A K I N", 15, ui.SKY, "bold").pack(side="left")
        # Smaller on short screens, so the file list keeps some room.
        size = max(170, min(270, round(height * 0.30 / self.px(100) * 100)))
        self.globe = Globe(brand, size)
        self.tagline = self.label(brand, "Simple syntax. Powerful possibilities.", 9)
        self.tagline.pack(side="bottom", pady=(0, self.px(6)))
        self.toggle_globe()

        self.side_title = self.label(side, "", 9, ui.CYAN, "bold")
        self.side_title.pack(anchor="w", padx=self.px(12), pady=self.px(8))
        self.views = {name: tk.Frame(side, bg=ui.SIDEBAR)
                      for name in ("explorer", "search", "settings")}
        self.build_explorer(self.views["explorer"])
        self.build_search(self.views["search"])
        self.build_settings(self.views["settings"])

    def build_explorer(self, view: tk.Frame) -> None:
        style = ttk.Style(self.root)
        style.layout("Anakin.Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
        style.configure("Anakin.Treeview", background=ui.SIDEBAR, foreground=ui.TEXT,
                        fieldbackground=ui.SIDEBAR, borderwidth=0, rowheight=self.px(28),
                        font=self.font())
        style.map("Anakin.Treeview", background=[("selected", ui.ACTIVE)],
                  foreground=[("selected", ui.SKY)])
        self.tree = ttk.Treeview(view, style="Anakin.Treeview", show="tree",
                                 selectmode="browse")
        self.tree.pack(fill="both", expand=True, padx=self.px(6))
        self.tree.bind("<<TreeviewOpen>>", lambda _: self.fill_tree(self.tree.focus()))
        self.tree.bind("<ButtonRelease-1>", self.pick_file)
        self.tree.bind("<Return>", self.pick_file)

    def build_search(self, view: tk.Frame) -> None:
        self.query = self.entry(view)
        self.query.pack(fill="x", padx=self.px(12), ipady=self.px(5))
        self.query.bind("<Return>", lambda _: self.search())
        self.label(view, "Type a word and press Enter").pack(anchor="w", padx=self.px(12))
        self.results = tk.Listbox(
            view, bg=ui.SIDEBAR, fg=ui.TEXT, font=self.font(9), borderwidth=0,
            highlightthickness=0, selectbackground=ui.ACTIVE, activestyle="none")
        self.results.pack(fill="both", expand=True, padx=self.px(12), pady=self.px(8))
        self.results.bind("<<ListboxSelect>>", self.open_result)
        self.matches: list[tuple[Path, int]] = []

    def build_settings(self, view: tk.Frame) -> None:
        row = tk.Frame(view, bg=ui.SIDEBAR)
        row.pack(fill="x", padx=self.px(12), pady=self.px(6))
        self.label(row, "Code size", 10, ui.TEXT).pack(side="left")
        self.button(row, "+", lambda: self.resize_code(1), width=30).pack(side="right")
        self.button(row, "\u2212", lambda: self.resize_code(-1), width=30).pack(
            side="right", padx=self.px(4))
        self.switches: dict[str, tk.BooleanVar] = {}
        for key, text in (("splash", "Loading animation"), ("hologram", "Holograms")):
            value = tk.BooleanVar(self.root, self.preferences[key])
            self.switches[key] = value
            tk.Checkbutton(view, text=text, variable=value, command=self.apply_switches,
                           bg=ui.SIDEBAR, fg=ui.TEXT, selectcolor=ui.RAISED,
                           activebackground=ui.SIDEBAR, activeforeground=ui.SKY,
                           highlightthickness=0, font=self.font()).pack(
                               anchor="w", padx=self.px(8), pady=self.px(3))

    def entry(self, parent: tk.Widget) -> tk.Entry:
        return tk.Entry(parent, bg=ui.RAISED, fg=ui.TEXT, insertbackground=ui.SKY,
                        font=(self.code_font, 11), borderwidth=0, highlightthickness=1,
                        highlightbackground=ui.BORDER, highlightcolor=ui.ACCENT)

    def build_editor_area(self, parent: tk.Widget) -> tk.Widget:
        card = ui.Card(parent, ui.EDITOR)
        area = card.body
        strip = tk.Frame(area, bg=ui.EDITOR)
        strip.pack(fill="x", pady=(0, self.px(4)))
        self.button(strip, "\u25b6  Run", self.run, fill=ui.ACCENT, hover="#58b4ff",
                    font=self.font(10, "bold")).pack(side="right", padx=self.px(4))
        self.button(strip, "\u25a0", self.stop, width=36).pack(side="right")
        self.tabs = tk.Frame(strip, bg=ui.EDITOR)
        self.tabs.pack(side="left", fill="y")
        self.editor_holder = tk.Frame(area, bg=ui.EDITOR)
        self.editor_holder.pack(fill="both", expand=True)
        return card

    def build_output_area(self, parent: tk.Widget) -> tk.Widget:
        card = ui.Card(parent, ui.EDITOR)
        area = card.body
        strip = tk.Frame(area, bg=ui.EDITOR)
        strip.pack(fill="x", pady=(0, self.px(4)))
        self.strip = strip
        self.panel_tabs: dict[str, tk.Frame] = {}
        for name in ("output", "terminal"):
            holder = tk.Frame(strip, bg=ui.EDITOR)
            holder.pack(side="left", padx=(0, self.px(4)))
            self.panel_tabs[name] = holder
        self.link(strip, "Clear", self.clear).pack(side="right")
        self.link(strip, "Copy", self.copy).pack(side="right")

        self.hologram_area = tk.Frame(area, bg=ui.EDITOR)
        heading = tk.Frame(self.hologram_area, bg=ui.EDITOR)
        heading.pack()
        if self.brand_logo:
            tk.Label(heading, image=self.brand_logo, bg=ui.EDITOR).pack(
                side="left", padx=self.px(6))
        self.label(heading, "A N A K I N", 11, ui.SKY, "bold").pack(side="left")
        self.emblem = LogoHologram(self.hologram_area,
                                     min(215, round(self.root.winfo_screenheight() * 0.26
                                                / self.px(100) * 100)))
        self.emblem.pack(fill="x")
        self.toggle_emblem()

        self.input_row = tk.Frame(area, bg=ui.EDITOR)
        self.label(self.input_row, "\u203a ", 14, ui.SKY, "bold").pack(side="left")
        self.answer = self.entry(self.input_row)
        self.answer.pack(side="left", fill="x", expand=True, ipady=self.px(6))
        self.answer.bind("<Return>", self.send_answer)

        self.consoles: dict[str, tk.Text] = {}
        for name in ("output", "terminal"):
            console = tk.Text(area, bg=ui.EDITOR, fg=ui.TEXT, borderwidth=0, wrap="word",
                              highlightthickness=0, font=(self.code_font, 11),
                              padx=self.px(16), pady=self.px(12), state="disabled",
                              width=20, height=5, selectbackground="#23447d")
            console.tag_configure("note", foreground=ui.MUTED)
            self.consoles[name] = console
        self.write("output", "Press F5 or Run to start your program.\n", "note")
        self.panel = ""
        self.show_panel("output")
        return card

    # Side bar

    def show_side(self, name: str) -> None:
        self.paint_activity(name)
        self.side_title.configure(text=name.upper())
        for view in self.views.values():
            view.pack_forget()
        self.views[name].pack(fill="both", expand=True)
        if name == "explorer":
            self.refresh_tree()
        elif name == "search":
            self.query.focus_set()

    def refresh_tree(self) -> None:
        expanded = {item for item in self.all_items() if self.tree.item(item, "open")}
        self.tree.delete(*self.tree.get_children())
        root = str(self.folder)
        self.tree.insert("", "end", iid=root, open=True,
                         text=f" \U0001f4c1 {self.folder.name or root}")
        self.fill_tree(root)
        for item in sorted(expanded, key=len):
            if self.tree.exists(item):
                self.fill_tree(item)
                self.tree.item(item, open=True)
        self.select_in_tree()

    def all_items(self, parent: str = "") -> list[str]:
        found = []
        for item in self.tree.get_children(parent):
            found += [item, *self.all_items(item)]
        return found

    def fill_tree(self, folder: str) -> None:
        """List one folder. Subfolders are filled when they are opened."""
        if not folder or not Path(folder).is_dir():
            return
        self.tree.delete(*self.tree.get_children(folder))
        try:
            entries = [p for p in Path(folder).iterdir()
                       if not p.name.startswith(".") and p.name not in HIDDEN]
        except OSError:
            return
        for path in sorted(entries, key=lambda p: (not p.is_dir(), p.name.lower()))[:500]:
            if path.is_dir():
                self.tree.insert(folder, "end", iid=str(path), text=f" \U0001f4c1 {path.name}")
                self.tree.insert(str(path), "end")  # placeholder, so it can be opened
            else:
                icon = self.file_icon if path.suffix.lower() == ".ani" else None
                options = {"image": icon} if icon else {}
                self.tree.insert(folder, "end", iid=str(path), text=f" {path.name}", **options)

    def select_in_tree(self) -> None:
        path = self.current.path if self.current else None
        if path and self.tree.exists(str(path)):
            self.tree.selection_set(str(path))
        else:
            self.tree.selection_set(())

    def pick_file(self, _event: object = None) -> None:
        item = self.tree.focus()
        if item and Path(item).is_file():
            self.open_path(Path(item))

    def choose_folder(self) -> None:
        name = filedialog.askdirectory(initialdir=self.folder)
        if name:
            self.folder = Path(name).resolve()
            self.show_side("explorer")

    def search(self) -> None:
        word = self.query.get().lower()
        self.results.delete(0, "end")
        self.matches = []
        if not word:
            return
        looked = 0
        for folder, subfolders, names in os.walk(self.folder):
            subfolders[:] = [d for d in subfolders if not d.startswith(".") and d not in HIDDEN]
            for name in sorted(names):
                if not name.lower().endswith(".ani"):
                    continue
                looked += 1
                path = Path(folder) / name
                try:
                    lines = path.read_text(encoding="utf-8-sig").splitlines()
                except (OSError, UnicodeDecodeError):
                    continue
                for number, text in enumerate(lines, start=1):
                    if word in text.lower() and len(self.matches) < 200:
                        self.matches.append((path, number))
                        self.results.insert("end", f"{name}:{number}  {text.strip()}")
            if looked >= 500:
                break
        if not self.matches:
            self.results.insert("end", "No matches")

    def open_result(self, _event: object = None) -> None:
        chosen = self.results.curselection()
        if chosen and chosen[0] < len(self.matches):
            path, line = self.matches[chosen[0]]
            self.open_path(path)
            self.current.text.mark_set("insert", f"{line}.0")
            self.current.text.see("insert")
            self.current.text.focus_set()
            self.show_position()

    def resize_code(self, step: int) -> None:
        self.preferences["font_size"] = min(28, max(8, self.preferences["font_size"] + step))
        font = (self.code_font, self.preferences["font_size"])
        for editor in self.editors:
            editor.text.configure(font=font)
            editor.numbers.configure(font=font)
        settings.save(self.preferences)

    def apply_switches(self) -> None:
        for key, value in self.switches.items():
            self.preferences[key] = value.get()
        self.toggle_globe()
        self.toggle_emblem()
        settings.save(self.preferences)

    def toggle_globe(self) -> None:
        self.globe.running = self.preferences["hologram"]
        if self.globe.running:
            self.globe.pack(side="top", before=self.tagline)
        else:
            self.globe.pack_forget()

    # Tabs and files

    def add_editor(self) -> Editor:
        editor = Editor(self.editor_holder, (self.code_font, self.preferences["font_size"]),
                        self.update_tabs)
        for key, command in self.shortcuts.items():
            editor.text.bind(key, lambda event, run=command: (run(), "break")[1])
        for event in ("<KeyRelease>", "<ButtonRelease-1>"):
            editor.text.bind(event, self.show_position)
        self.editors.append(editor)
        return editor

    def select(self, editor: Editor) -> None:
        if self.current:
            self.current.pack_forget()
        self.current = editor
        editor.pack(fill="both", expand=True)
        editor.text.focus_set()
        self.update_tabs()
        self.show_position()
        self.select_in_tree()

    def update_tabs(self) -> None:
        for child in self.tabs.winfo_children():
            child.destroy()
        for editor in self.editors:
            active = editor is self.current
            colour = ui.ACTIVE if active else ui.PANEL
            text = ("\u25cf " if editor.dirty else "") + editor.name
            self.button(self.tabs, text, lambda e=editor: self.select(e), fill=colour,
                        colour=ui.TEXT if active else ui.MUTED).pack(
                            side="left", padx=(self.px(4), 0))
            self.link(self.tabs, "\u00d7", lambda e=editor: self.close_tab(e), 12).pack(
                side="left")
        self.button(self.tabs, "+", self.new, fill=ui.EDITOR, colour=ui.SKY,
                    font=self.font(13), width=34).pack(side="left", padx=self.px(4))
        if self.current:
            self.root.title(f"{self.current.name} - ANAKIN Studio")
            self.kind.configure(text="ANI" if self.current.is_program else "TEXT")

    def show_position(self, _event: object = None) -> None:
        self.current.highlight_line()
        line, column = self.current.text.index("insert").split(".")
        self.position.configure(text=f"Ln {line}, Col {int(column) + 1}")

    def new(self, content: str = "", name: str = "") -> None:
        used = {editor.name for editor in self.editors}
        if not name:
            name, number = "untitled.ani", 1
            while name in used:
                number += 1
                name = f"untitled{number}.ani"
        editor = self.add_editor()
        editor.load(content, None, name)
        self.select(editor)

    def open(self) -> None:
        name = filedialog.askopenfilename(initialdir=self.folder, filetypes=FILE_TYPES)
        if name:
            self.folder = Path(name).resolve().parent
            self.open_path(Path(name))
            self.show_side("explorer")

    def open_path(self, path: Path) -> None:
        path = path.resolve()
        for editor in self.editors:
            if editor.path == path:
                self.select(editor)
                return
        try:
            if path.stat().st_size > 1_000_000:
                raise OSError("This file is too large for the editor")
            content = path.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeDecodeError) as problem:
            messagebox.showerror("Cannot open file", str(problem))
            return
        editor = self.add_editor()
        editor.load(content, path)
        self.select(editor)

    def save(self) -> bool:
        editor = self.current
        path = editor.path
        if not path:
            name = filedialog.asksaveasfilename(
                initialdir=self.folder, initialfile=editor.name,
                defaultextension=".ani", filetypes=FILE_TYPES)
            if not name:
                return False
            path = Path(name)
        try:
            path.write_text(editor.code(), encoding="utf-8")
        except OSError as problem:
            messagebox.showerror("Cannot save file", str(problem))
            return False
        editor.path, editor.name, editor.dirty = path.resolve(), path.name, False
        editor.refresh()
        self.update_tabs()
        self.refresh_tree()
        self.set_status(f"Saved {path.name}")
        return True

    def may_discard(self, editor: Editor) -> bool:
        if not editor.dirty:
            return True
        self.select(editor)
        choice = messagebox.askyesnocancel("ANAKIN Studio", f"Save changes to {editor.name}?")
        if choice is None:
            return False
        return self.save() if choice else True

    def close_current(self) -> None:
        self.close_tab(self.current)

    def close_tab(self, editor: Editor) -> None:
        if not self.may_discard(editor):
            return
        index = self.editors.index(editor)
        self.editors.remove(editor)
        if editor is self.current:
            self.current = None
        editor.destroy()
        if not self.editors:
            self.new()
        elif not self.current:
            self.select(self.editors[min(index, len(self.editors) - 1)])
        else:
            self.update_tabs()

    # Running

    def show_panel(self, name: str) -> None:
        self.panel = name
        for key, text in (("output", "\u25b6  Output"), ("terminal", ">_  Terminal")):
            holder = self.panel_tabs[key]
            for child in holder.winfo_children():
                child.destroy()
            active = key == name
            self.button(holder, text, lambda k=key: self.show_panel(k),
                        fill=ui.ACTIVE if active else ui.EDITOR,
                        colour=ui.CYAN if active else ui.MUTED).pack()
        for console in self.consoles.values():
            console.pack_forget()
        self.input_row.pack_forget()
        if name == "terminal" and not self.repl:
            self.repl = Runner(cwd=self.folder)
            self.poll_repl(self.repl)
        if name == "terminal" or self.runner:
            self.show_input()
        self.consoles[name].pack(fill="both", expand=True)

    def show_input(self) -> None:
        """The answer box goes directly above the hologram."""
        console = self.consoles[self.panel]
        options = {"before": console} if console.winfo_manager() else {}
        self.input_row.pack(side="bottom", fill="x", padx=self.px(8), pady=self.px(8),
                            **options)
        self.answer.focus_set()

    def toggle_emblem(self) -> None:
        self.emblem.running = self.preferences["hologram"]
        if self.emblem.running:
            self.hologram_area.pack(side="bottom", fill="x")
        else:
            self.hologram_area.pack_forget()

    def run(self) -> None:
        """Run what is in the current tab, saved or not."""
        if not self.current.is_program:
            self.set_status("Only .ani files can be run", "#e5a03c")
            return
        self.stop()
        copy = Path(self.scratch.name) / self.current.name
        copy.write_text(self.current.code(), encoding="utf-8")
        self.current.text.tag_remove("error", "1.0", "end")
        self.clear("output")
        self.running = self.current
        real = self.current.path
        self.runner = Runner(copy, real.parent if real else self.folder)
        self.answer.delete(0, "end")
        self.set_status("Running...", ui.SKY)
        self.show_panel("output")
        self.pulse()
        self.poll(self.runner)

    def drain(self, runner: Runner, console: str) -> bool:
        """Move some new output to the screen. True once the program has ended."""
        for _ in range(20):
            try:
                text = runner.output.get_nowait()
            except queue.Empty:
                return False
            if text is None:
                return True
            self.write(console, text)
        return False

    def poll(self, runner: Runner) -> None:
        if runner is not self.runner:
            return  # stopped, or replaced by a newer run
        if self.drain(runner, "output"):
            self.finished(runner.process.returncode)
        else:
            self.root.after(30, self.poll, runner)

    def poll_repl(self, repl: Runner) -> None:
        if repl is not self.repl:
            return
        if self.drain(repl, "terminal"):
            self.repl = None
            self.write("terminal", "\n[session ended; press Enter for a new one]\n", "note")
        else:
            self.root.after(30, self.poll_repl, repl)

    def finished(self, code: int) -> None:
        self.runner = None
        self.write("output", f"\n[finished{'' if code == 0 else ' with an error'}]\n", "note")
        if code:
            self.set_status("Finished with an error", "#e5566d")
            match = ERROR_LINE.search(self.consoles["output"].get("1.0", "end"))
            if match and self.running in self.editors:
                self.select(self.running)
                self.running.mark_error(int(match.group(1)))
        else:
            self.set_status("Ready")
        if self.panel == "output":
            self.input_row.pack_forget()
            self.current.text.focus_set()

    def stop(self) -> None:
        if self.runner:
            self.runner.stop()
            self.runner = None
            self.write("output", "\n[stopped]\n", "note")
            self.set_status("Stopped", "#e5a03c")
            if self.panel == "output":
                self.input_row.pack_forget()

    def send_answer(self, _event: object = None) -> None:
        target = self.repl if self.panel == "terminal" else self.runner
        if self.panel == "terminal" and not target:
            self.show_panel("terminal")  # starts a new session
        elif target:
            line = self.answer.get()
            self.answer.delete(0, "end")
            self.write(self.panel, line + "\n")
            target.send(line)

    def write(self, name: str, text: str, tag: str = "") -> None:
        console = self.consoles[name]
        console.configure(state="normal")
        console.insert("end", text, tag)
        excess = int(console.index("end-1c").split(".")[0]) - MAX_OUTPUT_LINES
        if excess > 0:
            console.delete("1.0", f"{excess + 1}.0")
        console.see("end")
        console.configure(state="disabled")

    def clear(self, name: str = "") -> None:
        console = self.consoles[name or self.panel]
        console.configure(state="normal")
        console.delete("1.0", "end")
        console.configure(state="disabled")

    def copy(self) -> None:
        self.root.clipboard_clear()
        self.root.clipboard_append(self.consoles[self.panel].get("1.0", "end-1c"))

    # Windows

    def popup(self, title: str, content: str, width: int, height: int) -> None:
        window = tk.Toplevel(self.root, bg=ui.PANEL)
        window.title(title)
        box = tk.Text(window, width=width, height=height, bg=ui.PANEL, fg=ui.TEXT,
                      font=(self.code_font, 11), borderwidth=0, highlightthickness=0,
                      padx=self.px(18), pady=self.px(14))
        box.insert("1.0", content)
        box.configure(state="disabled")
        box.pack(fill="both", expand=True)

    def show_guide(self) -> None:
        self.popup("ANAKIN language guide", GUIDE, 68,
                   min(44, self.root.winfo_screenheight() // self.px(24)))

    def about(self) -> None:
        self.popup("About", f"ANAKIN Studio {VERSION}\n\nSimple syntax. "
                            "Powerful possibilities.", 36, 4)

    def close(self) -> None:
        for editor in list(self.editors):
            if not self.may_discard(editor):
                return
        self.stop()
        if self.repl:
            self.repl.stop()
            self.repl = None
        self.scratch.cleanup()
        self.root.destroy()


def prepare_windows() -> None:
    """Sharp text on high-DPI screens, and our own taskbar icon."""
    if sys.platform == "win32":
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Anakin.Studio")
        except (AttributeError, OSError):
            pass


def darken_title_bar(root: tk.Tk) -> None:
    """Ask Windows 10/11 for a dark title bar to match the app."""
    if sys.platform == "win32":
        import ctypes
        try:
            root.update_idletasks()
            window = ctypes.windll.user32.GetParent(root.winfo_id())
            on = ctypes.c_int(1)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                window, 20, ctypes.byref(on), ctypes.sizeof(on))
        except (AttributeError, OSError):
            pass


def main() -> None:
    prepare_windows()
    root = tk.Tk()
    Studio(root, Path(sys.argv[1]) if len(sys.argv) > 1 else None)
    darken_title_bar(root)
    root.mainloop()


if __name__ == "__main__":
    main()
