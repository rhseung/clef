from collections.abc import Callable, Collection, Sequence
from typing import Protocol, assert_never

from clef.grammar.automaton import Accept, Reduce, Shift, Table
from clef.grammar.grammar import END, Grammar, Production

# lexer가 내지 않는 가상 terminal. grammar의 error production에만 쓴다
ERROR = "ERROR"


class Semantics[T, V](Protocol):
    """semantic action. shift와 reduce 때 value stack에 넣을 값을 만듦

    Example:
        TreeSemantics는 parse tree를 만듦
    """

    def leaf(self, token: T) -> V:
        """shift한 token의 값

        Example:
            leaf(+) = Leaf(+)
        """

    def reduce(self, production: Production, values: list[V]) -> V:
        """production body의 값들로 head의 값

        Example:
            reduce(E -> E + T, [e, plus, t]) = Node("E", [e, plus, t])
        """

    def error(self) -> V:
        """ERROR를 shift할 때의 값

        Example:
            error() = ErrorNode()
        """


def parse[T, V](
    grammar: Grammar,
    table: Table,
    tokens: Sequence[T],
    terminals: Sequence[str],
    semantics: Semantics[T, V],
    sync: str,
    report: Callable[[int, Collection[str]], None],
) -> V | None:
    """LR parsing algorithm. accept하면 start symbol의 값, 복구하지 못하면 None

    terminals는 tokens의 terminal 이름에 END를 붙인 것이고, 오류 후에는 sync까지 건너뜀

    Example:
        tokens = ["id", "+", "id"], terminals = ["id", "+", "id", "$"]
        parse(grammar, table, tokens, terminals, TreeSemantics(frozenset()), ";", report)
    """
    states = [0]
    values = list[V]()
    index = 0

    while True:
        action = table.actions[states[-1]].get(terminals[index])

        match action:
            case Shift(state=state):
                states.append(state)
                values.append(semantics.leaf(tokens[index]))
                index += 1
            case Reduce(production=number):
                production = grammar.productions[number]
                size = len(production.body)
                arguments = values[len(values) - size :]

                del values[len(values) - size :]
                del states[len(states) - size :]
                states.append(table.gotos[states[-1]][production.head])
                values.append(semantics.reduce(production, arguments))
            case Accept():
                return values[-1]
            case None:
                report(index, table.actions[states[-1]].keys())

                # ERROR를 shift할 수 있는 state까지 pop
                while not isinstance(table.actions[states[-1]].get(ERROR), Shift):
                    if len(states) == 1:
                        return None

                    states.pop()
                    values.pop()

                # ERROR를 한 번 shift하고, sync token까지 입력을 버림
                shift = table.actions[states[-1]][ERROR]
                assert isinstance(shift, Shift)

                states.append(shift.state)
                values.append(semantics.error())

                while terminals[index] not in (sync, END):
                    index += 1

                if terminals[index] == END:
                    return None
            case _:
                assert_never(action)
