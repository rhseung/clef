from fractions import Fraction
from pathlib import Path

from clef.check.checker import Checker
from clef.check.types import Header
from clef.common.span import SourceFile, Span
from clef.diagnostics import DiagnosticBag
from clef.driver import (
    Analyzed,
    Phase,
    build_pipeline,
    generate_tac,
    optimize_hir,
    optimize_tac,
)
from clef.eval.hir import HirProgram, HirTrack, NoteEvent, RestEvent
from clef.lexer.lexer import lex
from clef.parser.parser import parse_program
from clef.tac.execute import execute

ROOT = Path(__file__).parents[2]
SPAN = Span(1, 1, 2)
Q = Fraction(1, 4)

# SPEC 예시: 프로그램 P의 HIR
PROGRAM_P = "time 4/4\nkey C\n\nm1 = C4 E4 G4 E4\ntrack piano = m1 m1+2d\n"
PROGRAM_P_HIR = """\
track piano channel 0
note 0 1/4 60
note 1/4 1/4 64
note 1/2 1/4 67
note 3/4 1/4 64
note 1 1/4 64
note 5/4 1/4 67
note 3/2 1/4 71
note 7/4 1/4 67
"""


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
    tac = generate_tac(Analyzed(program, checked))
    if stage == "tac":
        return f"{tac}\n"
    tac = optimize_tac(tac, optimize=optimize)
    if stage == "tac-opt":
        return f"{tac}\n"
    hir = execute(tac)
    if stage == "hir-opt":
        hir = optimize_hir(hir, optimize=optimize)
    return f"{hir}\n"


def hir(text: str, *, optimize: bool = True) -> str:
    bag = DiagnosticBag()
    output = run_stage(text, "hir", bag, optimize=optimize)
    assert output is not None, [str(d) for d in bag]
    return output


# SPEC 텍스트 출력 형식의 show hir 예시
def test_spec_text_format() -> None:
    track = HirTrack(
        "piano",
        0,
        (
            NoteEvent(Fraction(0), Q, 60, False, SPAN),
            NoteEvent(Q, Q, 64, False, SPAN),
            RestEvent(2 * Q, Q, SPAN),
            NoteEvent(3 * Q, Q, 64, True, SPAN),
        ),
    )
    assert str(HirProgram(Header(), (track,))) == (
        "track piano channel 0\nnote 0 1/4 60\nnote 1/4 1/4 64\nrest 1/2 1/4\nnote 3/4 1/4 64 tie"
    )


def test_tracks_are_joined_without_a_header_line() -> None:
    first = HirTrack("piano", 0, (NoteEvent(Fraction(0), Fraction(1), 60, False, SPAN),))
    second = HirTrack("bass", 1, ())
    assert str(HirProgram(Header(), (first, second))) == (
        "track piano channel 0\nnote 0 1 60\ntrack bass channel 1"
    )


def test_span_is_not_part_of_event_equality() -> None:
    assert NoteEvent(Q, Q, 60, False, SPAN) == NoteEvent(Q, Q, 60, False, Span(9, 9, 10))
    assert RestEvent(Q, Q, SPAN) == RestEvent(Q, Q, Span(9, 9, 10))
    assert NoteEvent(Q, Q, 60, False, SPAN) != NoteEvent(Q, Q, 60, True, SPAN)


def test_spec_program_p_hir() -> None:
    assert hir(PROGRAM_P) == PROGRAM_P_HIR
    assert hir(PROGRAM_P, optimize=False) == PROGRAM_P_HIR
    assert hir((ROOT / "examples/program-p.clef").read_text(encoding="utf-8")) == PROGRAM_P_HIR


def test_events_are_ordered_by_start() -> None:
    # 병렬의 두 구절이 시각 순으로 섞이고, 같은 시각이면 왼쪽이 앞이다.
    assert hir("track piano = (C4 E4 G4 C5) & C3:4") == (
        "track piano channel 0\n"
        "note 0 1/4 60\nnote 0 1 48\nnote 1/4 1/4 64\nnote 1/2 1/4 67\nnote 3/4 1/4 72\n"
    )


def test_repeat_and_rest_times() -> None:
    assert hir("track piano = (C4 _)*2") == (
        "track piano channel 0\nnote 0 1/4 60\nrest 1/4 1/4\nnote 1/2 1/4 60\nrest 3/4 1/4\n"
    )


def test_unit_header_scales_lengths() -> None:
    assert hir("unit 1/8\ntrack piano = C4:2 E4:6") == (
        "track piano channel 0\nnote 0 1/4 60\nnote 1/4 3/4 64\n"
    )


def test_tracks_keep_declaration_order_and_get_channels() -> None:
    assert hir("track piano = C4:4\ntrack bass = C2:4") == (
        "track piano channel 0\nnote 0 1 60\ntrack bass channel 1\nnote 0 1 36\n"
    )
