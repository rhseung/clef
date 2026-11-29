from collections.abc import Callable

import pytest

from clef.common.span import SourceFile, Span
from clef.diagnostics import Code, DiagnosticBag
from clef.driver import PIPELINE, Pipeline, Stage, Step


def double(value: int, _: DiagnosticBag) -> int:
    return value * 2


def fail(value: int, diagnostics: DiagnosticBag) -> int:
    diagnostics.report(Code.E001, Span(1, 1, 2), "boom")
    return value


def shout(value: int, _: DiagnosticBag) -> str:
    return f"{value}!"


calls: list[Stage] = []


def tracked(stage: Stage, run: Callable[[int, DiagnosticBag], int] = double) -> Step[int, int]:
    def step(value: int, diagnostics: DiagnosticBag) -> int:
        calls.append(stage)
        return run(value, diagnostics)

    return Step(stage, step, str)


def test_stops_at_requested_stage_and_dumps_its_output() -> None:
    pipeline = Pipeline.start(Step(Stage.TOKENS, double, str)).then(
        Step(Stage.PARSE_TREE, shout, str.upper)
    )
    bag = DiagnosticBag()
    assert pipeline.run_until(3, Stage.TOKENS, bag) == "6"
    assert pipeline.run_until(3, Stage.PARSE_TREE, bag) == "6!"


def test_error_stops_before_later_stages_run() -> None:
    calls.clear()
    pipeline = (
        Pipeline.start(tracked(Stage.TOKENS))
        .then(tracked(Stage.PARSE_TREE, fail))
        .then(tracked(Stage.AST))
    )
    bag = DiagnosticBag()
    assert pipeline.run_until(1, Stage.AST, bag) is None
    assert calls == [Stage.TOKENS, Stage.PARSE_TREE]


def test_stage_past_the_last_step_is_not_implemented() -> None:
    pipeline = Pipeline.start(Step(Stage.TOKENS, double, str))
    with pytest.raises(NotImplementedError, match="'parse_tree'"):
        pipeline.run_until(1, Stage.PARSE_TREE, DiagnosticBag())


def test_lexer_is_wired_as_the_first_stage() -> None:
    output = PIPELINE.run_until(SourceFile("a.clef", "C4"), Stage.TOKENS, DiagnosticBag())
    assert output is not None
    assert "NOTE C4" in output
    assert "EOF" not in output
