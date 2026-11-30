from collections.abc import Callable
from dataclasses import dataclass

END = "$"
EMPTY = "ε"
START = "S'"


@dataclass(frozen=True, slots=True)
class Production:
    """production rule

    Example:
        Production("E", ("E", "+", "T")) = E -> E + T
    """

    head: str
    body: tuple[str, ...]
    action: Callable[..., object] | None = None
    wants_context: bool = False

    def __str__(self) -> str:
        """ε production은 ε로 표기

        Example:
            str(Production("E", ("E", "+", "T"))) = "E -> E + T"
            str(Production("Parameters", ())) = "Parameters -> ε"
        """
        return f"{self.head} -> {' '.join(self.body) or EMPTY}"


@dataclass(frozen=True, slots=True)
class Grammar:
    """production rules. index 0은 S' -> start symbol

    Example:
        E -> E + T | T, T -> id 의 Grammar
        0: S' -> E
        1: E  -> E + T
        2: E  -> T
        3: T  -> id
    """

    productions: tuple[Production, ...]

    def of(self, head: str) -> list[int]:
        """head의 production 번호들

        Example:
            grammar가
            0: S' -> E
            1: E  -> E + T
            2: E  -> T
            3: T  -> id
            일 때
            grammar.of("E") = [1, 2]
            grammar.of("T") = [3]
        """
        return [i for i, p in enumerate(self.productions) if p.head == head]

    @property
    def nonterminals(self) -> frozenset[str]:
        """nonterminal 전부

        Example:
            grammar가
            0: S' -> E
            1: E  -> E + T
            2: E  -> T
            3: T  -> id
            일 때
            grammar.nonterminals = {"S'", "E", "T"}
        """
        return frozenset(p.head for p in self.productions)


def augmented_grammar(start: str, productions: tuple[Production, ...]) -> Grammar:
    """augmented grammar

    Example:
        augmented_grammar("E", E -> T) = Grammar(S' -> E, E -> T)로 S' -> start symbol을 추가
    """
    return Grammar((Production(START, (start,)), *productions))
