"""One open file: the text, its line numbers and its colouring."""

import re
import tkinter as tk
from tkinter import ttk
from pathlib import Path
from typing import Callable

import widgets as ui
from tokens import KEYWORDS

FLOW = ("if", "elif", "else", "repeat", "while", "for", "break", "continue", "try",
        "catch", "finally", "func", "class", "pass", "return", "use", "global")
# Strings and comments come first so that keywords inside them are not coloured.
HIGHLIGHT = re.compile(
    r"(?P<string>(?:\bf)?\"(?:\\.|[^\"\\\n])*\"?|'(?:\\.|[^'\\\n])*'?)"
    r"|(?P<comment>#[^\n]*)"
    rf"|(?P<flow>\b(?:{'|'.join(FLOW)})\b)"
    rf"|(?P<keyword>\b(?:{'|'.join(k for k in KEYWORDS if k not in FLOW)})\b"
    r"|\b\w+(?=[ \t]*=(?!=)))"
    r"|(?P<number>\b\d+(?:\.\d+)?\b)"
)


class Editor(tk.Frame):
    def __init__(self, parent: tk.Widget, font: tuple[str, int],
                 on_change: Callable[[], None]) -> None:
        super().__init__(parent, bg=ui.EDITOR)
        self.path: Path | None = None
        self.name = "untitled.ani"
        self.dirty = False
        self.on_change = on_change
        common = dict(bg=ui.EDITOR, borderwidth=0, highlightthickness=0, font=font,
                      pady=ui.scale(self, 10))
        self.numbers = tk.Text(self, width=5, fg=ui.MUTED, state="disabled",
                               takefocus=False, **common)
        self.numbers.pack(side="left", fill="y")
        scrollbar = ttk.Scrollbar(self, orient="vertical", command=self.scroll_both)
        scrollbar.pack(side="right", fill="y")
        self.text = tk.Text(self, fg=ui.TEXT, insertbackground=ui.SKY, undo=True,
                            wrap="none", selectbackground="#23447d",
                            padx=ui.scale(self, 8), **common)
        self.text.pack(side="left", fill="both", expand=True)

        def scrolled(first: str, last: str) -> None:
            scrollbar.set(first, last)
            self.numbers.yview_moveto(float(first))

        self.text.configure(yscrollcommand=scrolled)
        self.text.tag_configure("current", background="#0f1f42")
        for name, colour in ui.SYNTAX.items():
            self.text.tag_configure(name, foreground=colour)
        self.text.tag_configure("error", background=ui.DANGER)
        self.text.tag_lower("current")
        self.text.tag_raise("sel")
        self.text.bind("<<Modified>>", self.changed)
        self.text.bind("<Return>", self.new_line)
        self.text.bind("<Tab>", self.indent)
        self.text.bind("<BackSpace>", self.backspace)

    @property
    def is_program(self) -> bool:
        return self.name.lower().endswith(".ani")

    def scroll_both(self, *args: str) -> None:
        self.text.yview(*args)
        self.numbers.yview(*args)

    def code(self) -> str:
        return self.text.get("1.0", "end-1c")

    def load(self, content: str, path: Path | None, name: str = "") -> None:
        self.path, self.dirty = path, False
        self.name = path.name if path else name or self.name
        self.text.delete("1.0", "end")
        self.text.insert("1.0", content)
        self.text.edit_reset()
        self.text.mark_set("insert", "1.0")
        self.refresh()
        self.text.edit_modified(False)

    def changed(self, _event: object = None) -> None:
        # Reset the flag so the next edit raises the event again.
        if self.text.edit_modified():
            self.dirty = True
            self.refresh()
            self.text.edit_modified(False)
            self.on_change()

    def refresh(self) -> None:
        """Redo the line numbers and colours."""
        content = self.code()
        count = content.count("\n") + 1
        self.numbers.configure(state="normal")
        self.numbers.delete("1.0", "end")
        self.numbers.insert("1.0", "\n".join(f"{n:>4}" for n in range(1, count + 1)))
        self.numbers.configure(state="disabled")
        self.numbers.yview_moveto(self.text.yview()[0])
        for name in (*ui.SYNTAX, "error"):
            self.text.tag_remove(name, "1.0", "end")
        if self.is_program:
            for match in HIGHLIGHT.finditer(content):
                start, end = match.span()
                self.text.tag_add(match.lastgroup, f"1.0+{start}c", f"1.0+{end}c")

    def highlight_line(self) -> None:
        self.text.tag_remove("current", "1.0", "end")
        self.text.tag_add("current", "insert linestart", "insert lineend+1c")

    def mark_error(self, line: int) -> None:
        self.text.tag_add("error", f"{line}.0", f"{line}.0 lineend+1c")
        self.text.see(f"{line}.0")

    def insert_snippet(self, code: str) -> None:
        if self.text.get("insert linestart", "insert lineend").strip():
            self.text.insert("insert lineend", "\n")
            self.text.mark_set("insert", "insert +1 line linestart")
        else:
            self.text.delete("insert linestart", "insert lineend")
        self.text.insert("insert", code)
        self.text.focus_set()

    def new_line(self, _event: object = None) -> str:
        before = self.text.get("insert linestart", "insert")
        indent = before[: len(before) - len(before.lstrip(" "))]
        if before.split("#")[0].rstrip().endswith(":"):
            indent += "    "
        self.text.insert("insert", "\n" + indent)
        self.text.see("insert")
        return "break"

    def indent(self, _event: object = None) -> str:
        self.text.insert("insert", "    ")
        return "break"

    def backspace(self, _event: object = None) -> str | None:
        before = self.text.get("insert linestart", "insert")
        if before and not before.strip(" ") and not self.text.tag_ranges("sel"):
            self.text.delete(f"insert-{(len(before) - 1) % 4 + 1}c", "insert")
            return "break"
        return None
