from collections.abc import Mapping
from functools import cache

from clef.grammar.grammar import EMPTY, Grammar


def _first_of_sequence(
    first: Mapping[str, set[str]] | Mapping[str, frozenset[str]], symbols: tuple[str, ...]
) -> set[str]:
    """교재의 FIRST(X1 X2 ... Xn). nonterminal 하나의 FIRST는 first에서 읽음

    Example:
        주어진 FIRST(E') = {+, ε}, FIRST(T) = {id} 일 때
        FIRST(T E') = FIRST(T) = {id}
        FIRST(E' $) = (FIRST(E') - {ε}) union FIRST($) = {+, $}
        FIRST(E' E') = {+, ε}
    """
    result = set[str]()

    for symbol in symbols:
        if symbol not in first:
            result.add(symbol)
            return result

        result |= first[symbol] - {EMPTY}
        if EMPTY not in first[symbol]:
            return result

    result.add(EMPTY)
    return result


@cache
def first_sets(grammar: Grammar) -> dict[str, frozenset[str]]:
    """nonterminal마다의 FIRST

    Example:
        first_sets(E -> T, T -> ( E ) | id) = {"E": {"(", "id"}, ...}
    """
    first = {name: set[str]() for name in grammar.nonterminals}
    changed = True

    while changed:
        changed = False
        for production in grammar.productions:
            found = _first_of_sequence(first, production.body)
            if not found.issubset(first[production.head]):
                first[production.head] |= found
                changed = True

    return {name: frozenset(symbols) for name, symbols in first.items()}


def first_of(grammar: Grammar, symbols: tuple[str, ...]) -> frozenset[str]:
    """symbol sequence의 FIRST. closure의 lookahead 계산용

    Example:
        first_of(E' -> + T E' | ε, E' $) = {"+", "$"}
    """
    first = first_sets(grammar)
    return frozenset(_first_of_sequence(first, symbols))
