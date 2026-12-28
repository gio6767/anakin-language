"""The functions every ANAKIN program can use."""

import math
import random
import time
from dataclasses import dataclass
from typing import Callable

from web import fetch, from_json, to_json

from graphics import FUNCTIONS as GRAPHICS
from values import MAX_SIZE, equals, format_value, type_name


@dataclass(frozen=True)
class Builtin:
    name: str
    function: Callable  # called with the call's node, then the arguments
    least: int
    most: int


def need(value: object, *kinds: str) -> object:
    if type_name(value) not in kinds:
        raise ValueError(f"Expected a {' or '.join(kinds)}, got a {type_name(value)}")
    return value


def whole(value: object) -> int:
    if type(value) is not int:
        raise ValueError("Expected a whole number")
    return value


def to_number(value: object) -> int | float:
    if type_name(need(value, "number", "string")) == "number":
        return value
    text = value.strip()
    for convert in (int, float):
        try:
            number = convert(text)
        except ValueError:
            continue
        if math.isfinite(number):
            return number
    raise ValueError(f"{value!r} is not a number")


def make_range(*numbers: object) -> list[int]:
    result = range(*map(whole, numbers))
    if len(result[: MAX_SIZE + 1]) > MAX_SIZE:
        raise ValueError("That range is too large")
    return list(result)


def insert(items: list, position: object, item: object) -> None:
    need(items, "list").insert(whole(position), item)


def remove(items: object, item: object) -> None:
    if isinstance(need(items, "list", "dictionary"), dict):
        if item not in items:
            raise ValueError(f"There is no key {format_value(item)!r} to remove")
        del items[item]
        return
    for index, existing in enumerate(items):
        if equals(existing, item):
            del items[index]
            return
    raise ValueError(f"{format_value(item)!r} is not in the list")


def pop(items: list, position: object = -1) -> object:
    need(items, "list")
    if not -len(items) <= whole(position) < len(items):
        raise ValueError("There is no item at that position to pop")
    return items.pop(position)


def find(items: object, item: object) -> int:
    if isinstance(need(items, "list", "string"), str):
        return items.find(need(item, "string"))
    return next((i for i, existing in enumerate(items) if equals(existing, item)), -1)


def smallest_or_largest(pick: Callable) -> Callable:
    def run(*values: object) -> object:
        items = need(values[0], "list") if len(values) == 1 else list(values)
        if not items:
            raise ValueError("The list is empty")
        return pick(items)

    return run


def add_up(items: list) -> object:
    return sum(need(item, "number") for item in need(items, "list"))


def random_number(low: object, high: object) -> int:
    return random.randint(whole(low), whole(high))


def choice(items: object) -> object:
    if not need(items, "list", "string"):
        raise ValueError("There is nothing to choose from")
    return random.choice(items)


def split(text: str, separator: str | None = None) -> list[str]:
    if separator is not None:
        need(separator, "string")
    return need(text, "string").split(separator)


def join(items: list, separator: str = "") -> str:
    parts = [format_value(item) for item in need(items, "list")]
    result = need(separator, "string").join(parts)
    if len(result) > MAX_SIZE:
        raise ValueError("The result is too large")
    return result


def replace(text: str, old: str, new: str) -> str:
    result = need(text, "string").replace(need(old, "string"), need(new, "string"))
    if len(result) > MAX_SIZE:
        raise ValueError("The result is too large")
    return result


def wait(seconds: object) -> None:
    if need(seconds, "number") < 0:
        raise ValueError("Cannot wait a negative time")
    time.sleep(seconds)


def fail(message: object) -> None:
    raise ValueError(format_value(message))


def text_function(method: str) -> Callable:
    return lambda value: getattr(need(value, "string"), method)()


# Which library functions can also be written as value.name(...)
METHODS = {
    "list": ("append", "insert", "remove", "pop", "sort", "reverse", "copy", "find", "length",
             "join", "map", "filter"),
    "string": ("upper", "lower", "strip", "split", "replace", "starts_with", "ends_with", "find",
               "length"),
    "dictionary": ("keys", "values", "remove", "copy", "length"),
}


