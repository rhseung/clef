from itertools import product

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from clef.automata.charset import CharSet
from clef.automata.dfa import Dfa
from clef.automata.nfa import Nfa
from clef.automata.regex import (
    Alt,
    Chars,
    Concat,
    Empty,
    Epsilon,
    Regex,
    Star,
    between,
    literal,
    one_of,
    to_pattern,
)
from clef.automata.subset import eps_closure, subset_construct
from clef.automata.thompson import thompson


def build(*rules: Regex) -> Dfa:
    """규칙을 하나의 NFA에 모아 DFA로 바꾼다. 규칙 번호는 인수 순서이다."""
    nfa = Nfa()
    start = nfa.new_state()
    for number, rule in enumerate(rules):
        fragment_start, fragment_end = thompson(nfa, rule)
        nfa.add_eps(start, fragment_start)
        nfa.accept[fragment_end] = number
    return subset_construct(nfa, start)


def rule_of(dfa: Dfa, text: str) -> int | None:
    state = 0
    for ch in text:
        following = dfa.step(state, ch)
        if following is None:
            return None
        state = following
    return dfa.accept.get(state)


def assert_same_language(regex: Regex, alphabet: str, max_length: int) -> None:
    dfa = build(regex)
    pattern = to_pattern(regex)
    for length in range(max_length + 1):
        for letters in product(alphabet, repeat=length):
            text = "".join(letters)
            assert dfa.accepts(text) == (pattern.fullmatch(text) is not None), (regex, text)


@pytest.mark.parametrize(
    "regex",
    [
        Empty(),
        Epsilon(),
        literal("abc"),
        literal("a") | literal("b"),
        literal("a").star(),
        Epsilon().star().star(),
        literal("a") + (literal("b") | literal("c")).star(),
        one_of("a", "b", "c").star() + literal("a") + one_of("a", "b", "c"),
    ],
)
def test_matches_re(regex: Regex) -> None:
    assert_same_language(regex, "abcd", 5)


regexes = st.recursive(
    st.sampled_from([Empty(), Epsilon(), literal("a"), literal("b"), one_of("b", "c")]),
    lambda inner: st.one_of(
        st.builds(Concat, inner, inner), st.builds(Alt, inner, inner), st.builds(Star, inner)
    ),
    max_leaves=6,
)


@settings(deadline=None)
@given(regexes)
def test_random_regex_matches_re(regex: Regex) -> None:
    assert_same_language(regex, "abc", 4)


# 수업의 (a|b)*abb: 부분집합 구성의 결과는 상태 5개이다(최소화 전).
def test_textbook_state_count() -> None:
    regex = (literal("a") | literal("b")).star() + literal("abb")
    assert len(build(regex).delta) == 5


def test_earlier_rule_wins_for_the_same_text() -> None:
    lower = between("a", "z")
    dfa = build(literal("time"), lower + lower.star())
    assert rule_of(dfa, "time") == 0
    assert rule_of(dfa, "timer") == 1
    assert rule_of(dfa, "tim") == 1
    assert rule_of(dfa, "Time") is None


def test_character_classes_cover_all_of_unicode() -> None:
    comment = literal("//") + Chars(~CharSet.of("\n")).star()
    dfa = build(comment)
    assert dfa.accepts("// 한글 😀 \0 " + chr(0x10FFFF))
    assert not dfa.accepts("// a\nb")
    assert dfa.class_of("a") == dfa.class_of("가")
    assert dfa.class_of("a") != dfa.class_of("\n")


def test_nfa_without_edges() -> None:
    dfa = build(Epsilon())
    assert dfa.accepts("")
    assert not dfa.accepts("a")


def test_eps_closure_handles_cycles() -> None:
    nfa = Nfa()
    first, second, third = nfa.new_state(), nfa.new_state(), nfa.new_state()
    nfa.add_eps(first, second)
    nfa.add_eps(second, first)
    nfa.add_eps(second, third)
    assert eps_closure(nfa, [first]) == {first, second, third}
    assert eps_closure(nfa, [third]) == {third}
