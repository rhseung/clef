from dataclasses import dataclass
from functools import cache
from typing import override

from clef.grammar.first import first_of
from clef.grammar.grammar import END, Grammar

DOT = "•"


@dataclass(frozen=True, slots=True)
class LR0Item:
    """LR(0) item

    Example:
        Grammar에서 Post -> Post + Atom이 1번 production일 때
        LR0Item(production=1, dot=1) = Post -> Post • + Atom
    """

    production: int
    dot: int

    def describe(self, grammar: Grammar) -> str:
        """공식 표기

        Example:
            LR0Item(1, 2).describe(grammar) = "Post -> Post + • Atom"
        """
        production = grammar.productions[self.production]
        body = list(production.body)
        body.insert(self.dot, DOT)
        return f"{production.head} -> {' '.join(body)}"


@dataclass(frozen=True, order=True, slots=True)
class LR1Item(LR0Item):
    """LR(1) item

    Example:
        LR1Item(production=1, dot=1, lookahead="$") = [Post -> Post • + Atom, $]
    """

    lookahead: str

    @property
    def lr0(self) -> LR0Item:
        """lookahead를 뺀 LR(0) item, core.

        Example:
            LR1Item(1, 2, "$").lr0 = LR0Item(1, 2)
        """
        return LR0Item(self.production, self.dot)

    @override
    def describe(self, grammar: Grammar) -> str:
        """공식 표기

        Example:
            LR1Item(1, 2, "$").describe(grammar) = "[Post -> Post + • Atom, $]"
        """
        # slots dataclass는 클래스를 새로 만들어서 인자 없는 super()를 쓸 수 없다.
        return f"[{LR0Item.describe(self, grammar)}, {self.lookahead}]"


type State = frozenset[LR1Item]


@cache
def closure(grammar: Grammar, kernel: State) -> State:
    """LR(1) CLOSURE 연산. dot 뒤 nonterminal의 production rule들을 더해 집합을 완성

    Example:
        E -> T, T -> id 일 때
        CLOSURE([S' -> • E, $]) = {[S' -> • E, $], [E -> • T, $], [T -> • id, $]}
    """
    items = set(kernel)
    pending = list(kernel)

    while pending:
        item = pending.pop()
        body = grammar.productions[item.production].body
        if item.dot >= len(body):
            continue

        lookaheads = first_of(grammar, (*body[item.dot + 1 :], item.lookahead))
        for index in grammar.of(body[item.dot]):
            for lookahead in lookaheads:
                new_item = LR1Item(index, 0, lookahead)
                if new_item not in items:
                    items.add(new_item)
                    pending.append(new_item)

    return frozenset(items)


@cache
def goto(grammar: Grammar, state: State, symbol: str) -> State:
    """LR(1) GOTO 연산

    Example:
        GOTO({[E -> • T, $]}, T) = {[E -> T •, $]}
    """
    kernel = frozenset(
        LR1Item(item.production, item.dot + 1, item.lookahead)
        for item in state
        if grammar.productions[item.production].body[item.dot : item.dot + 1] == (symbol,)
    )
    return closure(grammar, kernel)


def canonical_collection(grammar: Grammar) -> tuple[list[State], list[dict[str, int]]]:
    """LR(1) canonical collection. state 목록과 state별 transition

    Example:
        canonical_collection(E -> E + T | T, T -> id) = (states, transitions)
        len(states) = 6
        transitions[0] = {"E": 1, "T": 2, "id": 3}
    """
    start = closure(grammar, frozenset({LR1Item(0, 0, END)}))
    numbers = {start: 0}
    states = [start]
    transitions: list[dict[str, int]] = []

    for state in states:
        symbols = {
            grammar.productions[item.production].body[item.dot]
            for item in state
            if item.dot < len(grammar.productions[item.production].body)
        }
        row: dict[str, int] = {}

        for symbol in sorted(symbols):
            target = goto(grammar, state, symbol)
            if target not in numbers:
                numbers[target] = len(states)
                states.append(target)

            row[symbol] = numbers[target]
        transitions.append(row)

    return states, transitions
