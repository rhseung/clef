from collections.abc import Callable
from dataclasses import dataclass

END = "$"
EMPTY = "ε"
START = "S'"


@dataclass(frozen=True, slots=True)
class Production:
    head: str
    body: tuple[str, ...]
    action: Callable[..., object] | None = None
    wants_context: bool = False

    def __str__(self) -> str:
        return f"{self.head} -> {' '.join(self.body) or EMPTY}"


@dataclass(frozen=True, slots=True)
class Grammar:
    productions: tuple[Production, ...]

    def of(self, head: str) -> list[int]:
        return [i for i, p in enumerate(self.productions) if p.head == head]

    @property
    def nonterminals(self) -> frozenset[str]:
        return frozenset(p.head for p in self.productions)


def augmented_grammar(start: str, productions: tuple[Production, ...]) -> Grammar:
    return Grammar((Production(START, (start,)), *productions))
