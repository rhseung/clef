from fractions import Fraction

import pytest

from clef.grammar.grammar import Production
from clef.lexer.token import IntToken, NoteToken, Token
from clef.parser import rules
from clef.parser.rules import NT, ParseContext, T, rule


@pytest.fixture(autouse=True)
def productions(monkeypatch: pytest.MonkeyPatch) -> list[Production]:
    registered: list[Production] = []
    monkeypatch.setattr(rules, "PRODUCTIONS", registered)
    return registered


def test_optional_symbols_expand_and_missing_values_are_none(
    productions: list[Production],
) -> None:
    seen: list[tuple[object, ...]] = []

    @rule(t"{NT.Atom} -> {T.Note} {NT.Length}? ~?")
    def note(token: NoteToken, length: Fraction | None, tie: Token | None) -> None:
        seen.append((token, length, tie))

    bodies = {p.body for p in productions}
    assert bodies == {("NOTE",), ("NOTE", "~"), ("NOTE", "Length"), ("NOTE", "Length", "~")}
    for production in productions:
        assert production.action is not None
        production.action(*production.body)
    expected = {
        ("NOTE", None, None),
        ("NOTE", None, "~"),
        ("NOTE", "Length", None),
        ("NOTE", "Length", "~"),
    }
    assert set(seen) == expected


def test_context_comes_before_the_filled_values(productions: list[Production]) -> None:
    seen: list[tuple[object, ...]] = []

    @rule(t"{NT.Atom} -> _ {NT.Length}?")
    def rest(context: ParseContext, token: Token, length: Fraction | None) -> None:
        seen.append((context, token, length))

    short = next(p for p in productions if p.body == ("_",))
    assert short.wants_context
    assert short.action is not None
    short.action("context", "_")
    assert seen == [("context", "_", None)]


def test_wrong_terminal_type_is_rejected() -> None:
    def bad(_keyword: Token, bpm: NoteToken) -> None: ...

    with pytest.raises(TypeError, match="'bpm' for 'INT' should be IntToken"):
        rule(t"{NT.Header} -> tempo {T.Integer}")(bad)


def test_supertype_of_the_terminal_is_accepted(productions: list[Production]) -> None:
    def ok(_keyword: object, _bpm: Token) -> None: ...

    rule(t"{NT.Header} -> tempo {T.Integer}")(ok)
    assert len(productions) == 1


def test_optional_symbol_needs_none_in_the_hint() -> None:
    def bad(token: IntToken, tie: Token) -> None: ...

    with pytest.raises(TypeError, match="'tie' for '~' should allow None"):
        rule(t"{NT.Atom} -> {T.Integer} ~?")(bad)


def test_missing_hint_and_wrong_count_are_rejected() -> None:
    def untyped(token) -> None: ...  # pyrefly: ignore

    def short(token: Token) -> None: ...

    with pytest.raises(TypeError, match=r"'token' for 'INT' should be IntToken"):
        rule(t"{NT.Atom} -> {T.Integer}")(untyped)
    with pytest.raises(TypeError, match="2 parameters expected"):
        rule(t"{NT.Atom} -> {T.Integer} ~")(short)


def test_unknown_literal_and_missing_arrow_are_rejected() -> None:
    with pytest.raises(ValueError, match="unknown token 'trak'"):
        rule(t"{NT.Statement} -> trak {T.Identifier}")
    with pytest.raises(ValueError, match=r"expected 'Symbol -> \.\.\.'"):
        rule(t"{NT.Statement} {T.Identifier}")
