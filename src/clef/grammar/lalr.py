from collections.abc import Iterable
from dataclasses import dataclass
from itertools import groupby
from typing import override

from clef.grammar.automaton import LRAutomaton
from clef.grammar.grammar import Grammar
from clef.grammar.lr import LR0Item, LR1Item, LRItem, canonical_collection


@dataclass(frozen=True, slots=True)
class LALRItem(LRItem):
    """core가 같은 LR(1) item 묶음

    Example:
        [C -> d •, $/c/d]
    """

    items: frozenset[LR1Item]

    def __post_init__(self) -> None:
        """core가 하나인지 확인"""
        if len({item.lr0 for item in self.items}) != 1:
            raise ValueError("items must have the same core")

    @classmethod
    def group(cls, items: Iterable[LR1Item]) -> frozenset[LALRItem]:
        """core가 같은 것끼리 묶기

        Example:
            [C -> d •, c], [C -> d •, $] -> {[C -> d •, $/c]}
        """
        # LR1Item은 (production, dot, lookahead) 순이라 정렬하면 core가 같은 것이 붙는다.
        groups = groupby(sorted(items), key=lambda item: item.lr0)
        return frozenset(cls(frozenset(group)) for _, group in groups)

    @staticmethod
    def core_of(state: Iterable[LR1Item]) -> frozenset[LR0Item]:
        """state의 core

        Example:
            {[C -> d •, c], [C -> d •, d]} -> {C -> d •}
        """
        return frozenset(item.lr0 for item in state)

    @property
    @override
    def lr0(self) -> LR0Item:
        """공통 LR(0) item, core"""
        return next(iter(self.items)).lr0

    @property
    def lookaheads(self) -> frozenset[str]:
        """모든 lookahead

        Example:
            {"$", "c", "d"}
        """
        return frozenset(item.lookahead for item in self.items)

    @override
    def describe(self, grammar: Grammar) -> str:
        """lookahead를 /로 묶은 교재 표기

        Example:
            [C -> d •, $/c/d]
        """
        return f"[{self.lr0.describe(grammar)}, {'/'.join(sorted(self.lookaheads))}]"


@dataclass(frozen=True)
class LALR(LRAutomaton[LALRItem]):
    """LALR(1) automaton. core가 같은 LR(1) state를 합침

    Example:
        LALR.of(E -> E + T | T, T -> id).table
    """

    @classmethod
    def of(cls, grammar: Grammar) -> LALR:
        """canonical collection을 병합해 생성

        Example:
            LR(1) {[C -> d •, c]}, {[C -> d •, $]} -> LALR {[C -> d •, $/c]}
        """
        states, transitions = canonical_collection(grammar)

        # core가 같은 LR(1) state에 같은 번호를 줌
        cores = [LALRItem.core_of(state) for state in states]
        numbers = {core: number for number, core in enumerate(dict.fromkeys(cores))}
        renumber = [numbers[core] for core in cores]  # LR(1) state 번호 -> LALR state 번호

        merged = [set[LR1Item]() for _ in numbers]
        rows = [dict[str, int]() for _ in numbers]
        for number, state, row in zip(renumber, states, transitions, strict=True):
            merged[number] |= state
            rows[number] |= {symbol: renumber[target] for symbol, target in row.items()}

        return cls(grammar, [LALRItem.group(items) for items in merged], rows)

    @override
    def reductions(self, item: LALRItem) -> Iterable[str]:
        """item의 lookahead 전부"""
        return item.lookaheads
