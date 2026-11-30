from abc import ABC, abstractmethod
from dataclasses import dataclass
from functools import cache
from typing import override

from clef.grammar.first import first_of
from clef.grammar.grammar import END, Grammar

DOT = "•"


class LRItem(ABC):
    """LR item

    Example:
        LR0Item, LR1Item, LALRItem
    """

    __slots__ = ()

    @property
    @abstractmethod
    def lr0(self) -> LR0Item:
        """lookahead를 뺀 LR(0) item, core"""

    def next_symbol(self, grammar: Grammar) -> str | None:
        """dot 바로 뒤의 symbol. dot이 끝이면 None

        Example:
            [Postfix -> Postfix • + Atom] -> "+"
        """
        body = grammar.productions[self.lr0.production].body
        return body[self.lr0.dot] if self.lr0.dot < len(body) else None

    def beta(self, grammar: Grammar) -> tuple[str, ...]:
        """[A -> α • B β]의 β

        Example:
            [Postfix -> • Postfix + Atom] -> ("+", "Atom")
        """
        return grammar.productions[self.lr0.production].body[self.lr0.dot + 1 :]

    def describe(self, grammar: Grammar) -> str:
        """공식 표기

        Example:
            LR0Item(1, 2).describe(grammar) = "Postfix -> Postfix + • Atom"
        """
        production = grammar.productions[self.lr0.production]
        body = list(production.body)
        body.insert(self.lr0.dot, DOT)
        return f"{production.head} -> {' '.join(body)}"


@dataclass(frozen=True, slots=True)
class LR0Item(LRItem):
    """LR(0) item

    Example:
        Grammar에서 Postfix -> Postfix + Atom이 1번 production일 때
        LR0Item(production=1, dot=1) = Postfix -> Postfix • + Atom
    """

    production: int
    dot: int

    @property
    @override
    def lr0(self) -> LR0Item:
        """자기 자신"""
        return self


@dataclass(frozen=True, order=True, slots=True)
class LR1Item(LR0Item):
    """LR(1) item

    Example:
        LR1Item(production=1, dot=1, lookahead="$") = [Postfix -> Postfix • + Atom, $]
    """

    lookahead: str

    def advance(self) -> LR1Item:
        """dot을 한 칸 옮긴 item

        Example:
            [E -> • T, $] -> [E -> T •, $]
        """
        return LR1Item(self.production, self.dot + 1, self.lookahead)

    @property
    @override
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
            LR1Item(1, 2, "$").describe(grammar) = "[Postfix -> Postfix + • Atom, $]"
        """
        return f"[{self.lr0.describe(grammar)}, {self.lookahead}]"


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
        symbol = item.next_symbol(grammar)
        if symbol is None:
            continue

        lookaheads = first_of(grammar, (*item.beta(grammar), item.lookahead))
        for index in grammar.of(symbol):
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
    kernel = frozenset(item.advance() for item in state if item.next_symbol(grammar) == symbol)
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
        symbols = {s for item in state if (s := item.next_symbol(grammar)) is not None}
        row: dict[str, int] = {}

        for symbol in sorted(symbols):
            target = goto(grammar, state, symbol)
            if target not in numbers:
                numbers[target] = len(states)
                states.append(target)

            row[symbol] = numbers[target]
        transitions.append(row)

    return states, transitions
