from clef.grammar.grammar import EMPTY, Grammar, Production, augmented_grammar


def parse_grammar(text: str) -> Grammar:
    """한 줄에 production 하나인 글. 첫 줄의 head가 start symbol

    Example:
        "E -> E + id\\nE -> id" -> augmented grammar
        "A ->" 또는 "A -> ε" -> ε production
    """
    productions: list[Production] = []

    for number, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue

        head, arrow, body = line.partition("->")
        if not arrow or len(head.split()) != 1:
            raise ValueError(f"line {number}: expected 'A -> X Y ...'")
        productions.append(Production(head.strip(), tuple(s for s in body.split() if s != EMPTY)))

    if not productions:
        raise ValueError("no production rules")
    return augmented_grammar(productions[0].head, tuple(productions))
