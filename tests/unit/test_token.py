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


def test_spelling_only_for_fixed_text_tokens() -> None:
    spelled = {token.kind: token.spelling for _, token in RULES if token.spelling is not None}
    assert spelled["PLUS"] == "+"
    assert spelled["KW_TIME"] == "time"
    assert spelled["REST"] == "_"
    assert len(spelled) == 12 + 1 + 14  # 키워드, 쉼표, 구두점
    assert Plus.spelling == "+"
    assert NoteToken.spelling is None
    assert Newline.spelling is None
