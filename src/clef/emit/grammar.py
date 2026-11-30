import html

from clef.grammar.automaton import LRAutomaton
from clef.grammar.lr import LRItem

_PAGE = """<!doctype html>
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


def format_productions[I: LRItem](automaton: LRAutomaton[I]) -> str:
    """번호 붙인 production 목록

    Example:
        "0: S' -> E\\n1: E -> id"
    """
    return "\n".join(f"{n}: {p}" for n, p in enumerate(automaton.grammar.productions))


def format_states[I: LRItem](automaton: LRAutomaton[I]) -> str:
    """production 목록과 state별 item

    Example:
        "0: S' -> E\\n...\\n\\nstate 0\\n  [S' -> • E, $]\\n..."
    """
    states = (
        "\n".join([f"state {n}", *(f"  {item}" for item in automaton.describe_state(n))])
        for n in range(len(automaton.states))
    )
    return "\n\n".join([format_productions(automaton), *states])


def format_table[I: LRItem](automaton: LRAutomaton[I]) -> str:
    """ACTION/GOTO table

    Example:
        "state    id    $    E\\n..."
    """
    return str(automaton.table)


def format_diagram[I: LRItem](automaton: LRAutomaton[I]) -> str:
    """grammar, diagram, table을 담은 HTML 한 장. Mermaid는 CDN에서 불러옴

    Example:
        ./run.sh --emit automaton examples/grammars/expr.txt > lalr.html
    """
    return _PAGE.format(
        productions=html.escape(format_productions(automaton)),
        chart=html.escape(automaton.mermaid()),
        table=html.escape(format_table(automaton)),
    )
