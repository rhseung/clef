from collections.abc import Callable
from dataclasses import dataclass
from enum import IntEnum, auto
from typing import Any

from clef.common.span import SourceFile
from clef.diagnostics import DiagnosticBag
from clef.lexer.lexer import dump_tokens, lex


class Stage(IntEnum):
    """파이프라인에서 멈출 지점. 그 단계가 내놓는 결과물 이름을 붙인다

    Example:
        Stage.TYPED_AST < Stage.HIR
    """

    TOKENS = auto()
    PARSE_TREE = auto()
    AST = auto()
    TYPED_AST = auto()
    OPTIMIZED_AST = auto()
    HIR = auto()
    OPTIMIZED_HIR = auto()
    LIR = auto()


@dataclass(frozen=True, slots=True)
class Step[I, O]:
    """단계 하나. 실행 함수와 결과를 출력 문자열로 바꾸는 함수

    Example:
        Step(Stage.TOKENS, lex, dump_tokens)
    """

    stage: Stage
    run: Callable[[I, DiagnosticBag], O]
    dump: Callable[[O], str]


@dataclass(frozen=True, slots=True)
class Pipeline[I, O]:
    """단계를 이어 붙인 것. then이 앞 단계의 출력과 다음 단계의 입력 타입을 맞춘다

    Example:
        Pipeline.start(Step(Stage.TOKENS, lex, dump_tokens)).then(Step(Stage.PARSE_TREE, ...))
    """

    steps: tuple[Step[Any, Any], ...]

    @staticmethod
    def start[A, B](step: Step[A, B]) -> Pipeline[A, B]:
        """첫 단계로 파이프라인 시작"""
        return Pipeline((step,))

    def then[N](self, step: Step[O, N]) -> Pipeline[I, N]:
        """다음 단계를 붙인 새 파이프라인"""
        return Pipeline((*self.steps, step))

    def run_until(self, value: I, stop: Stage, diagnostics: DiagnosticBag) -> str | None:
        """stop 단계까지 실행하고 그 결과를 출력 문자열로 반환. 오류가 있으면 None

        Example:
            PIPELINE.run_until(SourceFile("a.clef", "C4"), Stage.TOKENS, bag) -> "NOTE C4 ...\\n"
        """
        current: Any = value
        for step in self.steps:
            current = step.run(current, diagnostics)
            if diagnostics.has_errors:
                return None
            if step.stage is stop:
                return step.dump(current)
        raise NotImplementedError(f"'{stop.name.lower()}' is not implemented yet")


PIPELINE: Pipeline[SourceFile, Any] = Pipeline.start(Step(Stage.TOKENS, lex, dump_tokens))
