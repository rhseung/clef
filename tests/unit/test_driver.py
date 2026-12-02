from collections.abc import Callable

import pytest

from clef.common.span import SourceFile, Span
from clef.diagnostics import Code, DiagnosticBag
from clef.driver import Phase, Pipeline, Step, build_pipeline


def double(value: int, _: DiagnosticBag) -> int:
    return value * 2


def fail(value: int, diagnostics: DiagnosticBag) -> int:
    diagnostics.report(Code.E001, Span(1, 1, 2), "boom")
    return value


def shout(value: int, _: DiagnosticBag) -> str:
    return f"{value}!"


calls: list[Phase] = []


def tracked(name: Phase, run: Callable[[int, DiagnosticBag], int] = double) -> Step[int, int]:
    def step(value: int, diagnostics: DiagnosticBag) -> int:
        calls.append(name)
        return run(value, diagnostics)

    return Step(name, step, str)


def test_stops_at_requested_stage_and_dumps_its_output() -> None:
    pipeline = (
        Pipeline[int, int]()
        .then(Step(Phase.LEXING, double, str))
        .then(Step(Phase.PARSING, shout, str.upper))
    )
    bag = DiagnosticBag()
    assert pipeline.run_until(3, Phase.LEXING, bag) == "6"
    assert pipeline.run_until(3, Phase.PARSING, bag) == "6!"


def test_error_stops_before_later_stages_run() -> None:
    calls.clear()
    pipeline = (
        Pipeline[int, int]()
        .then(tracked(Phase.LEXING))
        .then(tracked(Phase.PARSING, fail))
        .then(tracked(Phase.SEMANTIC_ANALYSIS))
    )
    bag = DiagnosticBag()
    assert pipeline.run_until(1, Phase.SEMANTIC_ANALYSIS, bag) is None
    assert calls == [Phase.LEXING, Phase.PARSING]


def test_stage_past_the_last_step_is_not_implemented() -> None:
    pipeline = Pipeline[int, int]().then(Step(Phase.LEXING, double, str))
    with pytest.raises(NotImplementedError, match="'parse'"):
        pipeline.run_until(1, Phase.PARSING, DiagnosticBag())


def test_lexer_is_wired_as_the_first_stage() -> None:
    output = build_pipeline(optimize=True).run_until(
        SourceFile("a.clef", "C4"), Phase.LEXING, DiagnosticBag()
    )
    assert output is not None
    assert "NOTE C4" in output
    assert "EOF" not in output
