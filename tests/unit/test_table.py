import pytest

from clef.grammar.grammar import END, Grammar, Production, augmented_grammar
from clef.grammar.lr import LR0Item, LR1Item
from clef.grammar.table import Accept, Reduce, Shift, Table, lalr_table


def make(*rules: str) -> Grammar:
    productions: list[Production] = []
    for rule in rules:
        head, body = rule.split("->")
        productions.append(Production(head.strip(), tuple(body.split())))
    return augmented_grammar(productions[0].head, tuple(productions))


ETF = make("E -> E + T", "E -> T", "T -> T * F", "T -> F", "F -> ( E )", "F -> id")


def accepts(grammar: Grammar, table: Table, text: str) -> bool:
    """표를 shift-reduce로 직접 돌린다."""
    tokens = [*text.split(), END]
    states, index = [0], 0
    while True:
        match table.actions[states[-1]].get(tokens[index]):
            case Shift(state=state):
                states.append(state)
                index += 1
            case Reduce(production=number):
                production = grammar.productions[number]
                del states[len(states) - len(production.body) :]
                states.append(table.gotos[states[-1]][production.head])
            case Accept():
                return True
            case None:
                return False


def test_lr0_part_drops_the_lookahead() -> None:
    assert LR1Item(1, 2, "$").lr0 == LR1Item(1, 2, "+").lr0 == LR0Item(1, 2)


# PLAN 7단계의 표: LALR 상태 수와 충돌 수
@pytest.mark.parametrize(
    ("grammar", "states", "conflicts"),
    [
        (make("E -> E + T", "E -> T", "T -> id"), 6, 0),
        (ETF, 12, 0),
        (make("S -> L = R", "S -> R", "L -> * R", "L -> id", "R -> L"), 10, 0),
        (
            make("S -> a E a", "S -> b E b", "S -> a F b", "S -> b F a", "E -> e", "F -> e"),
            13,
            2,
        ),
    ],
)
def test_state_and_conflict_counts(grammar: Grammar, states: int, conflicts: int) -> None:
    table = lalr_table(grammar)
    assert len(table.actions) == len(table.gotos) == states
    assert len(table.conflicts) == conflicts


def test_ambiguous_grammar_reports_shift_reduce() -> None:
    conflicts = lalr_table(make("E -> E + E", "E -> id")).conflicts
    assert {c.terminal for c in conflicts} == {"+"}
    assert any({type(c.first), type(c.second)} == {Shift, Reduce} for c in conflicts)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("id", True),
        ("id + id * id", True),
        ("( id + id ) * id", True),
        ("", False),
        ("id +", False),
        ("( id", False),
        ("id id", False),
    ],
)
def test_table_drives_a_parser(text: str, expected: bool) -> None:
    assert accepts(ETF, lalr_table(ETF), text) is expected


def test_epsilon_production() -> None:
    grammar = make("S -> A b", "A -> a", "A ->")
    table = lalr_table(grammar)
    assert not table.conflicts
    assert accepts(grammar, table, "b")
    assert accepts(grammar, table, "a b")
    assert not accepts(grammar, table, "a")
