import pytest

from clef.check.checker import Checker
from clef.common.span import SourceFile
from clef.diagnostics import DiagnosticBag
from clef.driver import Phase, build_pipeline, evaluate_hir, optimize_ast, optimize_hir
from clef.lexer.lexer import lex
from clef.opt.inline import MAX_INLINED_CALLS
from clef.parser.parser import parse_program

TWICE = "def twice(p: Phrase): Phrase = p p\n"


def run_stage(
    text: str, stage: str | Phase, diagnostics: DiagnosticBag, *, optimize: bool = True
) -> str | None:
    source = SourceFile("t.clef", text)
    pipeline = build_pipeline(optimize=optimize)
    if isinstance(stage, Phase):
        return pipeline.run_until(source, stage, diagnostics)
    if pipeline.run_until(source, Phase.SEMANTIC_ANALYSIS, diagnostics) is None:
        return None

    silent = DiagnosticBag()
    program = parse_program(lex(source, silent), silent)
    assert program is not None
    checked = Checker(program, silent).check()
    optimized = optimize_ast(program, optimize=optimize)
    if stage == "ast-opt":
        return f"{optimized.describe()}\n"
    hir = evaluate_hir(checked, optimized)
    if stage == "hir-opt":
        hir = optimize_hir(hir, optimize=optimize)
    return f"{hir}\n"


def run(text: str, stage: str | Phase, *, optimize: bool = True) -> str:
    bag = DiagnosticBag()
    output = run_stage(text, stage, bag, optimize=optimize)
    assert output is not None, [str(d) for d in bag]
    return output


def ast_opt(text: str, *, optimize: bool = True) -> list[str]:
    return run(text, "ast-opt", optimize=optimize).splitlines()


# SPEC 최적화 예시: 인라이닝
def test_spec_inlining() -> None:
    assert ast_opt(TWICE + "m1 = C4 E4\ntrack piano = twice(m1 + 2d)") == [
        "Assign(m1, Sequence[Note(C4), Note(E4)])",
        "Track(piano, Sequence[Transpose(Variable(m1), +2d), Transpose(Variable(m1), +2d)])",
    ]


def test_o0_keeps_calls_and_definitions() -> None:
    assert ast_opt(TWICE + "track piano = twice(C4:2)", optimize=False) == [
        "Definition(twice, [p: Phrase], Phrase, Sequence[Variable(p), Variable(p)])",
        "Track(piano, Call(twice, [Note(C4, 2)]))",
    ]


def test_calls_inside_a_body_are_expanded_too() -> None:
    source = TWICE + "def four(p: Phrase): Phrase = twice(twice(p))\ntrack piano = four(C4)"
    assert ast_opt(source) == [
        "Track(piano, Sequence[Sequence[Note(C4), Note(C4)], Sequence[Note(C4), Note(C4)]])"
    ]


def test_every_kind_of_parameter_is_substituted() -> None:
    source = "def f(p: Phrase, n: Int, i: Interval): Phrase = (p + i)*n\ntrack piano = f(C4, 4, 2d)"
    assert ast_opt(source) == ["Track(piano, Repeat(Transpose(Note(C4), +2d), 4))"]


def test_globals_in_a_body_stay_variables() -> None:
    source = "m = C4 E4\ndef g(): Phrase = m m\ntrack piano = g()"
    assert ast_opt(source) == [
        "Assign(m, Sequence[Note(C4), Note(E4)])",
        "Track(piano, Sequence[Variable(m), Variable(m)])",
    ]


def test_assignments_are_inlined_as_well() -> None:
    assert ast_opt(TWICE + "m = twice(C4:2)\ntrack piano = m") == [
        "Assign(m, Sequence[Note(C4, 2), Note(C4, 2)])",
        "Track(piano, Variable(m))",
    ]


def test_unused_definition_is_removed() -> None:
    assert ast_opt(TWICE + "track piano = C4:4") == ["Track(piano, Note(C4, 4))"]


# 마디선이 묶음 안으로 펼쳐지면 원래 없던 E306이 생긴다.
@pytest.mark.parametrize(
    "source",
    [
        "def m(p: Phrase): Phrase = | p p |\ntrack piano = [m(C4:2)]:4",
        "def m(p: Phrase): Phrase = | p p |\ntrack piano = m(C4:2)",
    ],
)
def test_body_with_a_bar_is_not_inlined(source: str) -> None:
    lines = ast_opt(source)
    assert (
        lines[0]
        == "Definition(m, [p: Phrase], Phrase, Sequence[Bar, Variable(p), Variable(p), Bar])"
    )
    assert "Call(m, [Note(C4, 2)])" in lines[1]
    assert run(source, Phase.IR) == run(source, Phase.IR, optimize=False)


def test_argument_with_a_bar_is_not_inlined() -> None:
    source = TWICE + "track piano = twice(C4:4 |)"
    assert ast_opt(source)[1] == "Track(piano, Call(twice, [Sequence[Note(C4, 4), Bar]]))"
    assert run(source, Phase.IR) == run(source, Phase.IR, optimize=False)


def test_definitions_stay_while_any_call_remains() -> None:
    source = (
        TWICE
        + "def m(p: Phrase): Phrase = | p p |\n"
        + "track piano = twice(C4:2)\ntrack piano = m(C4:2)"
    )
    assert ast_opt(source) == [
        "Definition(twice, [p: Phrase], Phrase, Sequence[Variable(p), Variable(p)])",
        "Definition(m, [p: Phrase], Phrase, Sequence[Bar, Variable(p), Variable(p), Bar])",
        "Track(piano, Sequence[Note(C4, 2), Note(C4, 2)])",
        "Track(piano, Call(m, [Note(C4, 2)]))",
    ]


def test_statement_with_too_many_calls_is_left_alone() -> None:
    # f14는 f0을 2**14번(16384) 불러 한도를 넘는다. f3은 8번이라 펼친다.
    chain = "def f0(i: Interval): Interval = i\n" + "".join(
        f"def f{n}(i: Interval): Interval = f{n - 1}(f{n - 1}(i))\n" for n in range(1, 15)
    )
    assert MAX_INLINED_CALLS < 2**14
    source = chain + "track piano = C4:4 + f14(2d)\ntrack piano = C4:4 + f3(2d)"
    lines = ast_opt(source)
    assert len(lines) == 17
    assert lines[-2:] == [
        "Track(piano, Transpose(Note(C4, 4), +Call(f14, [2d])))",
        "Track(piano, Transpose(Note(C4, 4), +2d))",
    ]
    assert run(source, Phase.IR) == run(source, Phase.IR, optimize=False)
