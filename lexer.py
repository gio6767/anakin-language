"""Turns source text into tokens, including INDENT and DEDENT."""

import re

from errors import AnakinSyntaxError, IncompleteInput
from tokens import KEYWORDS, SYMBOLS, Token, TokenType

NUMBER_PATTERN = re.compile(r"[0-9]+(\.[0-9]+)?")
NAME_PATTERN = re.compile(r"[^\W\d]\w*")
CLOSERS = {")": "(", "]": "[", "}": "{"}
ESCAPES = {"n": "\n", "t": "\t", '"': '"', "'": "'", "\\": "\\"}


class Lexer:
    def __init__(self, source: str) -> None:
        self.lines = source.replace("\r\n", "\n").split("\n")
        self.tokens: list[Token] = []
        self.indents = [0]
        self.open_parens: list[Token] = []

    def tokenize(self) -> list[Token]:
        for number, text in enumerate(self.lines, start=1):
            self.scan_line(number, text)
        if self.open_parens:
            paren = self.open_parens[-1]
            raise IncompleteInput(f"This '{paren.value}' is never closed", paren.line, paren.column)
        end = len(self.lines) + 1
        while len(self.indents) > 1:
            self.indents.pop()
            self.add(TokenType.DEDENT, None, end, 1)
        self.add(TokenType.EOF, None, end, 1)
        return self.tokens

    def add(self, kind: TokenType, value: object, line: int, column: int) -> None:
        self.tokens.append(Token(kind, value, line, column))

    def scan_line(self, line: int, text: str) -> None:
        pos = 0
        # Inside parentheses a line simply continues the previous one.
        if not self.open_parens:
            pos = len(text) - len(text.lstrip(" \t"))
            if pos == len(text) or text[pos] == "#":
                return  # blank and comment lines do not affect indentation
            self.handle_indentation(line, text[:pos])

        while pos < len(text):
            char, column = text[pos], pos + 1
            if char in " \t":
                pos += 1
            elif char == "#":
                break
            elif char in "\"'":
                pos = self.scan_string(line, text, pos)
            elif match := NUMBER_PATTERN.match(text, pos):
                pos = self.scan_number(line, text, match)
            elif char == "f" and text[pos + 1:pos + 2] in ('"', "'"):
                pos = self.scan_fstring(line, text, pos)
            elif match := NAME_PATTERN.match(text, pos):
                word = match.group()
                self.add(KEYWORDS.get(word, TokenType.NAME), word, line, column)
                pos = match.end()
            else:
                pos = self.scan_symbol(line, text, pos)

        if not self.open_parens:
            self.add(TokenType.NEWLINE, None, line, len(text) + 1)

    def handle_indentation(self, line: int, indent: str) -> None:
        if "\t" in indent:
            column = indent.index("\t") + 1
            raise AnakinSyntaxError("Indent with spaces, not tabs", line, column)
        width = len(indent)
        if width > self.indents[-1]:
            self.indents.append(width)
            self.add(TokenType.INDENT, None, line, 1)
            return
        while width < self.indents[-1]:
            self.indents.pop()
            self.add(TokenType.DEDENT, None, line, width + 1)
        if width != self.indents[-1]:
            raise AnakinSyntaxError(
                "This indentation does not match any outer block", line, width + 1
            )

    def scan_number(self, line: int, text: str, match: re.Match[str]) -> int:
        column, end = match.start() + 1, match.end()
        if end < len(text) and (text[end].isalnum() or text[end] in "._"):
            raise AnakinSyntaxError("Invalid number", line, column)
        try:
            value = float(match.group()) if match.group(1) else int(match.group())
        except ValueError:  # Python limits the length of integer text
            raise AnakinSyntaxError("This number is too long", line, column) from None
        self.add(TokenType.NUMBER, value, line, column)
        return end

    def scan_string(self, line: int, text: str, start: int) -> int:
        quote, pos = text[start], start + 1
        chars: list[str] = []
        while pos < len(text):
            char = text[pos]
            if char == quote:
                self.add(TokenType.STRING, "".join(chars), line, start + 1)
                return pos + 1
            if char == "\\" and pos + 1 < len(text):
                escape = text[pos + 1]
                if escape not in ESCAPES:
                    raise AnakinSyntaxError(f"Unknown escape '\\{escape}'", line, pos + 1)
                chars.append(ESCAPES[escape])
                pos += 2
            else:
                chars.append(char)
                pos += 1
        raise AnakinSyntaxError("This string is missing its closing quote", line, start + 1)

    def scan_fstring(self, line: int, text: str, start: int) -> int:
        """Split f"a {b} c" into plain text and (code, column) pieces."""
        quote, pos = text[start + 1], start + 2
        parts: list[object] = []
        plain: list[str] = []
        while pos < len(text):
            char = text[pos]
            if char == quote:
                if plain:
                    parts.append("".join(plain))
                self.add(TokenType.FSTRING, parts, line, start + 1)
                return pos + 1
            if char in "{}" and text[pos + 1:pos + 2] == char:  # {{ and }} are braces
                plain.append(char)
                pos += 2
            elif char == "{":
                if plain:
                    parts.append("".join(plain))
                    plain = []
                end = self.closing_brace(line, text, pos)
                code = text[pos + 1:end]
                if not code.strip():
                    raise AnakinSyntaxError("Put a value between { and }", line, pos + 1)
                column = pos + 2 + len(code) - len(code.lstrip())
                parts.append((code.strip(), column))
                pos = end + 1
            elif char == "}":
                raise AnakinSyntaxError("Write }} for a '}' inside an f-string", line, pos + 1)
            elif char == "\\" and pos + 1 < len(text):
                if text[pos + 1] not in ESCAPES:
                    raise AnakinSyntaxError(f"Unknown escape '\\{text[pos + 1]}'", line, pos + 1)
                plain.append(ESCAPES[text[pos + 1]])
                pos += 2
            else:
                plain.append(char)
                pos += 1
        raise AnakinSyntaxError("This string is missing its closing quote", line, start + 1)

    def closing_brace(self, line: int, text: str, start: int) -> int:
        depth, quote = 0, ""
        for pos in range(start, len(text)):
            char = text[pos]
            if quote:
                quote = "" if char == quote else quote
            elif char in "\"'":
                quote = char
            elif char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
                if not depth:
                    return pos
        raise AnakinSyntaxError("This '{' is never closed", line, start + 1)

    def scan_symbol(self, line: int, text: str, pos: int) -> int:
        for symbol, kind in SYMBOLS.items():
            if not text.startswith(symbol, pos):
                continue
            token = Token(kind, symbol, line, pos + 1)
            if symbol in "([{":
                self.open_parens.append(token)
            elif symbol in CLOSERS:
                if not self.open_parens or self.open_parens[-1].value != CLOSERS[symbol]:
                    raise AnakinSyntaxError(f"Unmatched '{symbol}'", line, pos + 1)
                self.open_parens.pop()
            self.tokens.append(token)
            return pos + len(symbol)
        raise AnakinSyntaxError(f"Unexpected character {text[pos]!r}", line, pos + 1)


def tokenize(source: str) -> list[Token]:
    return Lexer(source).tokenize()
