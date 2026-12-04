from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from clef import ast
from clef.check.checker import Checker, CheckResult
from clef.common.span import SourceFile
from clef.diagnostics import DiagnosticBag
from clef.eval.evaluator import Evaluator
from clef.eval.hir import HirProgram
from clef.format.lex import format_tokens
from clef.format.parse import format_parse_tree
from clef.lexer.lexer import lex
from clef.lexer.token import Token
from clef.lower import LirProgram, lower
from clef.opt.algebraic import Algebraic
from clef.opt.dag import CommonSubexpression
from clef.opt.hir import MergeRests, MergeTies
from clef.opt.liveness import DeadCode
from clef.opt.passes import run_passes
from clef.parser.parser import parse_program, parse_tree
from clef.tac.code import TacProgram
from clef.tac.execute import execute
from clef.tac.generator import Generator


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
            pipeline.run_until(SourceFile("a.clef", "C4"), Phase.LEXING, bag) -> "NOTE C4 ...\\n"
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


@dataclass(frozen=True, slots=True)
class Analyzed:
    """sema 단계의 결과. 출력은 checked에서, 다음 단계는 둘 다 씀

    Example:
        Analyzed(program, CheckResult(header, functions, ["m1 : Phrase"]))
    """

    program: ast.Program
    checked: CheckResult


def _block(text: str) -> str:
    """main은 줄바꿈을 더하지 않으므로 마지막 줄바꿈까지 만듦"""
    return text if not text or text.endswith("\n") else f"{text}\n"


def _parse(tokens: list[Token], diagnostics: DiagnosticBag) -> Parsed:
    """token에서 AST"""
    return Parsed(tokens, parse_program(tokens, diagnostics))


def _format_parsed(parsed: Parsed) -> str:
    """--phase parse 출력"""
    return _block(format_parse_tree(parse_tree(parsed.tokens)))


def _analyze(parsed: Parsed, diagnostics: DiagnosticBag) -> Analyzed:
    """이름과 타입 검사. 오류가 없으면 평가까지 해서 마디 길이, 음역 같은 오류도 냄"""
    assert parsed.program is not None
    checked = Checker(parsed.program, diagnostics).check()
    # 이름이나 타입이 틀린 program은 평가할 수 없어서 Checker가 깨끗할 때만 Evaluator를 돌림.
    # 여기서 나온 HIR은 버리고 진단만 씀
    if not diagnostics.has_errors:
        Evaluator(checked.header, checked.functions, diagnostics).evaluate(parsed.program)
    return Analyzed(parsed.program, checked)


def _format_analyzed(analyzed: Analyzed) -> str:
    """--phase sema 출력

    Example:
        "m1 : Phrase\\ntrack piano : Phrase\\n"
    """
    return _block("\n".join(analyzed.checked.bindings))


def generate_tac(analyzed: Analyzed) -> TacProgram:
    """AST에서 three-address code. 호출은 펼치고 마디선은 버림

    Example:
        track piano = (m1 + 2d) * 2 -> t1 = m1 + 2d, t2 = t1 * 2, track piano t2
    """
    checked = analyzed.checked
    return Generator(checked.header, checked.functions).generate(analyzed.program)


def optimize_tac(tac: TacProgram, *, optimize: bool) -> TacProgram:
    """TAC 최적화. algebraic transformation, common subexpression, dead code 순

    Example:
        t1 = m1 + 2d, t2 = t1 + 3d, track piano t2 -> t2 = m1 + 5d, track piano t2
    """
    # 순서에 이유가 있음. Algebraic이 식을 단순한 모양으로 바꿔 놓아야 DAG에서 같은 node로
    # 잡히는 것이 늘고, 앞의 두 pass가 남긴 copy와 안 쓰는 temporary는 DeadCode가 마지막에 치움
    passes = [Algebraic(), CommonSubexpression(), DeadCode()]
    return run_passes(passes, tac, optimize=optimize)


def optimize_hir(hir: HirProgram, *, optimize: bool) -> HirProgram:
    """HIR 최적화. tie 합치기는 -O0에서도 실행

    Example:
        note 0 1/4 60 tie, note 1/4 1/4 60 -> note 0 1/2 60
    """
    return run_passes([MergeTies(), MergeRests()], hir, optimize=optimize)


def _format_lir(lir: LirProgram) -> str:
    """--phase ir 출력"""
    return _block(str(lir))


def build_pipeline(*, optimize: bool) -> Pipeline[SourceFile, LirProgram]:
    """-O에 맞춘 pipeline

    Example:
        build_pipeline(optimize=False) -> -O0
    """

    def to_lir(analyzed: Analyzed, _diagnostics: DiagnosticBag) -> LirProgram:
        """TAC 생성, TAC 최적화, 실행, HIR 최적화, lowering"""
        # ir 단계의 흐름: AST -> TAC -> 최적화한 TAC -> 실행해서 HIR(event) -> tick으로 lowering.
        # 진단은 sema 단계가 이미 다 냈기 때문에 여기부터는 오류가 나올 일이 없음
        tac = optimize_tac(generate_tac(analyzed), optimize=optimize)
        return lower(optimize_hir(execute(tac), optimize=optimize))

    return (
        Pipeline[SourceFile, SourceFile]()
        .then(Step(Phase.LEXING, lex, format_tokens))
        .then(Step(Phase.PARSING, _parse, _format_parsed))
        .then(Step(Phase.SEMANTIC_ANALYSIS, _analyze, _format_analyzed))
        .then(Step(Phase.IR, to_lir, _format_lir))
    )
