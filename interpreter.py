"""Tree-walking interpreter, environments and scopes."""

import operator
import sys
from pathlib import Path
from typing import Callable

from errors import AnakinError, AnakinRuntimeError
from graphics import Graphics
from lexer import tokenize
from library import METHODS, Builtin, builtins_for
from objects import BoundMethod, Class, Function, Instance, Module
from parser import (
    Ask, Assign, Attribute, Binary, Break, Call, ClassDef, Comprehension, Conditional, Continue,
    DictLiteral, Expr, ExpressionStatement, For, FunctionDef, Global, If, Index, Interpolation,
    Lambda, ListLiteral, Literal, Node, Pass, Repeat, Return, Say, SetAttribute, SetIndex, Slice,
    Stmt, Try, Unary, Unpack, Use, Variable, While, parse,
)
from values import MAX_SIZE, equals, format_value, type_name

MAX_CALL_DEPTH = 500
# Each ANAKIN call uses several Python frames, so Python needs extra headroom.
PYTHON_RECURSION_LIMIT = 20_000

ARITHMETIC = {
    "+": operator.add, "-": operator.sub, "*": operator.mul, "%": operator.mod,
    "//": operator.floordiv, "/": operator.truediv, "**": operator.pow,
}
MAX_POWER_BITS = 100_000
ORDERING = {"<": operator.lt, "<=": operator.le, ">": operator.gt, ">=": operator.ge}


class Environment:
    """The variables of one scope, linked to the scope that encloses it."""

    def __init__(
        self,
        parent: "Environment | None" = None,
        local_names: frozenset[str] = frozenset(),
    ) -> None:
        self.values: dict[str, object] = {}
        self.parent = parent
        self.local_names = local_names
        # The top scope of the file this one belongs to; 'global' names live there.
        self.module: Environment = parent.module if parent and parent.module else None

    def define(self, name: str, value: object) -> None:
        self.values[name] = value

    def lookup(self, name: str, node: Node) -> object:
        scope: Environment | None = self
        while scope:
            if name in scope.values:
                return scope.values[name]
            if name in scope.local_names:
                raise AnakinRuntimeError(
                    f"'{name}' is used before it has a value in this function",
                    node.line, node.column,
                )
            scope = scope.parent
        raise AnakinRuntimeError(f"'{name}' is not defined", node.line, node.column)


class ReturnSignal(Exception):
    def __init__(self, value: object) -> None:
        self.value = value


class BreakSignal(Exception):
    pass


class ContinueSignal(Exception):
    pass


