from collections.abc import Collection, Sequence
from dataclasses import dataclass
from functools import cache
from typing import override

from clef import ast
from clef.common.span import Span
from clef.diagnostics import DiagnosticBag
from clef.grammar.automaton import Table
from clef.grammar.first import first_sets
from clef.grammar.grammar import Grammar, Production, augmented_grammar
from clef.grammar.lalr import LALR
from clef.grammar.lr_driver import Semantics, parse
from clef.grammar.tree import Node, Tree, TreeSemantics
from clef.lexer.token import Newline, Token
from clef.parser import actions as actions
from clef.parser.errors import bracket_stacks, report_syntax_error
from clef.parser.rules import MAX_DEPTH, NT, PRODUCTIONS, ParseContext, report_too_deep
from clef.parser.terminals import ErrorToken, terminal_of


@cache
def grammar() -> Grammar:
    """Clef grammar. 0번은 S' -> Program"""
    return augmented_grammar(NT.Program, tuple(PRODUCTIONS))


@cache
def table() -> Table:
    """LALR table. conflict가 있으면 ValueError"""
    built = LALR.of(grammar()).table
    if built.conflicts:
        raise ValueError(f"grammar has conflicts: {built.conflicts}")
    return built


@dataclass(eq=False)
class AstSemantics(Semantics[Token, object]):
    """AST를 만드는 semantic action

    Example:
        AstSemantics(ParseContext(diagnostics))
    """

    context: ParseContext

    @override
    def leaf(self, token: Token) -> object:
        """token 그대로"""
        return token

    @override
    def reduce(self, production: Production, values: list[object]) -> object:
        """production의 action 호출"""
        assert production.action is not None
        if production.wants_context:
            return production.action(self.context, *values)
        return production.action(*values)

    @override
    def error(self) -> object:
        """ERROR 자리의 token"""
        return ErrorToken(lexeme="", span=Span(1, 1, 1))


def _check_nesting(tokens: Sequence[Token], diagnostics: DiagnosticBag) -> bool:
    """괄호 중첩이 한도를 넘으면 E013"""
    # 괄호는 AST에 남지 않지만 parse tree의 크기를 깊이의 제곱으로 키우므로 따로 제한한다.
    too_deep = next((s[-1] for s in bracket_stacks(tokens) if len(s) > MAX_DEPTH), None)
    if too_deep is not None:
        report_too_deep(diagnostics, too_deep.span)
    return too_deep is None


def parse_program(tokens: list[Token], diagnostics: DiagnosticBag) -> ast.Program | None:
    """token에서 AST. 구문 오류는 diagnostics에

    Example:
        m1 = C4 -> Program
    """
    if not _check_nesting(tokens, diagnostics):
        return None

    def report(index: int, expected: Collection[str]) -> None:
        """syntax error를 진단으로"""
        atom_start = first_sets(grammar())[NT.Atom]
        report_syntax_error(tokens, index, expected, atom_start, diagnostics)

    terminals = [terminal_of(tokens, i) for i in range(len(tokens))]
    semantics = AstSemantics(ParseContext(diagnostics))
    result = parse(grammar(), table(), tokens, terminals, semantics, Newline.kind, report)
    return result if isinstance(result, ast.Program) else None


def parse_tree(tokens: list[Token]) -> Tree[Token]:
    """parse tree. parse_program이 오류 없이 끝난 token에만 씀"""

    def report(index: int, expected: Collection[str]) -> None:
        """여기서는 오류가 없어야 함"""
        raise ValueError(f"unexpected syntax error at token {index}")

    terminals = [terminal_of(tokens, i) for i in range(len(tokens))]
    semantics = TreeSemantics[Token](frozenset({NT.Lines, NT.Sequence}))
    result = parse(grammar(), table(), tokens, terminals, semantics, Newline.kind, report)
    return result if result is not None else Node(NT.Program, [], ())
