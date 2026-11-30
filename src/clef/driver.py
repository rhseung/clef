from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from clef import ast
from clef.common.span import SourceFile
from clef.diagnostics import DiagnosticBag
from clef.format.lex import format_tokens
from clef.format.parse import format_parse_tree
from clef.lexer.lexer import lex
from clef.lexer.token import Token
from clef.parser.parser import parse_program, parse_tree


class Phase(StrEnum):
    """--phase로 고르는 단계

    Example:
        ./run.sh --phase lex a.clef
    """

    LEXING = "lex"
    PARSING = "parse"
    SEMANTIC_ANALYSIS = "sema"
    IR = "ir"


@dataclass(frozen=True, slots=True)
class Step[I, O]:
    """단계 하나. 실행 함수와 결과를 출력 문자열로 바꾸는 함수

    Example:
        Step(Phase.LEXING, lex, format_tokens)
    """

    name: Phase
    run: Callable[[I, DiagnosticBag], O]
    dump: Callable[[O], str]


@dataclass(frozen=True, slots=True)
class Pipeline[I, O]:
    """단계를 이어 붙인 것. then이 앞 단계의 출력과 다음 단계의 입력 타입을 맞춘다

    Example:
        Pipeline[SourceFile, SourceFile]().then(Step(Phase.LEXING, lex, format_tokens))
    """

    steps: tuple[Step[Any, Any], ...] = ()

    def then[N](self, step: Step[O, N]) -> Pipeline[I, N]:
        """다음 단계를 붙인 새 파이프라인"""
        return Pipeline((*self.steps, step))

    def run_until(self, value: I, stop: Phase, diagnostics: DiagnosticBag) -> str | None:
        """stop 단계까지 실행하고 그 결과를 출력 문자열로 반환. 오류가 있으면 None

        Example:
            PIPELINE.run_until(SourceFile("a.clef", "C4"), Phase.LEXING, bag) -> "NOTE C4 ...\\n"
        """
        current: Any = value
        for step in self.steps:
            current = step.run(current, diagnostics)
            if diagnostics.has_errors:
                return None
            if step.name is stop:
                return step.dump(current)
        raise NotImplementedError(f"'{stop}' is not implemented yet")


@dataclass(frozen=True, slots=True)
class Parsed:
    """parse 단계의 결과. 출력은 token에서, 다음 단계는 program을 씀

    Example:
        구문 오류가 있으면 program = None
    """

    tokens: list[Token]
    program: ast.Program | None


def _block(text: str) -> str:
    """main은 줄바꿈을 더하지 않으므로 마지막 줄바꿈까지 만듦"""
    return text if not text or text.endswith("\n") else f"{text}\n"


def _parse(tokens: list[Token], diagnostics: DiagnosticBag) -> Parsed:
    """token에서 AST"""
    return Parsed(tokens, parse_program(tokens, diagnostics))


def _format_parsed(parsed: Parsed) -> str:
    """--phase parse 출력"""
    return _block(format_parse_tree(parse_tree(parsed.tokens)))


PIPELINE = (
    Pipeline[SourceFile, SourceFile]()
    .then(Step(Phase.LEXING, lex, format_tokens))
    .then(Step(Phase.PARSING, _parse, _format_parsed))
)
