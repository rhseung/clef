from fractions import Fraction
from pathlib import Path
from typing import ClassVar

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from clef import ast
from clef.check.checker import Checker
from clef.common.span import SourceFile, Span
from clef.diagnostics import DiagnosticBag
from clef.driver import Phase, build_pipeline, evaluate_hir, optimize_ast, optimize_hir
from clef.eval.hir import Event, NoteEvent, RestEvent
from clef.lexer.lexer import lex
from clef.opt.hir import merge_rests
from clef.opt.passes import map_children, run_passes
from clef.parser.parser import parse_program

ROOT = Path(__file__).parents[2]
SPAN = Span(1, 1, 2)
Q = Fraction(1, 4)
HEAD = "track piano channel 0\n"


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


def run(text: str, stage: str | Phase, *, optimize: bool = True) -> tuple[str | None, list[str]]:
    bag = DiagnosticBag()
    output = run_stage(text, stage, bag, optimize=optimize)
    return output, [f"t.clef:{d}" for d in bag]


def rest(start: int, length: int = 1) -> RestEvent:
    return RestEvent(start * Q, length * Q, SPAN)


def note(start: int, length: int = 1) -> NoteEvent:
    return NoteEvent(start * Q, length * Q, 60, False, SPAN)


def lines(events: list[Event]) -> list[str]:
    return [str(e) for e in events]


# SPEC 최적화 예시: 붙임줄 병합
def test_spec_tie_merging() -> None:
    source = "track piano = C4~ C4 E4:2"
    assert run(source, "hir")[0] == (HEAD + "note 0 1/4 60 tie\nnote 1/4 1/4 60\nnote 1/2 1/2 64\n")
    assert run(source, "hir-opt")[0] == HEAD + "note 0 1/2 60\nnote 1/2 1/2 64\n"


# SPEC 최적화 예시: 쉼표 병합
def test_spec_rest_merging() -> None:
    source = "track piano = _ _ C4:2"
    assert run(source, "hir")[0] == HEAD + "rest 0 1/4\nrest 1/4 1/4\nnote 1/2 1/2 60\n"
    assert run(source, "hir-opt")[0] == HEAD + "rest 0 1/2\nnote 1/2 1/2 60\n"


def test_o0_still_merges_ties_but_not_rests() -> None:
    output, _ = run("track piano = C4~ C4 _ _", "hir-opt", optimize=False)
    assert output == HEAD + "note 0 1/2 60\nrest 1/2 1/4\nrest 3/4 1/4\n"
    output, _ = run("track piano = C4~ C4 _ _", "hir-opt")
    assert output == HEAD + "note 0 1/2 60\nrest 1/2 1/2\n"


def test_long_tie_chain_becomes_one_note() -> None:
    output, _ = run("track piano = C4~ C4~ C4~ C4", "hir-opt")
    assert output == HEAD + "note 0 1 60\n"


def test_merge_rests_joins_a_run_of_rests() -> None:
    assert lines(merge_rests((rest(0), rest(1), rest(2), note(3)))) == [
        "rest 0 3/4",
        "note 3/4 1/4 60",
    ]


def test_merge_rests_needs_touching_rests() -> None:
    events = (rest(0), note(1), rest(2), rest(3, 2), note(5), rest(7))
    assert lines(merge_rests(events)) == [
        "rest 0 1/4",
        "note 1/4 1/4 60",
        "rest 1/2 3/4",
        "note 5/4 1/4 60",
        "rest 7/4 1/4",
    ]


def test_merge_rests_keeps_notes_untouched() -> None:
    events = (note(0), note(1), note(1, 2))
    assert merge_rests(events) == list(events)
    assert merge_rests(()) == []


class Double:
    mandatory: ClassVar[bool] = False

    def run(self, value: int) -> int:
        return value * 2


class AddOne:
    mandatory: ClassVar[bool] = True

    def run(self, value: int) -> int:
        return value + 1


def test_run_passes_applies_passes_in_order() -> None:
    assert run_passes([Double(), AddOne()], 5, optimize=True) == 11
    assert run_passes([AddOne(), Double()], 5, optimize=True) == 12
    assert run_passes([], 5, optimize=True) == 5


def test_run_passes_runs_only_mandatory_passes_at_o0() -> None:
    assert run_passes([Double(), AddOne(), Double()], 5, optimize=False) == 6


def expr(text: str) -> ast.Expression:
    bag = DiagnosticBag()
    program = parse_program(lex(SourceFile("t.clef", f"x = {text}"), bag), bag)
    assert program is not None
    statement = program.statements[0]
    assert isinstance(statement, ast.Assign)
    return statement.expression


@pytest.mark.parametrize("source", ["C4", "_:2", "3", "2d", "m", "|"])
def test_map_children_returns_leaves_as_they_are(source: str) -> None:
    leaf = expr(source)
    assert map_children(leaf, lambda _: expr("G4")) is leaf


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("f(a, b)", "f(G4, G4)"),
        ("a b c", "G4 G4 G4"),
        ("a & b", "G4 & G4"),
        ("a*n", "G4 * G4"),
        ("[a b]:2", "[G4]:2"),
    ],
)
def test_map_children_rebuilds_each_kind_of_node(source: str, expected: str) -> None:
    assert str(map_children(expr(source), lambda _: expr("G4"))) == expected


def test_map_children_recomputes_size_and_depth() -> None:
    pair = expr("G4 G4")
    result = map_children(expr("a b c"), lambda _: pair)
    assert (result.size, result.depth) == (1 + 3 * pair.size, pair.depth + 1)


