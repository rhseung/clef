from dataclasses import dataclass

from clef.automata.charset import CharSet
from clef.automata.regex import Chars, Regex, between, literal, one_of
from clef.diagnostics import Code
from clef.lexer.token import RULES, Token


@dataclass(frozen=True, slots=True)
class SkipRule:
    r"""토큰을 만들지 않는 규칙

    Example:
        "// melody", "  \t"
    """

    regex: Regex


@dataclass(frozen=True, slots=True)
class TokenRule:
    """토큰을 만드는 규칙

    Example:
        "C#4" -> NOTE, "time" -> KW_TIME, "+" -> PLUS
    """

    regex: Regex
    token: type[Token]


@dataclass(frozen=True, slots=True)
class ErrorRule:
    """오류를 보고하는 규칙

    Example:
        "C10" -> E002, "2x" -> E003, "Hello" -> E001, "_a" -> E001
    """

    regex: Regex
    code: Code


type Rule = SkipRule | TokenRule | ErrorRule

_digit = between("0", "9")
_alpha = between("a", "z") | between("A", "Z")
_word = _alpha | _digit | one_of("_")
_upper_note = between("A", "G") + one_of("#", "b").optional()

SKIP_RULES: list[Rule] = [
    SkipRule(literal("//") + Chars(~CharSet.of("\n")).star()),  # comment, "// melody"
    SkipRule(one_of(" ", "\t", "\r").plus()),  # some escape strings, "  \t"
]

ERROR_RULES: list[Rule] = [
    ErrorRule(_upper_note + _word.plus(), Code.E002),  # "C10"
    ErrorRule(_digit.plus() + (_alpha | one_of("_")) + _word.star(), Code.E003),  # "2x"
    ErrorRule(between("A", "Z") + _word.star(), Code.E001),  # Hello
    ErrorRule(literal("_") + _word.plus(), Code.E001),  # _a
]


def lex_rules() -> list[Rule]:
    """우선순위 순서의 전체 규칙

    Example:
        [Skip..., TokenRule..., ErrorRule...]  # 같은 길이면 앞이 이김
    """
    return [*SKIP_RULES, *(TokenRule(r, t) for r, t in RULES), *ERROR_RULES]