def builtins_for(interpreter) -> list[Builtin]:
    """The library, tied to one interpreter for files and callbacks."""

    def path(name: object):
        return interpreter.folder / need(name, "string")

    def read_file(name: object) -> str:
        try:
            return path(name).read_text(encoding="utf-8-sig")
        except (OSError, UnicodeDecodeError):
            raise ValueError(f"Cannot read the file {name!r}") from None

    def save(mode: str) -> Callable:
        def run(name: object, content: object) -> None:
            try:
                with open(path(name), mode, encoding="utf-8") as file:
                    file.write(format_value(content))
            except OSError:
                raise ValueError(f"Cannot write the file {name!r}") from None

        return run

    plain: dict[str, tuple[Callable, int, int]] = {
        "number": (to_number, 1, 1),
        "kind": (type_name, 1, 1),
        "length": (lambda v: len(need(v, "string", "list", "dictionary")), 1, 1),
        "range": (make_range, 1, 3),
        "append": (lambda items, item: need(items, "list").append(item), 2, 2),
        "insert": (insert, 3, 3),
        "remove": (remove, 2, 2),
        "pop": (pop, 1, 2),
        "items": (lambda v: [[k, x] for k, x in need(v, "dictionary").items()], 1, 1),
        "enumerate": (lambda v: [[i, x] for i, x in enumerate(need(v, "list", "string"))], 1, 1),
        "zip": (lambda a, b: [list(p) for p in zip(need(a, "list"), need(b, "list"))], 2, 2),
        "reverse": (lambda items: need(items, "list").reverse(), 1, 1),
        "copy": (lambda v: need(v, "list", "dictionary").copy(), 1, 1),
        "find": (find, 2, 2),
        "sum": (add_up, 1, 1),
        "min": (smallest_or_largest(min), 1, 100),
        "max": (smallest_or_largest(max), 1, 100),
        "abs": (lambda v: abs(need(v, "number")), 1, 1),
        "round": (lambda v, digits=None: round(
            need(v, "number"), None if digits is None else whole(digits)), 1, 2),
        "floor": (lambda v: math.floor(need(v, "number")), 1, 1),
        "ceil": (lambda v: math.ceil(need(v, "number")), 1, 1),
        "sqrt": (lambda v: math.sqrt(need(v, "number")), 1, 1),
        "random": (random_number, 2, 2),
        "choice": (choice, 1, 1),
        "upper": (text_function("upper"), 1, 1),
        "lower": (text_function("lower"), 1, 1),
        "strip": (text_function("strip"), 1, 1),
        "split": (split, 1, 2),
        "join": (join, 1, 2),
        "replace": (replace, 3, 3),
        "starts_with": (lambda v, p: need(v, "string").startswith(need(p, "string")), 2, 2),
        "ends_with": (lambda v, p: need(v, "string").endswith(need(p, "string")), 2, 2),
        "keys": (lambda v: list(need(v, "dictionary")), 1, 1),
        "values": (lambda v: list(need(v, "dictionary").values()), 1, 1),
        "read_file": (read_file, 1, 1),
        "write_file": (save("w"), 2, 2),
        "append_file": (save("a"), 2, 2),
        "file_exists": (lambda name: path(name).is_file(), 1, 1),
        "wait": (wait, 1, 1),
        "time": (time.time, 0, 0),
        "fail": (fail, 1, 1),
        "fetch": (fetch, 1, 1),
        "from_json": (from_json, 1, 1),
        "to_json": (to_json, 1, 1),
    }
    result = [
        Builtin(name, lambda node, *args, f=function: f(*args), least, most)
        for name, (function, least, most) in plain.items()
    ]

    # These call back into ANAKIN functions. map and filter accept either order,
    # so that both map(double, items) and items.map(double) work.
    def ordered(first, second):
        return (second, first) if isinstance(first, list) else (first, second)

    def apply_map(node, first, second):
        function, items = ordered(first, second)
        return [interpreter.apply(function, [item], node, "map") for item in need(items, "list")]

    def apply_filter(node, first, second):
        function, items = ordered(first, second)
        kept = []
        for item in need(items, "list"):
            keep = interpreter.apply(function, [item], node, "filter")
            if need(keep, "boolean"):
                kept.append(item)
        return kept

    def apply_sort(node, items, key=None):
        if key is None:
            need(items, "list").sort()
        else:
            need(items, "list").sort(key=lambda item: interpreter.apply(key, [item], node, "sort"))

    result += [
        Builtin(name, getattr(interpreter.graphics, name), least, most)
        for name, (least, most) in GRAPHICS.items()
    ]
    return result + [
        Builtin("map", apply_map, 2, 2), Builtin("filter", apply_filter, 2, 2),
        Builtin("sort", apply_sort, 1, 2),
        Builtin("text", lambda node, value: interpreter.display(value, node), 1, 1),
    ]
