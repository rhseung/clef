from clef.common.span import Span
from clef.lexer.token import RULES, KwTime, Newline, NoteToken, Plus
from clef.music.pitch import Accidental, Letter


def test_token_format() -> None:
    note = NoteToken(
        lexeme="C#4",
        span=Span(1, 6, 9),
        letter=Letter.C,
        accidental=Accidental.SHARP,
        octave=4,
    )
    assert str(note) == "1:6 NOTE C#4"
    assert str(Plus(lexeme="+", span=Span(1, 2, 3))) == "1:2 PLUS +"
    assert str(Newline(lexeme="\n", span=Span(1, 9, 9))) == "1:9 NEWLINE \\n"


def test_rules_keep_declaration_order() -> None:
    order = [token for _, token in RULES]
    assert order.index(Newline) < order.index(KwTime) < order.index(NoteToken)
