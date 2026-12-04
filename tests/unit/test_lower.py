from fractions import Fraction
from pathlib import Path

import pytest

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
from clef.eval.evaluator import TICKS_PER_QUARTER
from clef.eval.hir import HirProgram, HirTrack, NoteEvent, RestEvent
from clef.lexer.lexer import lex
from clef.lower import LirEvent, lower, ticks
from clef.parser.parser import parse_program
from clef.tac.execute import execute

ROOT = Path(__file__).parents[2]
SPAN = Span(1, 1, 2)
HEADER = "ppq 480 tempo 120 time 4/4 key C major\n"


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


def lir(text: str, *, optimize: bool = True) -> str:
    bag = DiagnosticBag()
    output = run_stage(text, Phase.IR, bag, optimize=optimize)
    assert output is not None, [str(d) for d in bag]
    return output


def body(*events: str) -> str:
    return "".join(f"{e}\n" for e in ("track piano channel 0", *events))


# SPEC 8단계 예시. 기본 헤더 줄은 SPEC처럼 생략했다.
@pytest.mark.parametrize(
    ("source", "expected"),
    [
        (
            "track piano = [C4 D4 E4]:1 G4:3",
            body("0 0 60 160", "160 0 62 160", "320 0 64 160", "480 0 67 1440"),
        ),
        (
            "track piano = (C4 E4 G4 C5) & C3:4",
            body("0 0 48 1920", "0 0 60 480", "480 0 64 480", "960 0 67 480", "1440 0 72 480"),
        ),
        ("track piano = C4 _ E4:2", body("0 0 60 480", "960 0 64 960")),
        (
            "track piano = (C4 E4)*2",
            body("0 0 60 480", "480 0 64 480", "960 0 60 480", "1440 0 64 480"),
        ),
        (
            "track piano = C4:4\ntrack bass = C2:4",
            "track piano channel 0\n0 0 60 1920\ntrack bass channel 1\n0 1 36 1920\n",
        ),
        (
            "def up(p: Phrase, i: Interval): Phrase = p + i\ntrack piano = up(C4:4, 2d)",
            body("0 0 64 1920"),
        ),
        ("track piano = C4:4 + 3st", body("0 0 63 1920")),
        ("track piano = C4:4 - 1d", body("0 0 59 1920")),
        # SPEC 최적화 절의 --phase ir 출력
        ("track piano = C4~ C4 E4:2", body("0 0 60 960", "960 0 64 960")),
        ("track piano = _ _ C4:2", body("960 0 60 960")),
    ],
)
def test_spec_lir(source: str, expected: str) -> None:
    assert lir(source) == HEADER + expected
    assert lir(source, optimize=False) == HEADER + expected


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        (
            "key G\ntrack piano = B4:4 + 2d",
            "ppq 480 tempo 120 time 4/4 key G major\n" + body("0 0 74 1920"),
        ),
        (
            "key A minor\ntrack piano = A4:4 + 2d",
            "ppq 480 tempo 120 time 4/4 key A minor\n" + body("0 0 72 1920"),
        ),
    ],
)
def test_spec_lir_with_key_header(source: str, expected: str) -> None:
    assert lir(source) == expected


# SPEC 예시: 프로그램 P의 LIR
def test_spec_program_p_lir() -> None:
    expected = HEADER + body(
        "0 0 60 480",
        "480 0 64 480",
        "960 0 67 480",
        "1440 0 64 480",
        "1920 0 64 480",
        "2400 0 67 480",
        "2880 0 71 480",
        "3360 0 67 480",
    )
    assert lir("time 4/4\nkey C\n\nm1 = C4 E4 G4 E4\ntrack piano = m1 m1+2d") == expected
    assert lir((ROOT / "examples/program-p.clef").read_text(encoding="utf-8")) == expected


def test_header_values_are_copied() -> None:
    output = lir("time 6/8\nkey F# minor\ntempo 66\nunit 1/8\ntrack piano = C#4:6")
    assert output == "ppq 480 tempo 66 time 6/8 key F# minor\n" + body("0 0 61 1440")


# 시연 곡의 요약 표
def test_canon_summary() -> None:
    output = lir((ROOT / "examples/canon.clef").read_text(encoding="utf-8"))
    head, *tracks = output.split("track ")
    assert head == "ppq 480 tempo 66 time 4/4 key D major\n"
    summary: list[tuple[str, int, int]] = []
    for track in tracks:
        name, *events = track.splitlines()
        rows = [[int(n) for n in e.split()] for e in events]
        summary.append((name, len(rows), max(r[0] + r[3] for r in rows)))
    assert summary == [
        ("cello channel 0", 24, 23040),
        ("violin channel 1", 16, 19200),
        ("flute channel 2", 8, 15360),
        ("piano channel 3", 8, 19200),
    ]


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (Fraction(0), 0),
        (Fraction(1), 1920),
        (Fraction(1, 4), 480),
        (Fraction(1, 12), 160),
        (Fraction(7, 4), 3360),
    ],
)
def test_ticks(value: Fraction, expected: int) -> None:
    assert ticks(value) == expected


def test_ppq_is_a_quarter_of_a_whole_note() -> None:
    assert TICKS_PER_QUARTER == 480
    assert ticks(Fraction(1, 4)) == TICKS_PER_QUARTER


def test_ticks_rejects_what_the_evaluator_should_have_caught() -> None:
    with pytest.raises(ValueError, match="1/28 is not a whole number of ticks"):
        ticks(Fraction(1, 28))


def test_events_sort_by_tick_channel_pitch() -> None:
    events = [LirEvent(480, 0, 60, 1), LirEvent(0, 1, 60, 1), LirEvent(0, 0, 64, 1)]
    assert sorted(events) == [events[2], events[1], events[0]]
    assert sorted([LirEvent(0, 0, 64, 1), LirEvent(0, 0, 60, 9)])[0].pitch == 60


def test_lower_drops_rests_and_sorts_notes() -> None:
    quarter = Fraction(1, 4)
    track = HirTrack(
        "bass",
        3,
        (
            RestEvent(Fraction(0), quarter, SPAN),
            NoteEvent(quarter, quarter, 67, False, SPAN),
            NoteEvent(quarter, 3 * quarter, 48, False, SPAN),
        ),
    )
    program = lower(HirProgram(Header(), (track, HirTrack("piano", 4, ()))))
    assert str(program) == (
        "ppq 480 tempo 120 time 4/4 key C major\n"
        "track bass channel 3\n480 3 48 1440\n480 3 67 480\ntrack piano channel 4"
    )


@pytest.mark.parametrize("name", ["program-p.clef", "canon.clef"])
def test_example_events_are_sorted(name: str) -> None:
    output = lir((ROOT / "examples" / name).read_text(encoding="utf-8"))
    for track in output.split("track ")[1:]:
        rows = [tuple(int(n) for n in e.split())[:3] for e in track.splitlines()[1:]]
        assert rows == sorted(rows)
