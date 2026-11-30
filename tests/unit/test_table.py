import pytest

from clef.grammar.automaton import Accept, Reduce, Shift, Table
from clef.grammar.grammar import END, Grammar, Production, augmented_grammar
from clef.grammar.lalr import LALR, LALRItem
from clef.grammar.lr import LR0Item, LR1Item


def make(*rules: str) -> Grammar:
    productions: list[Production] = []
    for rule in rules:
        head, body = rule.split("->")
        productions.append(Production(head.strip(), tuple(body.split())))
    return augmented_grammar(productions[0].head, tuple(productions))


ETF = make("E -> E + T", "E -> T", "T -> T * F", "T -> F", "F -> ( E )", "F -> id")


def lalr_table(grammar: Grammar) -> Table:
    return LALR.of(grammar).table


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


SMALL = make("E -> E + T", "E -> T", "T -> id")


def test_table_str_uses_textbook_notation() -> None:
    lines = str(lalr_table(SMALL)).splitlines()
    assert lines[1].split() == ["state", "+", "id", "$", "E", "T"]
    assert lines[3].split() == ["0", "s3", "1", "2"]
    assert "acc" in str(lalr_table(SMALL))


def test_table_str_groups_action_and_goto_columns() -> None:
    top, header, rule = str(lalr_table(SMALL)).splitlines()[:3]
    assert top.index("ACTION") > header.index("state") + len("state")
    assert top.index("ACTION") < header.index("E")
    assert top.index("GOTO") >= header.index("E") - 1
    assert len(top) == len(rule)


def test_table_str_lists_conflicts() -> None:
    table = lalr_table(make("E -> E + E", "E -> id"))
    assert any(line.startswith("state ") and "+: " in line for line in str(table).splitlines()[3:])


def test_table_str_shows_every_action_in_a_conflict_cell() -> None:
    table = lalr_table(make("E -> E + E", "E -> id"))
    (conflict,) = table.conflicts
    cell = f"{conflict.first}/{conflict.second}"
    lines = str(table).splitlines()
    row = next(line for line in lines[3:] if line.split()[0] == str(conflict.state))
    assert cell in row.split()
    assert lines[-1] == str(conflict)


def test_merged_transitions_match_the_table() -> None:
    automaton = LALR.of(make("S -> C C", "C -> c C", "C -> d"))
    assert len(automaton.states) == 7  # 용책: canonical LR(1) 10개 -> LALR 7개
    assert len(automaton.transitions) == 7
    productions = automaton.grammar.productions
    for state, row in enumerate(automaton.transitions):
        for symbol, target in row.items():
            moved = {
                (i.lr0.production, i.lr0.dot + 1)
                for i in automaton.states[state]
                if productions[i.lr0.production].body[i.lr0.dot : i.lr0.dot + 1] == (symbol,)
            }
            assert moved <= {(i.lr0.production, i.lr0.dot) for i in automaton.states[target]}


def test_mermaid_has_a_box_per_state_and_every_transition() -> None:
    automaton = LALR.of(SMALL)
    lines = automaton.mermaid().splitlines()
    edges = sum(len(row) for row in automaton.transitions)
    assert lines[0] == "flowchart LR"
    assert len(lines) == 1 + len(automaton.states) + edges
    assert lines[1].startswith('    s0["state 0<br/>')
    assert '    s0 -- "E" --> s1' in lines


def test_mermaid_escapes_punctuation_in_labels() -> None:
    assert '-- "#43;" -->' in LALR.of(SMALL).mermaid()


def test_describe_state_lists_items_in_production_order() -> None:
    assert LALR.of(SMALL).describe_state(0) == [
        "[S' -> • E, $]",
        "[E -> • E + T, $/+]",
        "[E -> • T, $/+]",
        "[T -> • id, $/+]",
    ]


def test_lalr_item_groups_lookaheads() -> None:
    grammar = make("S -> C C", "C -> c C", "C -> d")
    automaton = LALR.of(grammar)
    assert {i.describe(grammar) for i in automaton.states[4]} == {"[C -> d •, $/c/d]"}
    for state in automaton.states:
        assert len({item.lr0 for item in state}) == len(state)


@pytest.mark.parametrize("items", [set[LR1Item](), {LR1Item(1, 0, "$"), LR1Item(1, 1, "$")}])
def test_lalr_item_needs_one_shared_lr0_item(items: set[LR1Item]) -> None:
    with pytest.raises(ValueError, match="same core"):
        LALRItem(frozenset(items))


def test_group_collects_lookaheads_per_core() -> None:
    items = {LR1Item(2, 1, "c"), LR1Item(1, 0, "$"), LR1Item(2, 1, "$"), LR1Item(2, 0, "c")}
    grouped = {(i.lr0.production, i.lr0.dot): i.lookaheads for i in LALRItem.group(items)}
    assert grouped == {(1, 0): {"$"}, (2, 0): {"c"}, (2, 1): {"$", "c"}}
    assert LALRItem.group(set[LR1Item]()) == frozenset()
