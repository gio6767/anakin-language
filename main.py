"""ANAKIN command line entry point: run a file or start the REPL."""

import os
import sys
from pathlib import Path

from errors import AnakinError, IncompleteInput
from interpreter import Interpreter
from lexer import tokenize
from parser import parse
from tokens import TokenType

VERSION = "0.1.0"
USAGE = """Usage:
  anakin                 start the interactive prompt
  anakin FILE.ani        run a program
  anakin --version
  anakin --help
(or use 'python main.py' in place of 'anakin')"""

def run_source(
    source: str,
    filename: str,
    interpreter: Interpreter,
    interactive: bool = False,
    first_line: int = 1,
) -> bool:
    """Run the code from first_line on. Returns False after reporting an error."""
    lines = source.split("\n")
    # Earlier REPL lines are blanked so that line numbers stay session-wide.
    code = "\n" * (first_line - 1) + "\n".join(lines[first_line - 1:])
    try:
        interpreter.run(parse(tokenize(code), interactive), echo=interactive)
        sys.stdout.flush()
        interpreter.graphics.show()  # stays until the program's window is closed
    except AnakinError as error:
        interpreter.graphics.close()
        sys.stdout.flush()  # keep output and errors in order
        print(error.report(source, filename), file=sys.stderr)
        return False
    return True


def run_file(path: str) -> int:
    try:
        with open(path, encoding="utf-8-sig") as file:
            source = file.read()
    except (OSError, UnicodeDecodeError) as problem:
        print(f"anakin: cannot read {path}: {problem}", file=sys.stderr)
        return 2
    folder, label = Path(path).resolve().parent, path
    if os.environ.get("ANAKIN_STUDIO"):
        # Studio runs a temporary copy from inside the folder of the real file.
        folder, label = Path.cwd(), Path(path).name
    return 0 if run_source(source, label, Interpreter(folder=folder)) else 1


def needs_more(line: str) -> bool:
    """Whether the REPL should keep reading lines before running."""
    try:
        tokens = tokenize(line)
    except IncompleteInput:
        return True
    except AnakinError:
        return False
    # A line that opens a block ends with: COLON NEWLINE EOF
    return len(tokens) >= 3 and tokens[-3].type == TokenType.COLON


def read_entry() -> list[str]:
    """One line, or a whole block ended by a blank line."""
    lines = [input("anakin> ")]
    if needs_more(lines[0]):
        while True:
            line = input("   ...> ")
            if not line.strip():
                break
            lines.append(line)
    return lines


def repl() -> int:
    print(f"ANAKIN {VERSION}. Type 'exit' to leave.")
    interpreter = Interpreter()
    history: list[str] = []
    while True:
        try:
            entry = read_entry()
            if entry == ["exit"]:
                return 0
            first_line = len(history) + 1
            history += entry
            run_source("\n".join(history), "<repl>", interpreter, True, first_line)
        except EOFError:
            print()
            return 0
        except KeyboardInterrupt:
            print("\nInterrupted")


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if not args:
        return repl()
    if args[0] in ("--help", "-h"):
        print(USAGE)
        return 0
    if args[0] == "--version":
        print(f"ANAKIN {VERSION}")
        return 0
    if len(args) != 1 or args[0].startswith("-"):
        print(USAGE, file=sys.stderr)
        return 2
    try:
        return run_file(args[0])
    except KeyboardInterrupt:
        print("\nInterrupted", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