# 검증 벡터: -O0과 기본 옵션의 LIR과 진단이 같아야 하는 프로그램
M1 = "m1 = C4 E4 G4 E4\n"
SAME = [
    "def twice(p: Phrase): Phrase = p p\nm1 = C4 E4\ntrack piano = twice(m1 + 2d)",
    M1 + "track piano = m1 + 2d + 3d",
    M1 + "track piano = m1 + 3st - 3st",
    M1 + "track piano = m1 + 2d + 3st",
    "def up(p: Phrase): Phrase = p + 2d\n" + M1 + "track piano = up(m1) + 3d",
    "key A minor\ntrack piano = (A4 C5 E5 A5) + 2d - 2d",
    "track piano = C#4:4 + 2d + 3d",
    "track piano = C#4:4 + 2d - 2d",
    "def g(p: Phrase): Phrase = p p\ntrack piano = g(C#4:4 + 2d)",
    "track piano = C4~ C4 E4:2",
    "track piano = _ _ C4:2",
    "track piano = (_ _) & (_ _) C4:2",
    "track piano = C4:4 & C4:2",
    "m1 = C4",
    (ROOT / "examples/program-p.clef").read_text(encoding="utf-8"),
    (ROOT / "examples/canon.clef").read_text(encoding="utf-8"),
]


@pytest.mark.parametrize("source", SAME)
def test_o0_and_o1_give_the_same_lir_and_diagnostics(source: str) -> None:
    assert run(source, Phase.IR) == run(source, Phase.IR, optimize=False)
    # 결정성: 같은 입력을 두 번 실행해도 같다.
    assert run(source, Phase.IR) == run(source, Phase.IR)


@pytest.mark.parametrize(
    "source", ["track piano = C#4:4 + 2d + 3d", "track piano = C#4:4 + 2d - 2d"]
)
def test_folding_does_not_hide_e307(source: str) -> None:
    assert run(source, Phase.IR) == (
        None,
        ["t.clef:1:21: error[E307]: pitch C#4 is not in the C major scale (use +2st instead)"],
    )


def test_inlining_does_not_duplicate_e307() -> None:
    output, diagnostics = run(
        "def g(p: Phrase): Phrase = p p\ntrack piano = g(C#4:4 + 2d)", Phase.IR
    )
    assert output is None
    assert len(diagnostics) == 1


Interval = tuple[int, int]


def sounding(rows: list[tuple[int, Interval]]) -> dict[int, list[Interval]]:
    """음높이마다 소리가 나는 구간의 합집합"""
    spans: dict[int, list[Interval]] = {}
    for pitch, (start, end) in sorted(rows):
        merged = spans.setdefault(pitch, [])
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return spans


def hir_rows(output: str) -> list[tuple[int, Interval]]:
    rows: list[tuple[int, Interval]] = []
    for line in output.splitlines():
        if line.startswith("note"):
            start, length = (Fraction(n) * 1920 for n in line.split()[1:3])
            assert start.denominator == length.denominator == 1
            rows.append((int(line.split()[3]), (int(start), int(start + length))))
    return rows


def lir_rows(output: str) -> list[tuple[int, Interval]]:
    rows: list[tuple[int, Interval]] = []
    for line in output.splitlines()[2:]:
        tick, _, pitch, length = map(int, line.split())
        rows.append((pitch, (tick, tick + length)))
    return rows


LEAVES = ["C4", "E4:2", "B3", "F#4", "_", "_:2", "m", "|", "(C4~ C4)", "(G4:2~ G4)", "A4~"]


def extend(children: st.SearchStrategy[str]) -> st.SearchStrategy[str]:
    return st.one_of(
        st.builds("({} {})".format, children, children),
        st.builds("({} | {})".format, children, children),
        st.builds("(({}) & ({}))".format, children, children),
        st.builds("(({})*{})".format, children, st.integers(0, 3)),
        st.builds(
            "(({}) {} {}{})".format,
            children,
            st.sampled_from("+-"),
            st.integers(1, 8),
            st.sampled_from(["d", "st"]),
        ),
        st.builds("[{}]:{}".format, children, st.integers(1, 4)),
        st.builds("twice({})".format, children),
        st.builds("up({}, {}d)".format, children, st.integers(1, 3)),
        st.builds("bars({})".format, children),
    )


PRELUDE = (
    "time 1/4\n"
    "def twice(p: Phrase): Phrase = p p\n"
    "def up(p: Phrase, i: Interval): Phrase = twice(p + i - 1d) + 2st - 1st\n"
    "def bars(p: Phrase): Phrase = | p |\n"
    "m = C4 E4\n"
)


# SPEC 성질 테스트: 최적화 무관, 정렬, 소리 보존
@settings(max_examples=300, deadline=None)
@given(st.recursive(st.sampled_from(LEAVES), extend, max_leaves=8))
def test_optimization_changes_neither_lir_nor_diagnostics(body: str) -> None:
    source = f"{PRELUDE}track piano = {body}"
    optimized = run(source, Phase.IR)
    assert optimized == run(source, Phase.IR, optimize=False)
    output = optimized[0]
    if output is None:
        return
    rows = lir_rows(output)
    assert [(start, pitch) for pitch, (start, _) in rows] == sorted(
        (start, pitch) for pitch, (start, _) in rows
    )
    hir, _ = run(source, "hir", optimize=False)
    assert hir is not None
    assert sounding(hir_rows(hir)) == sounding(rows)
