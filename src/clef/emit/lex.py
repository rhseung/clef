from clef.lexer.token import Eof, Token


def format_tokens(tokens: list[Token]) -> str:
    """--phase lex 출력. Eof는 출력하지 않는다

    Example:
        [NoteToken, Newline, Eof] -> "1:1 NOTE C4\\n1:3 NEWLINE \\\\n\\n"
    """
    return "".join(f"{token}\n" for token in tokens if not isinstance(token, Eof))
