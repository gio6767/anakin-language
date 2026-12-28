"""Recursive descent parser and AST node definitions.

Operator precedence, loosest first:
    or | and | not | comparisons, in | + - | * / // % | unary - | ** | [index]
"""

from dataclasses import dataclass

from errors import AnakinSyntaxError
from lexer import tokenize
from tokens import Token, TokenType


# Every node records where it came from, for error messages.
@dataclass(frozen=True)
class Node:
    line: int
    column: int


@dataclass(frozen=True)
class Literal(Node):
    value: object


@dataclass(frozen=True)
class Variable(Node):
    name: str


@dataclass(frozen=True)
class Unary(Node):
    op: str
    operand: "Expr"


@dataclass(frozen=True)
class Binary(Node):
    op: str
    left: "Expr"
    right: "Expr"


@dataclass(frozen=True)
class Ask(Node):
    prompt: "Expr"


@dataclass(frozen=True)
class Call(Node):
    function: "Expr"
    arguments: list["Expr"]
    keywords: list[tuple[str, "Expr"]]


@dataclass(frozen=True)
class Attribute(Node):
    target: "Expr"
    name: str


@dataclass(frozen=True)
class Interpolation(Node):
    parts: list["Expr"]


@dataclass(frozen=True)
class Conditional(Node):
    condition: "Expr"
    then: "Expr"
    otherwise: "Expr"


@dataclass(frozen=True)
class Comprehension(Node):
    item: "Expr"
    names: list[str]
    items: "Expr"
    condition: "Expr | None"


@dataclass(frozen=True)
class Lambda(Node):
    definition: "FunctionDef"


@dataclass(frozen=True)
class ListLiteral(Node):
    items: list["Expr"]


@dataclass(frozen=True)
class DictLiteral(Node):
    pairs: list[tuple["Expr", "Expr"]]


@dataclass(frozen=True)
class Index(Node):
    target: "Expr"
    key: "Expr"


@dataclass(frozen=True)
class Slice(Node):
    target: "Expr"
    start: "Expr | None"
    end: "Expr | None"


@dataclass(frozen=True)
class Say(Node):
    value: "Expr"


@dataclass(frozen=True)
class Assign(Node):
    name: str
    value: "Expr"


@dataclass(frozen=True)
class SetIndex(Node):
    target: Index
    value: "Expr"
    op: str | None  # "+" for +=, and so on


@dataclass(frozen=True)
class SetAttribute(Node):
    target: Attribute
    value: "Expr"
    op: str | None


@dataclass(frozen=True)
class Unpack(Node):
    targets: list["Expr"]  # names, items or attributes
    value: "Expr"


@dataclass(frozen=True)
class ClassDef(Node):
    name: str
    parent: "Expr | None"
    methods: list["FunctionDef"]


@dataclass(frozen=True)
class Pass(Node):
    pass


@dataclass(frozen=True)
class For(Node):
    names: list[str]
    items: "Expr"
    body: list["Stmt"]


@dataclass(frozen=True)
class Break(Node):
    pass


@dataclass(frozen=True)
class Continue(Node):
    pass


@dataclass(frozen=True)
class Try(Node):
    body: list["Stmt"]
    name: str | None  # variable that receives the error message
    handler: list["Stmt"] | None
    cleanup: list["Stmt"]  # the 'finally' block


@dataclass(frozen=True)
class Use(Node):
    path: str
    alias: str | None


@dataclass(frozen=True)
class Global(Node):
    names: list[str]


@dataclass(frozen=True)
class ExpressionStatement(Node):
    expression: "Expr"


@dataclass(frozen=True)
class If(Node):
    branches: list[tuple["Expr", list["Stmt"]]]  # "if" followed by any "elif"s
    else_body: list["Stmt"]


@dataclass(frozen=True)
class Repeat(Node):
    count: "Expr"
    body: list["Stmt"]


