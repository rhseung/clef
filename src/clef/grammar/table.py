from dataclasses import dataclass

from clef.grammar.grammar import Grammar
from clef.grammar.lr import LR0Item, LR1Item, canonical_collection


@dataclass(frozen=True, slots=True)
class Shift:
    """shift하고 state로 가는 action

    Example:
        Shift(3)
    """

    state: int


@dataclass(frozen=True, slots=True)
class Reduce:
    """production으로 reduce하는 action

    Example:
        Reduce(2)
    """

    production: int


@dataclass(frozen=True, slots=True)
class Accept:
    """accept action"""


type Action = Shift | Reduce | Accept


@dataclass(frozen=True, slots=True)
class Conflict:
    """한 칸에 action이 둘인 경우 발생하는 에러

    Example:
        Conflict(4, "+", Shift(5), Reduce(1))  # shift/reduce
    """

    state: int
    terminal: str
    first: Action
    second: Action


@dataclass(frozen=True, slots=True)
class Table:
    """LALR parsing table. index는 state 번호

    Example:
        actions[0]["id"] = Shift(3), gotos[0]["E"] = 1
    """

    actions: list[dict[str, Action]]
    gotos: list[dict[str, int]]
    conflicts: list[Conflict]


def lalr_table(grammar: Grammar) -> Table:
    """canonical collection에서 LALR(1) table 생성. conflict는 모아서 돌려줌

    Example:
        lalr_table(E -> E + E | id).conflicts에 shift/reduce conflict
    """
    states, transitions = canonical_collection(grammar)

    # LALR이므로 LR(0) item이 같은 LR(1) state를 하나로 합침
    numbers: dict[frozenset[LR0Item], int] = {}
    merged: list[set[LR1Item]] = []
    renumber: list[int] = []  # LR(1) state 번호 -> LALR state 번호
    for state in states:
        number = numbers.setdefault(frozenset(item.lr0 for item in state), len(numbers))
        if number == len(merged):
            merged.append(set())
        merged[number] |= state
        renumber.append(number)

    actions: list[dict[str, Action]] = [{} for _ in merged]
    gotos: list[dict[str, int]] = [{} for _ in merged]
    conflicts: list[Conflict] = []

    def put(state: int, terminal: str, action: Action) -> None:
        """칸 채우기. 이미 다른 action이 있으면 conflict로 기록"""
        existing = actions[state].setdefault(terminal, action)
        if existing != action:
            conflicts.append(Conflict(state, terminal, existing, action))

    nonterminals = grammar.nonterminals
    for old, row in enumerate(transitions):
        state = renumber[old]
        for symbol, target in row.items():
            if symbol in nonterminals:
                gotos[state][symbol] = renumber[target]
            else:
                put(state, symbol, Shift(renumber[target]))

    for state, items in enumerate(merged):
        for item in sorted(items):
            if item.dot < len(grammar.productions[item.production].body):
                continue
            action = Accept() if item.production == 0 else Reduce(item.production)
            put(state, item.lookahead, action)

    return Table(actions, gotos, conflicts)
