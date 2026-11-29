from clef.automata.charset import CharSet
from clef.automata.regex import Chars, Empty, Regex, between, literal, one_of, to_pattern


def accepts(regex: Regex, *inputs: str) -> list[bool]:
    return [to_pattern(regex).fullmatch(s) is not None for s in inputs]


def test_literal() -> None:
    assert accepts(literal("def"), "def", "de", "deff", "") == [True, False, False, False]
    assert accepts(literal(""), "", "a") == [True, False]


def test_empty_language() -> None:
    assert accepts(Empty(), "", "a") == [False, False]
    assert accepts(Chars(CharSet()), "", "a") == [False, False]


def test_star_plus_optional() -> None:
    a = literal("a")
    assert accepts(a.star(), "", "a", "aaa", "b") == [True, True, True, False]
    assert accepts(a.plus(), "", "a", "aaa") == [False, True, True]
    assert accepts(a.optional(), "", "a", "aa") == [True, True, False]


def test_note() -> None:
    note = between("A", "G") + one_of("#", "b").optional() + between("0", "9")
    assert accepts(note, "C4", "C#4", "Bb3", "H4", "C##4") == [True, True, True, False, False]


def test_special_characters_and_complement() -> None:
    special = one_of("]", "\\", "^", "-", "[")
    assert accepts(special, "]", "\\", "^", "-", "[", "a") == [True] * 5 + [False]
    comment = literal("//") + Chars(~CharSet.of("\n")).star()
    assert accepts(comment, "// hi 😀", "//", "// a\nb") == [True, True, False]
