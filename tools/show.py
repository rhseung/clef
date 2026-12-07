"""LALR state, table, diagram과 Clef program의 AST, TAC, HIR 보기. 시연용"""

import argparse
import html
import sys
import tempfile
import webbrowser
from collections.abc import Callable
from pathlib import Path

from clef.check.checker import Checker
from clef.common.span import SourceFile
from clef.diagnostics import DiagnosticBag
from clef.driver import Analyzed, generate_tac, optimize_hir, optimize_tac
from clef.eval.evaluator import Evaluator
from clef.grammar.grammar import EMPTY, Grammar, Production, augmented_grammar
from clef.grammar.lalr import LALR
from clef.lexer.lexer import lex
from clef.parser.parser import grammar as clef_grammar
from clef.parser.parser import parse_program
from clef.tac.execute import execute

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
        uv run tools/show.py automaton examples/grammars/expr.txt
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


def format_ast(analyzed: Analyzed) -> str:
    """SPEC의 AST 표기

    Example:
        "Assign(m1, Note(C4))\\nTrack(piano, Variable(m1))"
    """
    return analyzed.program.describe()


def format_tac(analyzed: Analyzed) -> str:
    """AST에서 바로 만든 three-address code

    Example:
        "t1 = 60:1/4 ++ 64:1/4\\nm1 = t1\\ntrack piano m1"
    """
    return str(generate_tac(analyzed))


def format_optimized_tac(analyzed: Analyzed) -> str:
    """algebraic, common subexpression, dead code를 거친 three-address code"""
    return str(optimize_tac(generate_tac(analyzed), optimize=True))


def format_hir(analyzed: Analyzed) -> str:
    """최적화한 TAC를 실행한 HIR. tie와 쉼표가 그대로 있음"""
    return str(execute(optimize_tac(generate_tac(analyzed), optimize=True)))


def format_optimized_hir(analyzed: Analyzed) -> str:
    """tie와 쉼표를 합친 HIR"""
    hir = execute(optimize_tac(generate_tac(analyzed), optimize=True))
    return str(optimize_hir(hir, optimize=True))


CLEF_VIEWS: dict[str, Callable[[Analyzed], str]] = {
    "ast": format_ast,
    "tac": format_tac,
    "tac-opt": format_optimized_tac,
    "hir": format_hir,
    "hir-opt": format_optimized_hir,
}


def format_clef(view: str, source: SourceFile) -> str:
    """Clef program을 검사하고 view에 맞게 출력. 오류가 있으면 첫 진단으로 ValueError

    Example:
        format_clef("ast", SourceFile("a.clef", "m1 = C4")) -> "Assign(m1, Note(C4))"
    """
    diagnostics = DiagnosticBag()
    program = parse_program(lex(source, diagnostics), diagnostics)
    if program is not None and not diagnostics.has_errors:
        checked = Checker(program, diagnostics).check()
        if not diagnostics.has_errors:
            Evaluator(checked.header, checked.functions, diagnostics).evaluate(program)
        if not diagnostics.has_errors:
            return CLEF_VIEWS[view](Analyzed(program, checked))
    raise ValueError(str(next(iter(diagnostics))))


def main() -> int:
    """인수를 읽어 출력. 파일이 틀리면 2"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("view", choices=[*VIEWS, *CLEF_VIEWS])
    parser.add_argument("file", type=Path, nargs="?")
    args = parser.parse_args()

    try:
        if args.view in CLEF_VIEWS:
            if args.file is None:
                parser.error(f"{args.view} needs a Clef file")
            source = SourceFile(str(args.file), args.file.read_text(encoding="utf-8"))
            print(format_clef(args.view, source))
            return 0
        if args.file is None:
            grammar = clef_grammar()
        else:
            grammar = parse_grammar(args.file.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        print(f"{args.file}: error: {error}", file=sys.stderr)
        return 2
    output = VIEWS[args.view](LALR.of(grammar))
    # 터미널에서 바로 돌리면 HTML을 읽을 일이 없으니 파일로 써서 브라우저로 연다.
    # "> lalr.html"처럼 출력을 돌린 경우에는 예전처럼 그대로 내보낸다.
    if args.view == "automaton" and sys.stdout.isatty():
        page = Path(tempfile.gettempdir()) / "clef-automaton.html"
        page.write_text(output, encoding="utf-8")
        webbrowser.open(page.as_uri())
        print(page)
    else:
        print(output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
