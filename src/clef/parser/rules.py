from collections.abc import Callable
from dataclasses import dataclass, field, replace
from enum import StrEnum
from inspect import signature
from itertools import product
from string.templatelib import Interpolation, Template
from types import NoneType, UnionType
from typing import get_args, get_origin, get_type_hints

from clef.common.span import Span
from clef.diagnostics import Code, DiagnosticBag
from clef.grammar.grammar import Production
from clef.lexer import token
from clef.lexer.token import RULES, Token
from clef.parser import terminals

MAX_DEPTH = 500


def report_too_deep(diagnostics: DiagnosticBag, span: Span) -> None:
    """중첩이 MAX_DEPTH를 넘은 자리에 E013"""
    diagnostics.report(Code.E013, span, f"nesting is too deep (more than {MAX_DEPTH})")


class NT(StrEnum):
    """Clef grammar의 nonterminal

    Example:
        NT.Postfix
    """

    Program = "Program"
    Lines = "Lines"
    Line = "Line"
    Header = "Header"
    Statement = "Statement"
    LeftParen = "LeftParen"
    Parameters = "Parameters"
    ParameterList = "ParameterList"
    Parameter = "Parameter"
    Type = "Type"
    Expression = "Expression"
    Parallel = "Parallel"
    Sequence = "Sequence"
    Item = "Item"
    Postfix = "Postfix"
    Atom = "Atom"
    Length = "Length"
    Arguments = "Arguments"
    ArgumentList = "ArgumentList"


@dataclass(eq=False)
class ParseContext:
    """semantic action이 진단을 내기 위한 상태

    Example:
        첫 인자를 ParseContext로 받는 action
    """

    diagnostics: DiagnosticBag
    seen_statement: bool = field(default=False, init=False)

    def check_depth(self, depth: int, span: Span) -> None:
        """AST 깊이가 한도를 넘으면 E013"""
        if depth == MAX_DEPTH + 1:
            report_too_deep(self.diagnostics, span)


class T:
    """t-string에 끼우는 terminal. 글자가 정해진 terminal은 글자 그대로 씀

    Example:
        t"{NT.Atom} -> {T.Note} ~"
    """

    Note = token.NoteToken
    PitchClass = token.PitchClassToken
    Integer = token.IntToken
    Interval = token.IntervalToken
    Identifier = token.IdentToken
    Newline = token.Newline
    CallLeftParen = terminals.CallLeftParen
    Error = terminals.ErrorToken


PRODUCTIONS: list[Production] = []

FIXED = {kind.spelling: kind for _, kind in RULES if kind.spelling is not None}


@dataclass(frozen=True, slots=True)
class Symbol:
    """production body의 한 자리

    Example:
        {NT.Length}? -> Symbol("Length", terminal=None, optional=True)
    """

    name: str
    terminal: type[Token] | None
    optional: bool = False


def _symbol(part: Interpolation[object]) -> Symbol:
    """t-string에 끼운 객체의 symbol

    Example:
        NT.Postfix -> "Postfix", T.Note -> "NOTE"
    """
    match part.value:
        case NT() as nonterminal:
            return Symbol(nonterminal.value, None)
        case type() as terminal if issubclass(terminal, Token):
            return Symbol(terminals.terminal_name(terminal), terminal)
        case _:
            raise TypeError(f"not a grammar symbol: {part.expression}")


def _parse(template: Template) -> tuple[str, list[Symbol]]:
    """t-string을 head와 body로. 뒤에 ?가 붙은 symbol은 생략 가능

    Example:
        t"{NT.Atom} -> {T.Note} ~?" -> ("Atom", [NOTE, ~(optional)])
    """
    symbols: list[Symbol] = []
    arrows: list[int] = []

    for part in template:
        if not isinstance(part, str):
            symbols.append(_symbol(part))
            continue
        if part.startswith("?"):
            symbols[-1] = replace(symbols[-1], optional=True)
            part = part[1:]
        for word in part.split():
            if word == "->":
                arrows.append(len(symbols))
                continue
            name = word.removesuffix("?")
            if name not in FIXED:
                raise ValueError(f"unknown token '{name}'")
            symbols.append(Symbol(name, FIXED[name], optional=name != word))

    if arrows != [1] or symbols[0].terminal is not None or symbols[0].optional:
        raise ValueError(f"expected 'Symbol -> ...': {template.strings}")
    return symbols[0].name, symbols[1:]


def _check_parameter(action: str, name: str, hint: object, symbol: Symbol) -> None:
    """parameter의 type hint가 symbol과 맞는지 확인

    Example:
        {T.Integer} 자리에 bpm: NoteToken이면 TypeError
        {NT.Length}? 자리는 `| None`이어야 함
    """
    options = get_args(hint) if get_origin(hint) is UnionType else (hint,)
    expected = f"{action}: parameter '{name}' for '{symbol.name}'"

    if symbol.optional and NoneType not in options:
        raise TypeError(f"{expected} should allow None")

    if symbol.terminal is None:
        return
    for option in options:
        if option is NoneType:
            continue
        if not (isinstance(option, type) and issubclass(symbol.terminal, option)):
            raise TypeError(f"{expected} should be {symbol.terminal.__name__}")


def _fill_missing(
    action: Callable[..., object], present: tuple[bool, ...], skip: int
) -> Callable[..., object]:
    """생략한 자리에 None을 넣어 action을 부르는 함수. skip은 앞의 context 개수

    Example:
        present = (True, False): call(note) -> action(note, None)
    """

    def call(*values: object) -> object:
        """body의 값 사이에 None을 끼움"""
        rest = iter(values[skip:])
        return action(*values[:skip], *(next(rest) if kept else None for kept in present))

    return call


def rule[F: Callable[..., object]](template: Template) -> Callable[[F], F]:
    """semantic action을 production으로 등록. ?는 있는 경우와 없는 경우로 펼침

    Example:
        @rule(t"{NT.Atom} -> _ {NT.Length}?")
        def rest(token: Token, length: Fraction | None) -> ast.Expression: ...
        production은 Atom -> _ 와 Atom -> _ Length
    """
    head, body = _parse(template)

    def register(action: F) -> F:
        """parameter를 확인하고 PRODUCTIONS에 추가"""
        names = list(signature(action).parameters)
        hints: dict[str, object] = get_type_hints(action)
        wants_context = bool(names) and hints.get(names[0]) is ParseContext
        parameters = names[wants_context:]

        if len(parameters) != len(body):
            raise TypeError(f"{action}: {len(body)} parameters expected for {head}")
        for name, symbol in zip(parameters, body, strict=True):
            _check_parameter(action.__name__, name, hints.get(name), symbol)

        choices = [(False, True) if symbol.optional else (True,) for symbol in body]
        for present in product(*choices):
            kept = tuple(s.name for s, here in zip(body, present, strict=True) if here)
            built = action if all(present) else _fill_missing(action, present, wants_context)
            PRODUCTIONS.append(Production(head, kept, built, wants_context))
        return action

    return register
