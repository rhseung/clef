from dataclasses import dataclass

from clef.grammar.grammar import Grammar

DOT = "•"


@dataclass(frozen=True, order=True, slots=True)
class Item:
    production: int
    dot: int
    lookahead: str

    def describe(self, grammar: Grammar) -> str:
        """사람이 읽는 LR(1) 항목

        Example:
            [Post -> Post • + Atom, $]
        """
        production = grammar.productions[self.production]
        body = list(production.body)
        body.insert(self.dot, DOT)
        return f"[{production.head} -> {' '.join(body)}, {self.lookahead}]"
