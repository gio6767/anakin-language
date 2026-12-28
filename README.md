# ANAKIN 0.1.0

A small, beginner-friendly interpreted language with indentation-based blocks.
Programs use the `.ani` extension. The interpreter is written in Python with its
own lexer, parser, AST and tree-walking evaluator.

## Installation

You need Python 3.10 or newer. There is nothing else to install.

## Usage

    python main.py examples/hello.ani    # run a file
    python main.py                       # interactive prompt

The `anakin` launcher does the same: `./anakin file.ani` on macOS or Linux,
`anakin file.ani` on Windows (via `anakin.cmd`). Add this folder to your PATH to
use it from anywhere.

In the REPL, a bare expression shows its value. After a line ending in `:`, type
the indented block and finish with an empty line. Line numbers in errors count
from the start of the session. Leave with `exit` or Ctrl+D (Ctrl+Z then Enter on
Windows).

## ANAKIN Studio

A file explorer, tabs, colouring, search, settings, an Output panel where you
answer `ask`, and a Terminal that runs the ANAKIN prompt. It opens with a
Newton's cradle loading screen in falling snow (click to skip) and shows
holograms of a spinning Earth and the ANAKIN logo. These animations can be switched off in Settings.

### Install on Windows

Extract the zip, then double-click `Install ANAKIN.cmd`. You get:

- an **ANAKIN Studio** icon on the desktop and in the Start menu
- `.ani` files that open in Studio when double-clicked
- the `anakin` command in new terminals
- your programs in `Documents\ANAKIN`

It installs for your user only, into `%LOCALAPPDATA%\ANAKIN`, and still uses
your Python. To remove it: `python install.py --uninstall`.

Windows also uses `.ani` for animated cursor files. Installing makes such files
open in Studio too; your mouse pointer is not affected.

### Run without installing

    python studio.py

## Language

### Output, variables, input

    say "Hello world"
    name = "Alex"
    say "Hi " + name
    answer = ask "Enter name: "          # ask always gives a string
    age = number(ask "Enter age: ")      # convert it for maths

### Values

- Numbers: `10`, `3.5`
- Strings: `"double"` or `'single'`, with escapes `\n \t \\ \" \'`
- Booleans: `true`, `false`
- `nothing` is what a function gives back without a `return` value. It is
  printed, but you cannot type it.

### Operators, tightest first

| Operators | Meaning |
|---|---|
| `-x` | negation |
| `* / %` | multiply, divide, remainder |
| `+ -` | add (or join strings), subtract |
| `== != < <= > >=` | comparison (cannot be chained) |
| `not` | logical not |
| `and` | logical and (short-circuits) |
| `or` | logical or (short-circuits) |

Binary operators group from the left. Use parentheses to change the order.
`10 / 2` gives `5`, and `7 / 2` gives `3.5`.

Types are never mixed silently: `"a" + 1` is an error (write `"a" + text(1)`),
and conditions must be true or false. Values of different types are never equal.

`ask` takes a prompt and reads up to the next comparison or logical operator, so
`ask "Go? " == "yes"` compares the answer.

### Conditions and loops

    if age >= 18:
        say "adult"
    elif age >= 13:
        say "teen"
    else:
        say "child"

    repeat 3:
        say "Hello"

    while count > 0:
        count = count - 1

Indent with spaces, not tabs. Comments start with `#`. Inside parentheses an
expression may continue on the next line.

### Functions and scope

    func add(a, b):
        return a + b

    say add(2, 3)

- Define a function before calling it.
- A function can read outer variables. Assigning a name inside a function makes
  it local, so the outer variable is not changed.
- `if`, `repeat` and `while` do not create a new scope.
- Calls can nest at most 500 deep.

### Lists, dictionaries and more

    items = [1, 2, 3]
    items[0] += 10          # positions start at 0; -1 is the last
    say items[1:]           # slices
    ages = {"Ana": 16}      # keys are strings or numbers
    for name in ages:       # also works on lists, strings and range(n)
        say name

`break`, `continue`, `+= -= *= /=`, `** //`, `in` and `not in` work as in Python.
A function changes an outer variable after declaring it with `global name`.

### Classes

    class Animal:
        func init(self, name):      # runs when the object is created
            self.name = name
        func to_text(self):         # how say and text() show it
            return self.name

    class Dog(Animal):              # inheritance
        func init(self, name):
            Animal.init(self, name)

    say Dog("Rex")

### More

    say f"Hi {name}, next year you are {age + 1}"
    func greet(name, mark="!"):     greet(mark="?", name="Ana")
    double = func(x) => x * 2
    big = [n * 2 for n in items if n > 1]
    a, b = b, a
    sign = "+" if x > 0 else "-"
    items.append(4)                 # same as append(items, 4)
    use "tools.ani" as tools        # then tools.something()

`try` may also have a `finally:` block. Also built in: `items`, `enumerate`, `zip`,
and `sort(items, key_function)`.

### Errors and other files

    try:
        say number(ask "Number: ")
    catch problem:
        say problem

    fail("Something went wrong")    # raise your own error
    use "tools.ani"                 # load another file once

File names are relative to the folder of the program.

### Built-in functions

- Values: `text number kind length range`
- Lists: `append insert remove pop sort reverse copy find map filter`
- Maths: `sum min max abs round floor ceil sqrt random choice`
- Text: `upper lower strip split join replace starts_with ends_with`
- Dictionaries: `keys values remove copy`
- Files and time: `read_file write_file append_file file_exists wait time`
- Errors: `fail`

### Apps, drawing and animation

    window("Title", 400, 300, "white")
    ball = circle(50, 50, 20, "blue")

    func step():
        move(ball, 3, 0)

    every(0.02, step)

The window stays open after the last line until you close it (or press Stop).

- Draw: `circle rectangle line polygon draw_text picture` (PNG or GIF)
- Change: `move move_to position touching set_color set_text erase clear`
- Controls: `button input_box read_box on_key on_click`
- Time: `every after close_window` (use these instead of `wait` in a window)
- Popups: `alert prompt`
- Save: `save_picture("art.svg")` keeps shapes and text, not buttons or pictures

See `examples/app.ani`, `bouncing_ball.ani`, `catch.ani` and `letters.ani`.

### Internet and JSON

`fetch(address)` returns the text of a web page. `from_json` and `to_json`
convert between JSON text and ANAKIN values.

### Errors

    examples/demo.ani: Runtime error at line 2, column 9: 'missing' is not defined
        say x + missing
                ^

The exit code is 0 on success, 1 for an ANAKIN error, 2 for a bad command or
unreadable file.

## How it works

    source -> lexer.py -> tokens -> parser.py -> AST -> interpreter.py

`tokens.py` defines token types, `errors.py` the error reports, `objects.py`, `values.py`
and `library.py` the value rules and built-in functions, and `main.py`
the command line and REPL.

## Tests

    python -m unittest

## Not yet included

Sets, tuples, generators, decorators, `super`, custom error types, packages
sound, phone apps, and most of Python's
standard library.
