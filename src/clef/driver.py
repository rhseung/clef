from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from clef.common.span import SourceFile
from clef.diagnostics import DiagnosticBag
from clef.emit.lex import format_tokens
from clef.lexer.lexer import lex


class Phase(StrEnum):
    """--phase로 고르는 단계

    Example:
        ./run.sh --phase lex a.clef
    """

    LEXING = "lex"
    PARSING = "parse"
    SEMANTIC_ANALYSIS = "sema"
    IR = "ir"


class Emit(StrEnum):
    """--emit으로 보는 중간 결과

    Example:
        ./run.sh --emit ast-opt a.clef
    """

    STATES = "states"
    TABLE = "table"
    AUTOMATON = "automaton"
    AST = "ast"
    OPTIMIZED_AST = "ast-opt"
    HIR = "hir"
    OPTIMIZED_HIR = "hir-opt"


@dataclass(frozen=True, slots=True)
class Step[I, O]:
    """단계 하나. 실행 함수와 결과를 출력 문자열로 바꾸는 함수

    Example:
        Step(Phase.LEXING, lex, format_tokens)
    """

    name: Phase | Emit
    run: Callable[[I, DiagnosticBag], O]
    dump: Callable[[O], str]


@dataclass(frozen=True, slots=True)
class Pipeline[I, O]:
    """단계를 이어 붙인 것. then이 앞 단계의 출력과 다음 단계의 입력 타입을 맞춘다

    Example:
        Pipeline.start(Step(Phase.LEXING, lex, format_tokens)).then(Step(Phase.PARSING, ...))
    """

    steps: tuple[Step[Any, Any], ...]

    @staticmethod
    def start[A, B](step: Step[A, B]) -> Pipeline[A, B]:
        """첫 단계로 파이프라인 시작"""
        return Pipeline((step,))

    def then[N](self, step: Step[O, N]) -> Pipeline[I, N]:
        """다음 단계를 붙인 새 파이프라인"""
        return Pipeline((*self.steps, step))

    def run_until(self, value: I, stop: Phase | Emit, diagnostics: DiagnosticBag) -> str | None:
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


PIPELINE: Pipeline[SourceFile, Any] = Pipeline.start(Step(Phase.LEXING, lex, format_tokens))
