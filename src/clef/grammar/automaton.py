import re
from abc import ABC, abstractmethod
from collections.abc import Iterable
from dataclasses import dataclass
from functools import cached_property

from tabulate import tabulate

from clef.grammar.grammar import END, Grammar
from clef.grammar.lr import LRItem


@dataclass(frozen=True, slots=True)
class Shift:
    """shift하고 state로 가는 action

    Example:
        str(Shift(3)) = "s3"
    """

    state: int

    def __str__(self) -> str:
        """교재 표기"""
        return f"s{self.state}"


@dataclass(frozen=True, slots=True)
class Reduce:
    """production으로 reduce하는 action

    Example:
        str(Reduce(2)) = "r2"
    """

    production: int

    def __str__(self) -> str:
        """교재 표기"""
        return f"r{self.production}"


@dataclass(frozen=True, slots=True)
class Accept:
    """accept action

    Example:
        str(Accept()) = "acc"
    """

    def __str__(self) -> str:
        """교재 표기"""
        return "acc"


type Action = Shift | Reduce | Accept


def _label(text: str) -> str:
    """Mermaid label. "+" 같은 글자를 markdown으로 읽지 않게 entity로 바꿈"""
    return "".join(c if c.isalnum() or c == " " else f"#{ord(c)};" for c in text)


@dataclass(frozen=True, slots=True)
class Conflict:
    """한 칸에 action이 둘인 경우

    Example:
        str(Conflict(4, "+", Shift(5), Reduce(1))) = "state 4, +: s5 / r1"
    """

    state: int
    terminal: str
    first: Action
    second: Action

    def __str__(self) -> str:
        """state, terminal, 부딪힌 두 action"""
        return f"state {self.state}, {self.terminal}: {self.first} / {self.second}"


@dataclass(frozen=True, slots=True)
class Table:
    """parsing table. index는 state 번호

    Example:
        actions[0]["id"] = Shift(3), gotos[0]["E"] = 1
    """

    actions: list[dict[str, Action]]
    gotos: list[dict[str, int]]
    conflicts: list[Conflict]

    def __str__(self) -> str:
        """교재의 ACTION/GOTO table. conflict 칸은 s5/r1처럼 모두 적고 아래에도 나열

        Example:
                     --- ACTION ---  - GOTO -
            state    +    id    $    E    T
                0         s3         1    2
        """
        terminals = [*sorted({t for row in self.actions for t in row} - {END}), END]
        nonterminals = sorted({n for row in self.gotos for n in row})
        cells = [{t: str(action) for t, action in row.items()} for row in self.actions]
        for conflict in self.conflicts:
            cells[conflict.state][conflict.terminal] += f"/{conflict.second}"

        rows = [
            [
                str(state),
                *(actions.get(t, "") for t in terminals),
                *(str(gotos.get(n, "")) for n in nonterminals),
            ]
            for state, (actions, gotos) in enumerate(zip(cells, self.gotos, strict=True))
        ]
        text = tabulate(
            rows,
            headers=["state", *terminals, *nonterminals],
            disable_numparse=True,
        )

        # tabulate에는 header를 묶는 기능이 없어서, 구분선(---)의 열 위치로 윗줄을 만든다
        columns = [match.span() for match in re.finditer("-+", text.splitlines()[1])]
        action_start, action_end = columns[1][0], columns[len(terminals)][1]
        goto_start, goto_end = columns[len(terminals) + 1][0], columns[-1][1]
        groups = (
            " " * action_start
            + " ACTION ".center(action_end - action_start, "-")
            + " " * (goto_start - action_end)
            + " GOTO ".center(goto_end - goto_start, "-")
        )
        return "\n".join([groups, text, *map(str, self.conflicts)])


@dataclass(frozen=True)
class LRAutomaton[I: LRItem](ABC):
    """LR 계열 automaton

    Example:
        LALR.of(grammar).table
    """

    grammar: Grammar
    states: list[frozenset[I]]
    transitions: list[dict[str, int]]

    @abstractmethod
    def reductions(self, item: I) -> Iterable[str]:
        """완성된 item을 reduce할 terminal들"""

    @cached_property
    def table(self) -> Table:
        """transition에서 shift와 goto, 완성된 item에서 reduce와 accept

        Example:
            LALR.of(E -> E + E | id).table.conflicts에 shift/reduce conflict
        """
        actions: list[dict[str, Action]] = [{} for _ in self.states]
        gotos: list[dict[str, int]] = [{} for _ in self.states]
        conflicts: list[Conflict] = []

        def put(state: int, terminal: str, action: Action) -> None:
            """칸 채우기. 이미 다른 action이 있으면 conflict로 기록"""
            existing = actions[state].setdefault(terminal, action)
            if existing != action:
                conflicts.append(Conflict(state, terminal, existing, action))

        nonterminals = self.grammar.nonterminals
        for state, row in enumerate(self.transitions):
            for symbol, target in row.items():
                if symbol in nonterminals:
                    gotos[state][symbol] = target
                else:
                    put(state, symbol, Shift(target))

        for state, items in enumerate(self.states):
            for item in sorted(items, key=lambda item: (item.lr0.production, item.lr0.dot)):
                if item.next_symbol(self.grammar) is not None:
                    continue
                production = item.lr0.production
                action = Accept() if production == 0 else Reduce(production)
                for terminal in sorted(self.reductions(item)):
                    put(state, terminal, action)

        return Table(actions, gotos, conflicts)

    def describe_state(self, state: int) -> list[str]:
        """state의 item들. production, dot 순"""
        items = sorted(self.states[state], key=lambda item: (item.lr0.production, item.lr0.dot))
        return [item.describe(self.grammar) for item in items]

    def mermaid(self) -> str:
        """item이 든 상자로 그리는 Mermaid flowchart

        Example:
            flowchart LR
                s0["state 0<br/>..."]
                s0 -- "E" --> s1
        """
        nodes = (
            f'    s{n}["{"<br/>".join(map(_label, [f"state {n}", *self.describe_state(n)]))}"]'
            for n in range(len(self.states))
        )
        edges = (
            f'    s{state} -- "{_label(symbol)}" --> s{target}'
            for state, row in enumerate(self.transitions)
            for symbol, target in row.items()
        )
        return "\n".join(["flowchart LR", *nodes, *edges])
