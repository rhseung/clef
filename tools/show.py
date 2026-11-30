"""LALR state, table, diagram 보기. 파일이 없으면 Clef grammar. 시연용"""

import argparse
import html
import sys
from collections.abc import Callable
from pathlib import Path

from clef.grammar.grammar import EMPTY, Grammar, Production, augmented_grammar
from clef.grammar.lalr import LALR
from clef.parser.parser import grammar as clef_grammar

PAGE = """<!doctype html>
<meta charset="utf-8">
<title>LALR automaton</title>
<h2>Grammar</h2>
<pre>{productions}</pre>
<h2>Automaton</h2>
<pre class="mermaid">{chart}</pre>
<h2>Table</h2>
<pre>{table}</pre>
<script type="module">
import mermaid from "https://cdn.jsdelivr.net/npm/mermaid@11.4.1/dist/mermaid.esm.min.mjs";
mermaid.initialize({{ startOnLoad: true }});
</script>"""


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


def format_productions(automaton: LALR) -> str:
    """번호 붙인 production 목록

    Example:
        "0: S' -> E\\n1: E -> id"
    """
    return "\n".join(f"{n}: {p}" for n, p in enumerate(automaton.grammar.productions))


def format_states(automaton: LALR) -> str:
    """production 목록과 state별 item

    Example:
        "0: S' -> E\\n...\\n\\nstate 0\\n  [S' -> • E, $]\\n..."
    """
    states = (
        "\n".join([f"state {n}", *(f"  {item}" for item in automaton.describe_state(n))])
        for n in range(len(automaton.states))
    )
    return "\n\n".join([format_productions(automaton), *states])


def format_table(automaton: LALR) -> str:
    """ACTION/GOTO table

    Example:
        "state    id    $    E\\n..."
    """
    return str(automaton.table)


def format_automaton(automaton: LALR) -> str:
    """grammar, diagram, table을 담은 HTML 한 장. Mermaid는 CDN에서 불러옴

    Example:
        uv run tools/show.py automaton examples/grammars/expr.txt > lalr.html
    """
    return PAGE.format(
        productions=html.escape(format_productions(automaton)),
        chart=html.escape(automaton.mermaid()),
        table=html.escape(format_table(automaton)),
    )


VIEWS: dict[str, Callable[[LALR], str]] = {
    "states": format_states,
    "table": format_table,
    "automaton": format_automaton,
}


def main() -> int:
    """인수를 읽어 출력. grammar 파일이 틀리면 2"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("view", choices=list(VIEWS))
    parser.add_argument("file", type=Path, nargs="?")
    args = parser.parse_args()

    try:
        if args.file is None:
            grammar = clef_grammar()
        else:
            grammar = parse_grammar(args.file.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        print(f"{args.file}: error: {error}", file=sys.stderr)
        return 2
    print(VIEWS[args.view](LALR.of(grammar)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