class Interpreter:
    def __init__(
        self,
        read: Callable[[str], str] = input,
        write: Callable[[str], None] = print,
        folder: Path | None = None,
    ) -> None:
        self.read = read
        self.write = write
        sys.setrecursionlimit(max(sys.getrecursionlimit(), PYTHON_RECURSION_LIMIT))
        self.call_depth = 0
        self.folder = folder or Path.cwd()  # file names are relative to this
        self.used: set[Path] = set()
        self.origin = ("", "")
        self.graphics = Graphics(self)
        self.builtins = Environment()
        self.library = {builtin.name: builtin for builtin in builtins_for(self)}
        for name, builtin in self.library.items():
            self.builtins.define(name, builtin)
        self.modules: dict[Path, Module] = {}
        self.globals = self.module_scope()

    def module_scope(self) -> Environment:
        scope = Environment(self.builtins)
        scope.module = scope
        return scope

    def run(self, statements: list[Stmt], echo: bool = False) -> None:
        """Run top-level statements. With echo, show bare expression values."""
        for statement in statements:
            try:
                if echo and isinstance(statement, ExpressionStatement):
                    value = self.evaluate(statement.expression, self.globals)
                    if value is not None:
                        self.write(self.display(value, statement))
                else:
                    self.execute(statement, self.globals)
            except RecursionError:
                raise AnakinRuntimeError(
                    "Too much recursion or nesting", statement.line, statement.column
                ) from None

    # Statements

    def execute_block(self, statements: list[Stmt], env: Environment) -> None:
        for statement in statements:
            self.execute(statement, env)

    def execute(self, node: Stmt, env: Environment) -> None:
        match node:
            case Say():
                self.write(self.display(self.evaluate(node.value, env), node))
            case Assign():
                value = self.evaluate(node.value, env)
                # A name not local to the function but assigned in it was declared global.
                target = env
                if env is not env.module and node.name not in env.local_names:
                    target = env.module
                target.define(node.name, value)
            case SetIndex():
                self.set_item(node, env)
            case SetAttribute():
                self.set_attribute(node, env)
            case Unpack():
                self.unpack(node, env)
            case ClassDef():
                self.define_class(node, env)
            case Pass():
                pass
            case For():
                for item in self.iterate(self.evaluate(node.items, env), node.items):
                    self.bind(node.names, item, env, node)
                    try:
                        self.execute_block(node.body, env)
                    except BreakSignal:
                        break
                    except ContinueSignal:
                        continue
            case Break():
                raise BreakSignal
            case Continue():
                raise ContinueSignal
            case Try():
                try:
                    self.execute_block(node.body, env)
                except AnakinRuntimeError as problem:
                    if node.handler is None:
                        raise
                    if node.name:
                        env.define(node.name, problem.message)
                    self.execute_block(node.handler, env)
                finally:
                    self.execute_block(node.cleanup, env)
            case Use():
                self.use(node, env)
            case Global():
                pass  # handled by the parser
            case ExpressionStatement():
                self.evaluate(node.expression, env)
            case If():
                for condition, body in node.branches:
                    if self.condition(condition, env):
                        self.execute_block(body, env)
                        return
                self.execute_block(node.else_body, env)
            case Repeat():
                count = self.evaluate(node.count, env)
                if type(count) is not int or count < 0:
                    raise self.error("'repeat' needs a whole number, 0 or more", node.count)
                for _ in range(count):
                    try:
                        self.execute_block(node.body, env)
                    except BreakSignal:
                        break
                    except ContinueSignal:
                        continue
            case While():
                while self.condition(node.condition, env):
                    try:
                        self.execute_block(node.body, env)
                    except BreakSignal:
                        break
                    except ContinueSignal:
                        continue
            case FunctionDef():
                env.define(node.name, Function(node, env, self.origin))
            case Return():
                raise ReturnSignal(
                    None if node.value is None else self.evaluate(node.value, env)
                )

    # Expressions

    def evaluate(self, node: Expr, env: Environment) -> object:
        match node:
            case Attribute():
                return self.attribute(self.evaluate(node.target, env), node)
            case Interpolation():
                text = "".join(self.display(self.evaluate(part, env), part)
                               for part in node.parts)
                self.check_size(len(text), node)
                return text
            case Conditional():
                chosen = node.then if self.condition(node.condition, env) else node.otherwise
                return self.evaluate(chosen, env)
            case Comprehension():
                return self.comprehension(node, env)
            case Lambda():
                return Function(node.definition, env, self.origin)
            case Literal():
                return node.value
            case ListLiteral():
                return [self.evaluate(item, env) for item in node.items]
            case DictLiteral():
                result = {}
                for key_node, value_node in node.pairs:
                    key = self.key(self.evaluate(key_node, env), key_node)
                    result[key] = self.evaluate(value_node, env)
                return result
            case Index():
                return self.item(
                    self.evaluate(node.target, env), self.evaluate(node.key, env), node)
            case Slice():
                return self.slice(node, env)
            case Variable():
                return env.lookup(node.name, node)
            case Unary(op="not"):
                return not self.boolean(self.evaluate(node.operand, env), "not", node)
            case Unary():
                value = self.evaluate(node.operand, env)
                if type_name(value) != "number":
                    raise self.error(f"Cannot negate a {type_name(value)}", node)
                return -value
            case Binary(op="and" | "or"):
                left = self.boolean(self.evaluate(node.left, env), node.op, node)
                if left == (node.op == "or"):
                    return left  # short-circuit
                return self.boolean(self.evaluate(node.right, env), node.op, node)
            case Binary():
                return self.binary(
                    node, self.evaluate(node.left, env), self.evaluate(node.right, env)
                )
            case Ask():
                prompt = self.display(self.evaluate(node.prompt, env), node)
                try:
                    return self.read(prompt)
                except EOFError:
                    raise self.error("No more input to read", node) from None
            case Call():
                return self.call(node, env)

    def binary(self, node: Binary, left: object, right: object) -> object:
        kinds = type_name(left), type_name(right)
        op = node.op
        if op in ("==", "!="):
            return equals(left, right) == (op == "==")
        if op == "in":
            if isinstance(right, list):
                return any(equals(left, item) for item in right)
            if isinstance(right, dict):
                return self.key(left, node) in right
            if isinstance(right, str) and isinstance(left, str):
                return left in right
            raise self.error(f"Cannot look for a {kinds[0]} in a {kinds[1]}", node)
        numbers = kinds == ("number", "number")
        if op in ORDERING and (numbers or kinds == ("string", "string")):
            return ORDERING[op](left, right)
        if op == "+" and kinds[0] == kinds[1] and kinds[0] in ("string", "list"):
            self.check_size(len(left) + len(right), node)
            return left + right
        if op == "*" and kinds[0] in ("string", "list") and type(right) is int:
            self.check_size(len(left) * max(right, 0), node)
            return left * right
        if numbers and op in ARITHMETIC:
            return self.arithmetic(node, left, right)
        hint = ""
        if op == "+" and "string" in kinds:
            hint = ". Use text() to turn a value into a string"
        elif "string" in kinds and "number" in kinds:
            hint = ". Use number() to turn a string into a number"
        raise self.error(f"Cannot use '{op}' on a {kinds[0]} and a {kinds[1]}{hint}", node)

    def arithmetic(self, node: Binary, left, right) -> object:
        op = node.op
        if op in ("/", "//", "%") and right == 0 or op == "**" and left == 0 and right < 0:
            raise self.error("Cannot divide by zero", node)
        if op == "**" and type(left) is int and type(right) is int:
            if abs(left) > 1 and right * left.bit_length() > MAX_POWER_BITS:
                raise self.error("The result is too large", node)
        try:
            # Whole numbers that divide exactly stay whole: 10 / 2 is 5.
            if op == "/" and type(left) is int and type(right) is int and left % right == 0:
                return left // right
            result = ARITHMETIC[op](left, right)
        except OverflowError:
            raise self.error("The result is too large", node) from None
        if isinstance(result, complex):
            raise self.error("A negative number cannot have a fractional power", node)
        return result

    # Lists, dictionaries and strings

    def check_size(self, size: int, node: Node) -> None:
        if size > MAX_SIZE:
            raise self.error("The result is too large", node)

    def key(self, key: object, node: Node) -> object:
        if type_name(key) not in ("string", "number"):
            raise self.error(f"A {type_name(key)} cannot be a dictionary key", node)
        return key

    def position(self, items, index: object, node: Node) -> int:
        if type(index) is not int:
            raise self.error("A position must be a whole number", node)
        if not -len(items) <= index < len(items):
            raise self.error(f"Position {index} is outside this {type_name(items)} "
                             f"of length {len(items)}", node)
        return index

    def item(self, target: object, key: object, node: Node) -> object:
        if isinstance(target, dict):
            if self.key(key, node) not in target:
                raise self.error(f"The dictionary has no key {format_value(key)!r}", node)
            return target[key]
        if isinstance(target, (list, str)):
            return target[self.position(target, key, node)]
        raise self.error(f"A {type_name(target)} has no items", node)

    def set_item(self, node: SetIndex, env: Environment) -> None:
        target = self.evaluate(node.target.target, env)
        key = self.evaluate(node.target.key, env)
        value = self.evaluate(node.value, env)
        if node.op:
            combined = Binary(node.line, node.column, node.op, node.target, node.value)
            value = self.binary(combined, self.item(target, key, node.target), value)
        if isinstance(target, dict):
            target[self.key(key, node)] = value
        elif isinstance(target, list):
            target[self.position(target, key, node.target)] = value
        else:
            raise self.error(f"Cannot change an item of a {type_name(target)}", node)

    def slice(self, node: Slice, env: Environment) -> object:
        target = self.evaluate(node.target, env)
        ends = [None if part is None else self.evaluate(part, env)
                for part in (node.start, node.end)]
        if not isinstance(target, (list, str)):
            raise self.error(f"Cannot slice a {type_name(target)}", node)
        if any(end is not None and type(end) is not int for end in ends):
            raise self.error("A slice needs whole numbers", node)
        return target[ends[0]:ends[1]]

    # Loops and names

    def iterate(self, items: object, node: Node) -> list:
        if not isinstance(items, (list, str, dict)):
            raise self.error(f"'for' cannot go through a {type_name(items)}", node)
        return list(items)

    def unpacked(self, value: object, count: int, node: Node) -> list:
        if not isinstance(value, list) or len(value) != count:
            raise self.error(f"Expected a list of {count} values to share between the names",
                             node)
        return value

    def bind(self, names: list[str], value: object, env: Environment, node: Node) -> None:
        values = [value] if len(names) == 1 else self.unpacked(value, len(names), node)
        for name, item in zip(names, values):
            env.define(name, item)

    def unpack(self, node: Unpack, env: Environment) -> None:
        value = self.evaluate(node.value, env)  # all of it first, so a, b = b, a swaps
        items = list(self.unpacked(value, len(node.targets), node))
        for target, item in zip(node.targets, items):
            line, column = target.line, target.column
            literal = Literal(line, column, item)
            if isinstance(target, Variable):
                self.execute(Assign(line, column, target.name, literal), env)
            elif isinstance(target, Index):
                self.set_item(SetIndex(line, column, target, literal, None), env)
            else:
                self.set_attribute(SetAttribute(line, column, target, literal, None), env)

    def comprehension(self, node: Comprehension, env: Environment) -> list:
        inner = Environment(env)  # the loop names stay inside the brackets
        result: list = []
        for item in self.iterate(self.evaluate(node.items, env), node.items):
            self.bind(node.names, item, inner, node)
            if node.condition is None or self.condition(node.condition, inner):
                result.append(self.evaluate(node.item, inner))
                self.check_size(len(result), node)
        return result

    # Classes and fields

    def define_class(self, node: ClassDef, env: Environment) -> None:
        parent = None
        if node.parent is not None:
            parent = self.evaluate(node.parent, env)
            if not isinstance(parent, Class):
                raise self.error("A class can only build on another class", node.parent)
        methods = {m.name: Function(m, env, self.origin) for m in node.methods}
        env.define(node.name, Class(node.name, parent, methods))

    def attribute(self, target: object, node: Attribute) -> object:
        name = node.name
        if isinstance(target, Instance):
            if name in target.fields:
                return target.fields[name]
            if method := target.cls.find(name):
                return BoundMethod(target, method)
            raise self.error(f"This {target.cls.name} has no '{name}'", node)
        if isinstance(target, Class):
            if method := target.find(name):
                return method
            raise self.error(f"The class {target.name} has no method '{name}'", node)
        if isinstance(target, Module):
            if name in target.values:
                return target.values[name]
            raise self.error(f"The module {target.name} has no '{name}'", node)
        # items.append(x) is append(items, x)
        if name in METHODS.get(type_name(target), ()):
            return BoundMethod(target, self.library[name])
        if name == "items" and isinstance(target, dict):
            return BoundMethod(target, self.library["items"])
        raise self.error(f"A {type_name(target)} has no '{name}'", node)

    def set_attribute(self, node: SetAttribute, env: Environment) -> None:
        target = self.evaluate(node.target.target, env)
        if not isinstance(target, Instance):
            raise self.error(f"Cannot set a field on a {type_name(target)}", node.target)
        value = self.evaluate(node.value, env)
        if node.op:
            combined = Binary(node.line, node.column, node.op, node.target, node.value)
            value = self.binary(combined, self.attribute(target, node.target), value)
        target.fields[node.target.name] = value

    # Functions and files

    def call(self, node: Call, env: Environment) -> object:
        function = node.function
        name = getattr(function, "name", "this value")
        if isinstance(function, Variable) and name == "print":
            scope = env
            while scope and "print" not in scope.values:
                scope = scope.parent
            if not scope:
                raise self.error("'print' is not defined. Did you mean 'say'?", node)
        callee = self.evaluate(function, env)
        arguments = [self.evaluate(argument, env) for argument in node.arguments]
        keywords = {key: self.evaluate(value, env) for key, value in node.keywords}
        return self.apply(callee, arguments, node, name, keywords)

    def apply(self, callee: object, arguments: list, node: Node, name: str,
              keywords: dict | None = None) -> object:
        """Call a function, method or class. Also used by map(), filter() and sort()."""
        keywords = keywords or {}
        hidden = 0  # the object a method belongs to is not counted in messages
        if isinstance(callee, BoundMethod):
            hidden = 1
            arguments = [callee.receiver, *arguments]
            callee = callee.function
        if isinstance(callee, Class):
            instance = Instance(callee)
            if setup := callee.find("init"):
                self.apply(BoundMethod(instance, setup), arguments, node, name, keywords)
            elif arguments or keywords:
                raise self.error(f"{callee.name} takes no arguments: it has no 'init'", node)
            return instance
        if isinstance(callee, Builtin):
            if keywords:
                raise self.error(f"{name}() does not take named arguments", node)
            self.check_count(
                name, len(arguments) - hidden, callee.least - hidden, callee.most - hidden, node)
            try:
                return callee.function(node, *arguments)
            except (ValueError, OSError, OverflowError) as problem:
                raise self.error(str(problem), node) from None
            except TypeError:
                raise self.error(f"{name}() cannot use these values", node) from None
        if not isinstance(callee, Function):
            raise self.error(f"'{name}' is not a function", node)

        if self.call_depth >= MAX_CALL_DEPTH:
            raise self.error("Too many nested function calls (endless recursion?)", node)
        definition = callee.definition
        local = Environment(callee.closure, definition.local_names)
        self.call_depth += 1
        try:
            self.pass_arguments(definition, local, arguments, keywords, name, node, hidden)
            self.execute_block(definition.body, local)
        except ReturnSignal as signal:
            return signal.value
        except AnakinError as problem:
            problem.origin = problem.origin or callee.origin
            raise
        finally:
            self.call_depth -= 1
        return None

    def check_count(self, name: str, given: int, least: int, most: int, node: Node) -> None:
        if not least <= given <= most:
            wanted = str(least) if least == most else f"{least} to {most}"
            raise self.error(f"'{name}' takes {wanted} argument(s) but got {given}", node)

    def pass_arguments(self, definition: FunctionDef, local: Environment, arguments: list,
                       keywords: dict, name: str, node: Node, hidden: int) -> None:
        parameters, defaults = definition.parameters, definition.defaults
        required = len(parameters) - len(defaults)
        if len(arguments) > len(parameters):
            self.check_count(name, len(arguments) - hidden, required - hidden,
                             len(parameters) - hidden, node)
        given = dict(zip(parameters, arguments))
        for key, value in keywords.items():
            if key not in parameters:
                raise self.error(f"'{name}' has no parameter called '{key}'", node)
            if key in given:
                raise self.error(f"'{name}' got two values for '{key}'", node)
            given[key] = value
        for index, parameter in enumerate(parameters):
            if parameter in given:
                local.define(parameter, given[parameter])
            elif index >= required:  # defaults are worked out fresh on every call
                local.define(parameter, self.evaluate(defaults[index - required], local))
            else:
                self.check_count(name, len(arguments) + len(keywords) - hidden,
                                 required - hidden, len(parameters) - hidden, node)
                raise self.error(f"'{name}' needs a value for '{parameter}'", node)

    def use(self, node: Use, env: Environment) -> None:
        """Run another file once. With 'as', its names are kept in a module."""
        path = (self.folder / node.path).resolve()
        if node.alias and path in self.modules:
            env.define(node.alias, self.modules[path])
            return
        if not node.alias and path in self.used:
            return
        try:
            source = path.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeDecodeError):
            raise self.error(f"Cannot read '{node.path}'", node) from None
        scope = self.module_scope() if node.alias else self.globals
        if node.alias:
            # Registered before running, so files that use each other do not loop.
            self.modules[path] = Module(node.alias, scope.values)
        else:
            self.used.add(path)
        outer = self.origin, self.folder
        self.origin, self.folder = (node.path, source), path.parent
        try:
            self.execute_block(parse(tokenize(source)), scope)
        except AnakinError as problem:
            problem.origin = problem.origin or self.origin
            raise
        finally:
            self.origin, self.folder = outer
        if node.alias:
            env.define(node.alias, self.modules[path])

    # Helpers

    def condition(self, node: Expr, env: Environment) -> bool:
        value = self.evaluate(node, env)
        if not isinstance(value, bool):
            raise self.error(f"A condition must be true or false, not a {type_name(value)}", node)
        return value

    def boolean(self, value: object, op: str, node: Node) -> bool:
        if not isinstance(value, bool):
            raise self.error(f"'{op}' needs true or false, not a {type_name(value)}", node)
        return value

    def display(self, value: object, node: Node) -> str:
        if isinstance(value, Instance) and (method := value.cls.find("to_text")):
            result = self.apply(BoundMethod(value, method), [], node, "to_text")
            if not isinstance(result, str):
                raise self.error("to_text() must give a string", node)
            return result
        try:
            return format_value(value)
        except ValueError:  # Python limits the length of integer text
            raise self.error("This number is too long to show", node) from None

    def error(self, message: str, node: Node) -> AnakinRuntimeError:
        return AnakinRuntimeError(message, node.line, node.column)