@dataclass(frozen=True)
class While(Node):
    condition: "Expr"
    body: list["Stmt"]


@dataclass(frozen=True)
class FunctionDef(Node):
    name: str
    parameters: list[str]
    defaults: list["Expr"]  # for the last len(defaults) parameters
    body: list["Stmt"]
    local_names: frozenset[str]  # parameters and everything assigned in the body


@dataclass(frozen=True)
class Return(Node):
    value: "Expr | None"


Expr = (Literal | Variable | Unary | Binary | Ask | Call | ListLiteral | DictLiteral | Index | Slice
        | Attribute | Interpolation | Conditional | Comprehension | Lambda)
Stmt = (Say | Assign | SetIndex | ExpressionStatement | If | Repeat | While | For | Break
        | Continue | Try | Use | Global | FunctionDef | Return | SetAttribute | Unpack
        | ClassDef | Pass)

COMPOUND = {
    TokenType.PLUS_ASSIGN: "+", TokenType.MINUS_ASSIGN: "-",
    TokenType.STAR_ASSIGN: "*", TokenType.SLASH_ASSIGN: "/",
}

COMPARISONS = (
    TokenType.EQUAL, TokenType.NOT_EQUAL, TokenType.LESS,
    TokenType.LESS_EQUAL, TokenType.GREATER, TokenType.GREATER_EQUAL,
)


def names_in(body: list[Stmt]) -> tuple[set[str], set[str]]:
    """Names a block assigns and names it declares global (nested functions excluded)."""
    assigned: set[str] = set()
    declared: set[str] = set()
    for statement in body:
        blocks: list[list[Stmt]] = []
        match statement:
            case Assign() | FunctionDef() | ClassDef():
                assigned.add(statement.name)
            case Unpack():
                assigned.update(t.name for t in statement.targets if isinstance(t, Variable))
            case Use() if statement.alias:
                assigned.add(statement.alias)
            case Global():
                declared.update(statement.names)
            case For():
                assigned.update(statement.names)
                blocks = [statement.body]
            case If():
                blocks = [branch for _, branch in statement.branches] + [statement.else_body]
            case Repeat() | While():
                blocks = [statement.body]
            case Try():
                if statement.name:
                    assigned.add(statement.name)
                blocks = [statement.body, statement.handler or [], statement.cleanup]
        for block in blocks:
            inner_assigned, inner_declared = names_in(block)
            assigned |= inner_assigned
            declared |= inner_declared
    return assigned, declared


