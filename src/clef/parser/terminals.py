from collections.abc import Sequence

from clef.grammar.grammar import END
from clef.grammar.lr_driver import ERROR
from clef.lexer.token import Eof, IdentToken, LParen, Token


class CallLeftParen(Token):
    """함수 호출의 `(`

    Example:
        f(x)의 `(`
    """

    kind = "CALL_LEFT_PAREN"


class ErrorToken(Token):
    """error recovery에서 쓰는 token

    Example:
        Line -> ERROR NEWLINE
    """

    kind = ERROR


def terminal_name(kind: type[Token]) -> str:
    """token class의 grammar terminal 이름

    Example:
        Plus -> "+", IdentToken -> "IDENT"
    """
    return kind.spelling or kind.kind


def terminal_of(tokens: Sequence[Token], index: int) -> str:
    """token의 grammar terminal 이름. 마지막은 "$"

    Example:
        f(x)의 "(" -> "CALL_LEFT_PAREN", f (x)의 "(" -> "("
    """
    token = tokens[index]
    match token:
        case Eof():
            return END
        case LParen(space_before=False) if index > 0 and isinstance(tokens[index - 1], IdentToken):
            return CallLeftParen.kind
        case _:
            return terminal_name(type(token))
