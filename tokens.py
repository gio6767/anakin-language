"""Token types and the Token record."""

from dataclasses import dataclass
from enum import Enum, auto


class TokenType(Enum):
    # Literals and names
    NUMBER = auto()
    STRING = auto()
    FSTRING = auto()
    NAME = auto()

    # Keywords
    SAY = auto()
    ASK = auto()
    IF = auto()
    ELIF = auto()
    ELSE = auto()
    REPEAT = auto()
    WHILE = auto()
    FUNC = auto()
    RETURN = auto()
    TRUE = auto()
    FALSE = auto()
    AND = auto()
    OR = auto()
    NOT = auto()
    FOR = auto()
    IN = auto()
    BREAK = auto()
    CONTINUE = auto()
    TRY = auto()
    CATCH = auto()
    USE = auto()
    GLOBAL = auto()
    NOTHING = auto()
    CLASS = auto()
    PASS = auto()
    FINALLY = auto()

    # Operators and punctuation
    ASSIGN = auto()
    EQUAL = auto()
    NOT_EQUAL = auto()
    LESS = auto()
    LESS_EQUAL = auto()
    GREATER = auto()
    GREATER_EQUAL = auto()
    PLUS = auto()
    MINUS = auto()
    STAR = auto()
    SLASH = auto()
    PERCENT = auto()
    LPAREN = auto()
    RPAREN = auto()
    COMMA = auto()
    COLON = auto()
    LBRACKET = auto()
    RBRACKET = auto()
    LBRACE = auto()
    RBRACE = auto()
    POWER = auto()
    FLOOR_DIVIDE = auto()
    PLUS_ASSIGN = auto()
    MINUS_ASSIGN = auto()
    STAR_ASSIGN = auto()
    SLASH_ASSIGN = auto()
    DOT = auto()
    ARROW = auto()

    # Layout
    NEWLINE = auto()
    INDENT = auto()
    DEDENT = auto()
    EOF = auto()


KEYWORDS: dict[str, TokenType] = {
    kind.name.lower(): kind
    for kind in (
        TokenType.SAY, TokenType.ASK, TokenType.IF, TokenType.ELIF, TokenType.ELSE,
        TokenType.REPEAT, TokenType.WHILE, TokenType.FUNC, TokenType.RETURN,
        TokenType.TRUE, TokenType.FALSE, TokenType.AND, TokenType.OR, TokenType.NOT,
        TokenType.FOR, TokenType.IN, TokenType.BREAK, TokenType.CONTINUE, TokenType.TRY,
        TokenType.CATCH, TokenType.USE, TokenType.GLOBAL, TokenType.NOTHING,
        TokenType.CLASS, TokenType.PASS, TokenType.FINALLY,
    )
}

# Longer symbols must be listed before their shorter prefixes.
SYMBOLS: dict[str, TokenType] = {
    "=>": TokenType.ARROW,
    "**": TokenType.POWER,
    "//": TokenType.FLOOR_DIVIDE,
    "+=": TokenType.PLUS_ASSIGN,
    "-=": TokenType.MINUS_ASSIGN,
    "*=": TokenType.STAR_ASSIGN,
    "/=": TokenType.SLASH_ASSIGN,
    ".": TokenType.DOT,
    "[": TokenType.LBRACKET,
    "]": TokenType.RBRACKET,
    "{": TokenType.LBRACE,
    "}": TokenType.RBRACE,
    "==": TokenType.EQUAL,
    "!=": TokenType.NOT_EQUAL,
    "<=": TokenType.LESS_EQUAL,
    ">=": TokenType.GREATER_EQUAL,
    "=": TokenType.ASSIGN,
    "<": TokenType.LESS,
    ">": TokenType.GREATER,
    "+": TokenType.PLUS,
    "-": TokenType.MINUS,
    "*": TokenType.STAR,
    "/": TokenType.SLASH,
    "%": TokenType.PERCENT,
    "(": TokenType.LPAREN,
    ")": TokenType.RPAREN,
    ",": TokenType.COMMA,
    ":": TokenType.COLON,
}


@dataclass(frozen=True)
class Token:
    type: TokenType
    value: object
    line: int
    column: int
