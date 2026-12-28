"""How ANAKIN values are named, compared and shown."""

from objects import BoundMethod, Class, Instance, Module, Shape

MAX_SIZE = 1_000_000  # longest string or list one operation may create


def type_name(value: object) -> str:
    if value is None:
        return "nothing"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, (int, float)):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "list"
    if isinstance(value, dict):
        return "dictionary"
    if isinstance(value, Instance):
        return "object"
    if isinstance(value, Class):
        return "class"
    if isinstance(value, Module):
        return "module"
    if isinstance(value, Shape):
        return "shape"
    return "function"


def equals(left: object, right: object) -> bool:
    """Like ==, but values of different types are never equal, even inside lists."""
    if type_name(left) != type_name(right):
        return False
    if isinstance(left, list):
        return len(left) == len(right) and all(map(equals, left, right))
    if isinstance(left, dict):
        return left.keys() == right.keys() and all(equals(left[k], right[k]) for k in left)
    return left == right


def format_value(value: object, inside: tuple[int, ...] = ()) -> str:
    """The text 'say' prints. 'inside' holds the containers being printed."""
    if value is None:
        return "nothing"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, str):
        if not inside:
            return value
        escaped = value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
        return f'"{escaped}"'
    if isinstance(value, (list, dict)):
        if id(value) in inside:
            return "..."  # a list that contains itself
        seen = (*inside, id(value))
        if isinstance(value, list):
            return "[" + ", ".join(format_value(v, seen) for v in value) + "]"
        pairs = (f"{format_value(k, seen)}: {format_value(v, seen)}" for k, v in value.items())
        return "{" + ", ".join(pairs) + "}"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, Instance):
        return f"<{value.cls.name} object>"
    if isinstance(value, Shape):
        return "<shape>"
    if isinstance(value, (Class, Module)):
        return f"<{type_name(value)} {value.name}>"
    return f"<{'method' if isinstance(value, BoundMethod) else 'function'} {value.name}>"
