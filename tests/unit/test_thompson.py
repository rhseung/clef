import re
from itertools import product

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from clef.automata.nfa import Nfa, StateId
from clef.automata.regex import (
    Alt,
    Concat,
    Empty,
    Epsilon,
    Regex,
    Star,
    literal,
    one_of,
    to_pattern,
)
from clef.automata.subset import eps_closure
from clef.automata.thompson import thompson

ALPHABET = "abc"


def accepts(nfa: Nfa, start: StateId, end: StateId, text: str) -> bool:
    states = eps_closure(nfa, [start])
    for ch in text:
        states = eps_closure(nfa, [e.to for s in states for e in nfa.edges[s] if ch in e.on])
    return end in states


def assert_same_language(regex: Regex, max_length: int) -> None:
    nfa = Nfa()
    start, end = thompson(nfa, regex)
    pattern: re.Pattern[str] = to_pattern(regex)
    for length in range(max_length + 1):
        for letters in product(ALPHABET, repeat=length):
            text = "".join(letters)
            expected = pattern.fullmatch(text) is not None
            assert accepts(nfa, start, end, text) == expected, (regex, text)


@pytest.mark.parametrize(
    "regex",
    [
        Empty(),
        Epsilon(),
        literal("a"),
        literal("abc"),
        literal("a") | literal("b"),
        literal("a").star(),
        literal("a").plus(),
        literal("a").optional(),
        Empty().star(),
        Epsilon().star().star(),
        literal("a") + (literal("b") | literal("c")).star(),
        one_of(*ALPHABET).star() + literal("a") + one_of(*ALPHABET),
    ],
)
def test_matches_re(regex: Regex) -> None:
    assert_same_language(regex, 6)


regexes = st.recursive(
    st.sampled_from([Empty(), Epsilon(), literal("a"), literal("b"), one_of("b", "c")]),
    lambda inner: st.one_of(
        st.builds(Concat, inner, inner), st.builds(Alt, inner, inner), st.builds(Star, inner)
    ),
    max_leaves=6,
)


# re가 중첩된 star에서 역추적으로 느려지므로 문자열 길이와 시간 제한을 낮춘다.
@settings(deadline=None)
@given(regexes)
def test_random_regex_matches_re(regex: Regex) -> None:
    assert_same_language(regex, 4)


def test_fragment_has_one_entry_and_one_exit() -> None:
    nfa = Nfa()
    start, end = thompson(nfa, (literal("a") | literal("b")).star())
    assert start != end
    assert not nfa.eps[end]
    assert not nfa.edges[end]
    targets = {t for ts in nfa.eps.values() for t in ts}
    targets |= {e.to for es in nfa.edges.values() for e in es}
    assert start not in targets


def test_states_are_numbered_across_fragments() -> None:
    nfa = Nfa()
    first = thompson(nfa, literal("a"))
    second = thompson(nfa, literal("b"))
    assert len({*first, *second}) == 4
    assert nfa.state_count == 4
    assert set(nfa.eps) == set(nfa.edges) == set(range(4))
