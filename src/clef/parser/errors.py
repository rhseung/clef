from collections.abc import Collection, Iterator, Sequence

from clef.diagnostics import Code, DiagnosticBag
from clef.lexer.token import (
    Amp,
    Eof,
    LBracket,
    LParen,
    Minus,
    Newline,
    PitchClassToken,
    Plus,
    RBracket,
    RParen,
    Star,
    Token,
)
from clef.parser.terminals import terminal_name


def bracket_stacks(tokens: Sequence[Token]) -> Iterator[list[Token]]:
    """token마다 그때까지 열려 있는 괄호들. 같은 list를 고쳐 가며 내놓음

    Example:
        ( [ ] -> [(], [(, []], [(]
    """
    opened: list[Token] = []
    for token in tokens:
        match token:
            case LParen() | LBracket():
                opened.append(token)
            case RParen() | RBracket() if opened:
                opened.pop()
            case _:
                pass
        yield opened


def find_unclosed(tokens: Sequence[Token]) -> Token | None:
    """가장 안쪽에서 닫히지 않은 괄호

    Example:
        (C4 [E4 -> [
    """
    *_, opened = [list[Token](), *bracket_stacks(tokens)]
    return opened[-1] if opened else None


def report_syntax_error(
    tokens: Sequence[Token],
    index: int,
    expected: Collection[str],
    atom_start: Collection[str],
    diagnostics: DiagnosticBag,
) -> None:
    """상황에 맞는 E002, E010, E011. atom_start는 FIRST(Atom)

    Example:
        m1 = C4 E -> E002
    """
    token = tokens[index]
    at_end = isinstance(token, Eof) or (
        isinstance(token, Newline) and isinstance(tokens[index + 1], Eof)
    )
    found = "end of line" if isinstance(token, Newline | Eof) else f"'{token.lexeme}'"

    if at_end and (opener := find_unclosed(tokens)) is not None:
        diagnostics.report(Code.E011, opener.span, f"unclosed '{opener.lexeme}'")
        return
    if isinstance(token, PitchClassToken):
        message = f"note '{token.lexeme}' needs an octave (for example {token.lexeme}4)"
        diagnostics.report(Code.E002, token.span, message)
        return

    # Atom이 올 수 있고 줄을 끝낼 수는 없으면 식이 반드시 와야 하는 자리
    if set(expected) >= set(atom_start) and terminal_name(Newline) not in expected:
        previous = tokens[index - 1] if index > 0 else None
        match previous:
            case Plus() | Minus() | Star() | Amp():
                message = f"expected expression after '{previous.lexeme}'"
            case _:
                message = f"expected expression, found {found}"
    else:
        message = f"unexpected {found}"
    diagnostics.report(Code.E010, token.span, message)
