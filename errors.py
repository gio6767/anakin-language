"""Errors that ANAKIN reports to the user, with source locations."""


class AnakinError(Exception):
    kind = "Error"

    def __init__(self, message: str, line: int, column: int) -> None:
        super().__init__(message)
        self.message = message
        self.line = line
        self.column = column
        # (filename, source) when the error is in a file loaded with 'use'
        self.origin: tuple[str, str] | None = None

    def __str__(self) -> str:
        return f"{self.kind} at line {self.line}, column {self.column}: {self.message}"

    def report(self, source: str, filename: str) -> str:
        """The message plus the offending line with a caret under the column."""
        if self.origin and self.origin[0]:
            filename, source = self.origin
        text = f"{filename}: {self}"
        lines = source.split("\n")
        if 0 < self.line <= len(lines):
            code = lines[self.line - 1].rstrip("\r")
            padding = "".join(c if c == "\t" else " " for c in code[: self.column - 1])
            text += f"\n    {code}\n    {padding}^"
        return text


class AnakinSyntaxError(AnakinError):
    kind = "Syntax error"


class IncompleteInput(AnakinSyntaxError):
    """The source ended too early; more lines could complete it."""


class AnakinRuntimeError(AnakinError):
    kind = "Runtime error"
