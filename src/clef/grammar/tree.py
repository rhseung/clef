from dataclasses import dataclass
from typing import override

from clef.grammar.grammar import Production
from clef.grammar.lr_driver import Semantics


@dataclass(frozen=True, slots=True)
class Leaf[T]:
    """terminal node

    Example:
        Leaf("id")
    """

    token: T


@dataclass(frozen=True, slots=True)
class Node[T]:
    """nonterminal node. ε production이면 children이 비어 있음

    Example:
        Node("E", [Node("T", ...)], ("T",)) = E -> T
    """

    head: str
    children: list[Tree[T]]
    body: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ErrorNode:
    """error recovery로 버린 자리

    Example:
        St -> ERROR ; 의 ERROR
    """


type Tree[T] = Leaf[T] | Node[T] | ErrorNode


@dataclass(eq=False)
class TreeSemantics[T](Semantics[T, Tree[T]]):
    """parse tree를 만드는 semantic action

    Example:
        TreeSemantics(frozenset({"Lines", "Sequence"}))
    """

    # 평평하게 이어 붙일 left recursion의 nonterminal. 안 그러면 tree 깊이가 항목 수가 됨
    flatten: frozenset[str]

    @override
    def leaf(self, token: T) -> Tree[T]:
        """token을 Leaf로"""
        return Leaf(token)

    @override
    def reduce(self, production: Production, values: list[Tree[T]]) -> Tree[T]:
        """새 Node. flatten에 있는 head면 첫 child에 이어 붙임

        Example:
            Sequence -> Sequence Item: Node("Sequence", [a, b]) + c = Node("Sequence", [a, b, c])
        """
        match values:
            case [Node(head=head) as first, *rest] if (
                head == production.head and head in self.flatten
            ):
                first.children.extend(rest)
                return first
            case _:
                return Node(production.head, values, production.body)

    @override
    def error(self) -> Tree[T]:
        """ErrorNode"""
        return ErrorNode()
