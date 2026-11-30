import pytest

from clef.grammar.grammar import END, Grammar, Production, augmented_grammar
from clef.grammar.lr import LR1Item, State, canonical_collection, closure, goto


def make(*rules: str) -> Grammar:
    """ "E -> E + T" 꼴의 문자열로 문법을 만든다. 첫 생산의 head가 시작 기호이다."""
    productions: list[Production] = []
    for rule in rules:
        head, body = rule.split("->")
        productions.append(Production(head.strip(), tuple(body.split())))
    return augmented_grammar(productions[0].head, tuple(productions))


EXPRESSION = make("E -> E + T", "E -> T", "T -> id")


def show(grammar: Grammar, state: State) -> set[str]:
    return {item.describe(grammar) for item in state}


def start(grammar: Grammar) -> State:
    return closure(grammar, frozenset({LR1Item(0, 0, END)}))


def test_closure_of_start_item() -> None:
    assert show(EXPRESSION, start(EXPRESSION)) == {
        "[S' -> • E, $]",
        "[E -> • E + T, $]",
        "[E -> • E + T, +]",
        "[E -> • T, $]",
        "[E -> • T, +]",
        "[T -> • id, $]",
        "[T -> • id, +]",
    }


def test_goto_moves_the_dot() -> None:
    assert show(EXPRESSION, goto(EXPRESSION, start(EXPRESSION), "E")) == {
        "[S' -> E •, $]",
        "[E -> E • + T, $]",
        "[E -> E • + T, +]",
    }
    assert goto(EXPRESSION, start(EXPRESSION), "+") == frozenset()


def test_epsilon_production() -> None:
    grammar = make("S -> A b", "A -> a", "A ->")
    assert "[A -> •, b]" in show(grammar, start(grammar))


# lookahead는 뒤에 오는 기호열의 FIRST이고, 그 기호열이 비면 원래 lookahead이다.
def test_lookahead_comes_from_what_follows() -> None:
    grammar = make("S -> A B c", "A -> a", "B -> b", "B ->")
    assert {i for i in show(grammar, start(grammar)) if i.startswith("[A")} == {
        "[A -> • a, b]",
        "[A -> • a, c]",
    }


@pytest.mark.parametrize(
    ("grammar", "count"),
    [
        (EXPRESSION, 6),
        (make("E -> E + T", "E -> T", "T -> T * F", "T -> F", "F -> ( E )", "F -> id"), 22),
        (make("S -> L = R", "S -> R", "L -> * R", "L -> id", "R -> L"), 14),
    ],
)
def test_canonical_collection(grammar: Grammar, count: int) -> None:
    states, transitions = canonical_collection(grammar)
    assert len(states) == len(transitions) == count
    assert len(set(states)) == count
    assert states[0] == start(grammar)
    for number, row in enumerate(transitions):
        assert list(row) == sorted(row)
        for symbol, target in row.items():
            assert states[target] == goto(grammar, states[number], symbol)
