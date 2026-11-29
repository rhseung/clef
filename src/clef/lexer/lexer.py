from dataclasses import dataclass, field
from functools import cache
from typing import assert_never

from clef.automata.dfa import Dfa
from clef.common.span import SourceFile, Span
from clef.diagnostics import Code, DiagnosticBag
from clef.lexer.rules import ErrorRule, Rule, SkipRule, TokenRule, lex_rules
from clef.lexer.scanner import Lexeme, compile_rules, scan
from clef.lexer.token import (
    Eof,
    IntervalToken,
    IntToken,
    LBracket,
    LParen,
    Newline,
    RBracket,
    RParen,
    Token,
)

MAX_INT = 2**53 - 1


@cache
def _compiled() -> tuple[Dfa, list[Rule]]:
    """DFA는 처음 한 번만 만듦"""
    rules = lex_rules()
    return compile_rules(rules), rules


def _printable(ch: str) -> str:
    """출력할 수 없는 글자는 코드 포인트로

    Example:
        "?" -> ?, "\\0" -> U+0000
    """
    return ch if ch.isprintable() else f"U+{ord(ch):04X}"


def _too_large(digits: str) -> bool:
    """MAX_INT 초과인지. 아주 긴 숫자는 int() 전에 길이로 거름

    Example:
        "9007199254740992" -> True
    """
    significant = digits.lstrip("0")
    return len(significant) > 16 or int(significant or "0") > MAX_INT


@dataclass(eq=False)
class Lexer:
    """스캐너의 조각을 토큰으로 바꾸고 오류 보고

    Example:
        "(C4\\nD4)" -> 괄호 안의 줄바꿈은 버림
    """

    source: SourceFile
    diagnostics: DiagnosticBag
    _text: str = field(init=False)
    _tokens: list[Token] = field(init=False, default_factory=list)
    _depth: int = field(init=False, default=0)
    _space_before: bool = field(init=False, default=False)

    def __post_init__(self) -> None:
        """맨 앞의 BOM 제거"""
        self._text = self.source.text.removeprefix("\ufeff")

    def _handle(self, lexeme: Lexeme) -> None:
        """조각 하나를 규칙 종류에 따라 처리"""
        match lexeme.rule:
            case None:
                self._error(Code.E001, lexeme)
            case SkipRule():
                self._space_before = True
                return
            case ErrorRule(code=code):
                self._error(code, lexeme)
            case TokenRule(token=token):
                self._add(token, lexeme)
            case _:
                assert_never(lexeme.rule)
        self._space_before = False

    def _add(self, kind: type[Token], lexeme: Lexeme) -> None:
        """토큰 추가. 괄호 깊이를 세고 불필요한 줄바꿈은 버림

        Example:
            "\\n\\nC4\\n\\n" -> NOTE, NEWLINE
        """
        text, span = lexeme.text, lexeme.span
        if issubclass(kind, IntToken | IntervalToken) and _too_large(text.rstrip("dst")):
            shown = text if len(text) <= 40 else f"{text[:40]}..."
            self.diagnostics.report(Code.E004, span, f"integer literal too large: '{shown}'")
            return

        token = kind.from_lexeme(text, span, self._space_before)
        match token:
            case LParen() | LBracket():
                self._depth += 1
            case RParen() | RBracket() if self._depth > 0:
                self._depth -= 1
            case Newline():
                if self._depth > 0 or not self._tokens or isinstance(self._tokens[-1], Newline):
                    return
            case _:
                pass

        self._tokens.append(token)

    def _error(self, code: Code, lexeme: Lexeme) -> None:
        """코드에 맞는 메시지로 보고

        Example:
            "C10" -> invalid note, "2x" -> invalid interval
        """
        text = lexeme.text
        match code:
            case Code.E002 if any(ch.isdigit() for ch in text):
                message = f"invalid note '{text}': the octave must be a single digit"
            case Code.E002:
                message = (
                    f"invalid note '{text}': a note is a letter A to G, "
                    "an optional # or b, and one octave digit"
                )
            case Code.E003:
                message = f"invalid interval '{text}': use d (scale steps) or st (semitones)"
            case _ if len(text) == 1:
                message = f"unexpected character '{_printable(text)}'"
            case _:
                message = f"unexpected word '{text}'"
        self.diagnostics.report(code, lexeme.span, message)

    def tokenize(self) -> list[Token]:
        """전체를 토큰으로. 끝은 항상 EOF, 빈 파일은 E005

        Example:
            "C4" -> [NoteToken, Newline, Eof]
        """
        dfa, rules = _compiled()
        end = Span(1, 1, 1)

        for lexeme in scan(dfa, rules, self._text):
            self._handle(lexeme)
            if lexeme.text == "\n":
                end = Span(lexeme.span.line + 1, 1, 1)
            else:
                end = Span(lexeme.span.line, lexeme.span.end_col, lexeme.span.end_col)

        if not self._tokens and not self.diagnostics.has_errors:
            self.diagnostics.report(
                Code.E005, Span(1, 1, 1), "this is not a valid program: the file is empty"
            )

        if self._tokens and not isinstance(self._tokens[-1], Newline):
            self._tokens.append(Newline(lexeme="\n", span=end))
        self._tokens.append(Eof(lexeme="", span=end))
        return self._tokens


def lex(source: SourceFile, diagnostics: DiagnosticBag) -> list[Token]:
    """파이프라인 1단계

    Example:
        lex(SourceFile("a.clef", "C4"), bag) -> [NoteToken, Newline, Eof]
    """
    return Lexer(source, diagnostics).tokenize()


def dump_tokens(tokens: list[Token]) -> str:
    """--phase lex 출력. Eof는 출력하지 않는다

    Example:
        [NoteToken, Newline, Eof] -> "1:1 NOTE C4\\n1:3 NEWLINE \\\\n\\n"
    """
    return "".join(f"{token}\n" for token in tokens if not isinstance(token, Eof))
