from collections.abc import Mapping
from functools import cache

from clef.grammar.grammar import EMPTY, Grammar


def _first_of_sequence(
    first: Mapping[str, set[str]] | Mapping[str, frozenset[str]], symbols: tuple[str, ...]
) -> set[str]:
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
    first = first_sets(grammar)
    return frozenset(_first_of_sequence(first, symbols))
