from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from clef.common.span import Span
from clef.lexer.rules import ErrorRule, SkipRule, TokenRule, lex_rules
from clef.lexer.scanner import Lexeme, compile_rules, scan
from clef.lexer.token import IntervalToken, IntervalUnit, IntToken, NoteToken, PitchClassToken
from clef.music.pitch import Accidental, Letter

RULES = lex_rules()
DFA = compile_rules(RULES)
EXAMPLES = Path(__file__).parents[2] / "examples"


def lex(text: str) -> list[Lexeme]:
    return list(scan(DFA, RULES, text))


def label(lexeme: Lexeme) -> str:
    match lexeme.rule:
        case TokenRule(token=token):
            return token.kind
        case ErrorRule(code=code):
            return code.name
        case SkipRule():
            return "skip"
        case None:
            return "unknown"


def labels(text: str) -> list[tuple[str, str]]:
    return [(label(x), x.text) for x in lex(text) if label(x) != "skip"]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("C4", "NOTE"),
        ("C#4", "NOTE"),
        ("Bb3", "NOTE"),
        ("C", "PITCHCLASS"),
        ("Cb", "PITCHCLASS"),
        ("2d", "INTERVAL"),
        ("3st", "INTERVAL"),
        ("480", "INT"),
        ("c4", "IDENT"),
        ("bass_line", "IDENT"),
        ("timer", "IDENT"),
        ("time", "KW_TIME"),
        ("Note", "KW_NOTE"),
        ("Int", "KW_INT"),
        ("Interval", "KW_INTERVAL"),
        ("_", "REST"),
        ("\n", "NEWLINE"),
        ("C10", "E002"),
        ("C4x", "E002"),
        ("Cx", "E002"),
        ("Foo", "E002"),
        ("2x", "E003"),
        ("2dx", "E003"),
        ("2std", "E003"),
        ("Hello", "E001"),
        ("Notes", "E001"),
        ("_a", "E001"),
        ("?", "unknown"),
        ("#", "unknown"),
        ("한", "unknown"),
    ],
)
def test_longest_match_and_priority(text: str, expected: str) -> None:
    assert labels(text) == [(expected, text)]


def test_every_punctuation() -> None:
    kinds = [kind for kind, _ in labels("= + - * & : / ( ) [ ] , | ~")]
    assert kinds == [
        "EQ",
        "PLUS",
        "MINUS",
        "STAR",
        "AMP",
        "COLON",
        "SLASH",
        "LPAREN",
        "RPAREN",
        "LBRACKET",
        "RBRACKET",
        "COMMA",
        "BAR",
        "TIE",
    ]


def test_spec_line() -> None:
    assert labels("m1 = C#4 c4 E4:2~ |") == [
        ("IDENT", "m1"),
        ("EQ", "="),
        ("NOTE", "C#4"),
        ("IDENT", "c4"),
        ("NOTE", "E4"),
        ("COLON", ":"),
        ("INT", "2"),
        ("TIE", "~"),
        ("BAR", "|"),
    ]


def test_comment_and_spaces_are_skipped_but_reported() -> None:
    lexemes = lex("C4 \t// 한글 😀 ?\r\nD4")
    assert [label(x) for x in lexemes] == ["NOTE", "skip", "skip", "NEWLINE", "NOTE"]
    assert lexemes[2].text == "// 한글 😀 ?\r"


def test_spans_count_code_points_and_lines() -> None:
    lexemes = lex("a\t😀b\n  C4")
    assert [(x.text, x.span) for x in lexemes if x.text.strip(" \t")] == [
        ("a", Span(1, 1, 2)),
        ("😀", Span(1, 3, 4)),
        ("b", Span(1, 4, 5)),
        ("\n", Span(1, 5, 6)),
        ("C4", Span(2, 3, 5)),
    ]


def test_empty_input() -> None:
    assert lex("") == []


@pytest.mark.parametrize("name", ["canon.clef", "program-p.clef"])
def test_examples_have_no_errors(name: str) -> None:
    lexemes = lex((EXAMPLES / name).read_text(encoding="utf-8"))
    assert all(isinstance(x.rule, SkipRule | TokenRule) for x in lexemes)


@given(st.text())
def test_lexemes_cover_the_input(text: str) -> None:
    lexemes = lex(text)
    assert "".join(x.text for x in lexemes) == text
    assert all(x.text for x in lexemes)


def test_values_from_lexeme() -> None:
    span = Span(1, 1, 2)
    note = NoteToken.from_lexeme("Bb3", span)
    assert isinstance(note, NoteToken)
    assert (note.letter, note.accidental, note.octave) == (Letter.B, Accidental.FLAT, 3)
    natural = NoteToken.from_lexeme("C4", span)
    assert isinstance(natural, NoteToken)
    assert natural.accidental is Accidental.NATURAL
    pitch_class = PitchClassToken.from_lexeme("F#", span)
    assert isinstance(pitch_class, PitchClassToken)
    assert (pitch_class.letter, pitch_class.accidental) == (Letter.F, Accidental.SHARP)
    semitone = IntervalToken.from_lexeme("12st", span)
    assert isinstance(semitone, IntervalToken)
    assert (semitone.size, semitone.unit) == (12, IntervalUnit.SEMITONE)
    zero = IntervalToken.from_lexeme("0d", span)
    assert isinstance(zero, IntervalToken)
    assert (zero.size, zero.unit) == (0, IntervalUnit.DIATONIC)
    number = IntToken.from_lexeme("007", span)
    assert isinstance(number, IntToken)
    assert number.value == 7