class Parser:
    def __init__(self, tokens: list[Token], interactive: bool = False) -> None:
        self.tokens = tokens
        self.pos = 0
        self.interactive = interactive  # the REPL accepts bare expressions
        self.function_depth = 0
        self.loop_depth = 0

    def parse(self) -> list[Stmt]:
        statements = []
        while not self.check(TokenType.EOF):
            statements.append(self.statement())
        return statements

    # Token helpers

    def peek(self) -> Token:
        return self.tokens[self.pos]

    def check(self, *kinds: TokenType) -> bool:
        return self.peek().type in kinds

    def advance(self) -> Token:
        token = self.peek()
        if token.type != TokenType.EOF:
            self.pos += 1
        return token

    def match(self, *kinds: TokenType) -> Token | None:
        return self.advance() if self.check(*kinds) else None

    def expect(self, kind: TokenType, message: str) -> Token:
        if not self.check(kind):
            raise self.error(message)
        return self.advance()

    def error(self, message: str, token: Token | None = None) -> AnakinSyntaxError:
        token = token or self.peek()
        return AnakinSyntaxError(message, token.line, token.column)

    def end_of_statement(self) -> None:
        self.expect(TokenType.NEWLINE, "Expected the end of the line here")

    # Statements

    def statement(self) -> Stmt:
        token = self.peek()
        line, column = token.line, token.column
        match token.type:
            case TokenType.SAY:
                self.advance()
                value = self.expression()
                self.end_of_statement()
                return Say(line, column, value)
            case TokenType.IF:
                return self.if_statement()
            case TokenType.REPEAT:
                self.advance()
                count = self.expression()
                return Repeat(line, column, count, self.loop_block())
            case TokenType.WHILE:
                self.advance()
                condition = self.expression()
                return While(line, column, condition, self.loop_block())
            case TokenType.FUNC:
                return self.function_definition()
            case TokenType.FOR:
                self.advance()
                names = self.loop_names()
                items = self.expression()
                return For(line, column, names, items, self.loop_block())
            case TokenType.CLASS:
                return self.class_definition()
            case TokenType.PASS:
                self.advance()
                self.end_of_statement()
                return Pass(line, column)
            case TokenType.BREAK | TokenType.CONTINUE:
                if not self.loop_depth:
                    raise self.error(f"'{token.value}' can only be used inside a loop")
                self.advance()
                self.end_of_statement()
                kind = Break if token.type == TokenType.BREAK else Continue
                return kind(line, column)
            case TokenType.TRY:
                return self.try_statement()
            case TokenType.USE:
                self.advance()
                path = self.expect(TokenType.STRING, 'Write the file name in quotes: use "tools.ani"')
                alias = None
                if self.check(TokenType.NAME) and self.peek().value == "as":
                    self.advance()
                    alias = str(self.expect(TokenType.NAME, "Expected a name after 'as'").value)
                self.end_of_statement()
                return Use(line, column, str(path.value), alias)
            case TokenType.GLOBAL:
                if not self.function_depth:
                    raise self.error("'global' can only be used inside a function")
                self.advance()
                names = [str(self.expect(TokenType.NAME, "Expected a variable name").value)]
                while self.match(TokenType.COMMA):
                    names.append(str(self.expect(TokenType.NAME, "Expected a variable name").value))
                self.end_of_statement()
                return Global(line, column, names)
            case TokenType.CATCH | TokenType.FINALLY:
                raise self.error(f"'{token.value}' has no matching 'try'")
            case TokenType.RETURN:
                if not self.function_depth:
                    raise self.error("'return' can only be used inside a function")
                self.advance()
                value = None if self.check(TokenType.NEWLINE) else self.expression()
                self.end_of_statement()
                return Return(line, column, value)
            case TokenType.ELSE | TokenType.ELIF:
                raise self.error(f"'{token.value}' has no matching 'if'")
            case TokenType.INDENT:
                raise self.error("Unexpected indentation")
        expression = self.expression()
        if self.check(TokenType.COMMA):
            return self.unpack(line, column, expression)
        if self.check(TokenType.ASSIGN, *COMPOUND):
            operator = self.advance()
            op = COMPOUND.get(operator.type)
            value = self.expression()
            self.end_of_statement()
            if isinstance(expression, Index):
                return SetIndex(line, column, expression, value, op)
            if isinstance(expression, Attribute):
                return SetAttribute(line, column, expression, value, op)
            if isinstance(expression, Variable):
                if op:
                    value = Binary(operator.line, operator.column, op, expression, value)
                return Assign(line, column, expression.name, value)
            raise self.error("Only a variable, item or field can go before '='", operator)
        if not self.interactive and not isinstance(expression, (Call, Ask)):
            raise self.error("This line does nothing. Did you mean 'say'?", token)
        self.end_of_statement()
        return ExpressionStatement(line, column, expression)

    def unpack(self, line: int, column: int, first: Expr) -> Unpack:
        """a, b = b, a"""
        targets = [first]
        while self.match(TokenType.COMMA):
            targets.append(self.expression())
        if not all(isinstance(t, (Variable, Index, Attribute)) for t in targets):
            raise self.error("Only variables, items or fields can go before '='")
        self.expect(TokenType.ASSIGN, "Expected '=' after the names")
        value = self.expression()
        if self.check(TokenType.COMMA):
            values = [value]
            while self.match(TokenType.COMMA):
                values.append(self.expression())
            value = ListLiteral(value.line, value.column, values)
        self.end_of_statement()
        return Unpack(line, column, targets, value)

    def loop_names(self) -> list[str]:
        """The names between 'for' and 'in'."""
        names = [str(self.expect(TokenType.NAME, "Expected a variable name after 'for'").value)]
        while self.match(TokenType.COMMA):
            names.append(str(self.expect(TokenType.NAME, "Expected a variable name").value))
        self.expect(TokenType.IN, "Expected 'in'")
        return names

    def try_statement(self) -> Try:
        start = self.advance()
        body = self.block()
        name, handler, cleanup = None, None, []
        if self.match(TokenType.CATCH):
            caught = self.match(TokenType.NAME)
            name = str(caught.value) if caught else None
            handler = self.block()
        if self.match(TokenType.FINALLY):
            cleanup = self.block()
        elif handler is None:
            raise self.error("'try' needs a 'catch' or 'finally' after its block")
        return Try(start.line, start.column, body, name, handler, cleanup)

    def class_definition(self) -> ClassDef:
        start = self.advance()
        name = self.expect(TokenType.NAME, "Expected a class name")
        parent = None
        if self.match(TokenType.LPAREN):
            parent = self.expression()
            self.expect(TokenType.RPAREN, "Expected ')' after the parent class")
        methods = []
        for statement in self.block():
            if isinstance(statement, FunctionDef):
                methods.append(statement)
            elif not isinstance(statement, Pass):
                raise AnakinSyntaxError(
                    "A class can only contain functions", statement.line, statement.column)
        return ClassDef(start.line, start.column, str(name.value), parent, methods)

    def block(self) -> list[Stmt]:
        self.expect(TokenType.COLON, "Expected ':' at the end of this line")
        self.expect(TokenType.NEWLINE, "Put the block on the next line, after ':'")
        self.expect(TokenType.INDENT, "Expected an indented block")
        statements = []
        while not self.match(TokenType.DEDENT):
            statements.append(self.statement())
        return statements

    def loop_block(self) -> list[Stmt]:
        self.loop_depth += 1
        body = self.block()
        self.loop_depth -= 1
        return body

    def if_statement(self) -> If:
        start = self.advance()
        branches = [(self.expression(), self.block())]
        while self.match(TokenType.ELIF):
            branches.append((self.expression(), self.block()))
        else_body = self.block() if self.match(TokenType.ELSE) else []
        return If(start.line, start.column, branches, else_body)

    def function_definition(self) -> FunctionDef:
        start = self.advance()
        name = self.expect(TokenType.NAME, "Expected a function name")
        parameters, defaults = self.parameters()
        self.function_depth += 1
        outer_loops, self.loop_depth = self.loop_depth, 0
        body = self.block()
        self.loop_depth = outer_loops
        self.function_depth -= 1
        assigned, declared = names_in(body)
        if clash := declared & set(parameters):
            raise self.error(f"'{min(clash)}' cannot be both a parameter and global", start)
        local_names = frozenset(assigned - declared) | frozenset(parameters)
        return FunctionDef(start.line, start.column, str(name.value), parameters, defaults,
                           body, local_names)

    def parameters(self) -> tuple[list[str], list[Expr]]:
        self.expect(TokenType.LPAREN, "Expected '('")
        parameters: list[str] = []
        defaults: list[Expr] = []
        while not self.check(TokenType.RPAREN):
            parameter = self.expect(TokenType.NAME, "Expected a parameter name")
            if parameter.value in parameters:
                raise self.error(f"Parameter '{parameter.value}' is repeated", parameter)
            parameters.append(str(parameter.value))
            if self.match(TokenType.ASSIGN):
                defaults.append(self.expression())
            elif defaults:
                raise self.error("Parameters with defaults must come last", parameter)
            if not self.match(TokenType.COMMA):
                break
        self.expect(TokenType.RPAREN, "Expected ')' after the parameters")
        return parameters, defaults

    def lambda_expression(self) -> Lambda:
        """func(x) => x * 2"""
        start = self.advance()
        parameters, defaults = self.parameters()
        self.expect(TokenType.ARROW, "Expected '=>' after the parameters")
        value = self.expression()
        body = [Return(value.line, value.column, value)]
        definition = FunctionDef(start.line, start.column, "func", parameters, defaults,
                                 body, frozenset(parameters))
        return Lambda(start.line, start.column, definition)

    # Expressions

    def expression(self) -> Expr:
        node = self.or_expression()
        if word := self.match(TokenType.IF):  # a if condition else b
            condition = self.or_expression()
            self.expect(TokenType.ELSE, "Expected 'else'")
            return Conditional(word.line, word.column, condition, node, self.expression())
        return node

    def binary(self, operand, *kinds: TokenType) -> Expr:
        """Parse a left-associative chain of operators."""
        node = operand()
        while op := self.match(*kinds):
            node = Binary(op.line, op.column, str(op.value), node, operand())
        return node

    def or_expression(self) -> Expr:
        return self.binary(self.and_expression, TokenType.OR)

    def and_expression(self) -> Expr:
        return self.binary(self.not_expression, TokenType.AND)

    def not_expression(self) -> Expr:
        if op := self.match(TokenType.NOT):
            return Unary(op.line, op.column, "not", self.not_expression())
        return self.comparison()

    def comparison(self) -> Expr:
        node = self.additive()
        negated = self.check(TokenType.NOT) and self.tokens[self.pos + 1].type == TokenType.IN
        if negated:
            self.advance()
        if op := self.match(*COMPARISONS, TokenType.IN):
            node = Binary(op.line, op.column, str(op.value), node, self.additive())
            if negated:
                node = Unary(op.line, op.column, "not", node)
            if self.check(*COMPARISONS, TokenType.IN):
                raise self.error("Comparisons cannot be chained. Join them with 'and'")
        return node

    def additive(self) -> Expr:
        return self.binary(self.term, TokenType.PLUS, TokenType.MINUS)

    def term(self) -> Expr:
        return self.binary(self.unary, TokenType.STAR, TokenType.SLASH,
                           TokenType.FLOOR_DIVIDE, TokenType.PERCENT)

    def unary(self) -> Expr:
        if op := self.match(TokenType.MINUS):
            return Unary(op.line, op.column, "-", self.unary())
        return self.power()

    def power(self) -> Expr:
        node = self.postfix()
        if op := self.match(TokenType.POWER):  # groups from the right
            node = Binary(op.line, op.column, "**", node, self.unary())
        return node

    def postfix(self) -> Expr:
        node = self.primary()
        while op := self.match(TokenType.LBRACKET, TokenType.LPAREN, TokenType.DOT):
            if op.type == TokenType.DOT:
                name = self.expect(TokenType.NAME, "Expected a name after '.'")
                node = Attribute(name.line, name.column, node, str(name.value))
            elif op.type == TokenType.LPAREN:
                arguments, keywords = self.arguments()
                node = Call(node.line, node.column, node, arguments, keywords)
            else:
                node = self.subscript(node, op)
        return node

    def subscript(self, target: Expr, op: Token) -> Expr:
        start = None if self.check(TokenType.COLON) else self.expression()
        if self.match(TokenType.COLON):
            end = None if self.check(TokenType.RBRACKET) else self.expression()
            node = Slice(op.line, op.column, target, start, end)
        else:
            node = Index(op.line, op.column, target, start)
        self.expect(TokenType.RBRACKET, "Expected ']'")
        return node

    def primary(self) -> Expr:
        token = self.peek()
        line, column = token.line, token.column
        match token.type:
            case TokenType.NUMBER | TokenType.STRING:
                self.advance()
                return Literal(line, column, token.value)
            case TokenType.TRUE | TokenType.FALSE:
                self.advance()
                return Literal(line, column, token.type == TokenType.TRUE)
            case TokenType.NOTHING:
                self.advance()
                return Literal(line, column, None)
            case TokenType.FSTRING:
                self.advance()
                return self.interpolation(token)
            case TokenType.FUNC:
                return self.lambda_expression()
            case TokenType.LBRACKET:
                self.advance()
                items: list[Expr] = []
                while not self.check(TokenType.RBRACKET):
                    items.append(self.expression())
                    if len(items) == 1 and self.match(TokenType.FOR):
                        return self.comprehension(line, column, items[0])
                    if not self.match(TokenType.COMMA):
                        break
                self.expect(TokenType.RBRACKET, "Expected ']' or ','")
                return ListLiteral(line, column, items)
            case TokenType.LBRACE:
                self.advance()
                pairs: list[tuple[Expr, Expr]] = []
                while not self.check(TokenType.RBRACE):
                    key = self.expression()
                    self.expect(TokenType.COLON, "Expected ':' after the key")
                    pairs.append((key, self.expression()))
                    if not self.match(TokenType.COMMA):
                        break
                self.expect(TokenType.RBRACE, "Expected '}' or ','")
                return DictLiteral(line, column, pairs)
            case TokenType.ASK:
                self.advance()
                # Stops before comparisons, so: ask "Go? " == "yes"
                return Ask(line, column, self.additive())
            case TokenType.NAME:
                self.advance()
                return Variable(line, column, str(token.value))
            case TokenType.LPAREN:
                self.advance()
                inner = self.expression()
                self.expect(TokenType.RPAREN, "Expected ')'")
                return inner
        raise self.error("Expected a value here")

    def comprehension(self, line: int, column: int, item: Expr) -> Comprehension:
        """[x * 2 for x in items if x > 0]"""
        names = self.loop_names()
        items = self.or_expression()  # so that 'if' is left for the filter
        condition = self.or_expression() if self.match(TokenType.IF) else None
        self.expect(TokenType.RBRACKET, "Expected ']'")
        return Comprehension(line, column, item, names, items, condition)

    def interpolation(self, token: Token) -> Interpolation:
        parts: list[Expr] = []
        for piece in token.value:
            if isinstance(piece, str):
                parts.append(Literal(token.line, token.column, piece))
                continue
            code, column = piece
            try:
                inner = [Token(t.type, t.value, token.line, t.column + column - 1)
                         for t in tokenize(code)]
            except AnakinSyntaxError as problem:
                raise AnakinSyntaxError(
                    problem.message, token.line, problem.column + column - 1) from None
            parser = Parser(inner)
            parts.append(parser.expression())
            parser.end_of_statement()
        return Interpolation(token.line, token.column, parts)

    def arguments(self) -> tuple[list[Expr], list[tuple[str, Expr]]]:
        arguments: list[Expr] = []
        keywords: list[tuple[str, Expr]] = []
        while not self.check(TokenType.RPAREN):
            if (self.check(TokenType.NAME)
                    and self.tokens[self.pos + 1].type == TokenType.ASSIGN):
                name = self.advance()
                self.advance()
                if any(name.value == existing for existing, _ in keywords):
                    raise self.error(f"'{name.value}' is given twice", name)
                keywords.append((str(name.value), self.expression()))
            elif keywords:
                raise self.error("Named arguments must come after the others")
            else:
                arguments.append(self.expression())
            if not self.match(TokenType.COMMA):
                break
        self.expect(TokenType.RPAREN, "Expected ')' after the arguments")
        return arguments, keywords


def parse(tokens: list[Token], interactive: bool = False) -> list[Stmt]:
    parser = Parser(tokens, interactive)
    try:
        return parser.parse()
    except RecursionError:
        raise parser.error("The code is nested too deeply") from None
