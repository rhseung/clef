from fractions import Fraction

import pytest

from clef.check.checker import Checker
from clef.common.span import SourceFile
from clef.diagnostics import DiagnosticBag
from clef.driver import (
    Analyzed,
    Phase,
    build_pipeline,
    generate_tac,
    optimize_hir,
    optimize_tac,
)
from clef.eval.evaluator import MAX_CALLS, MAX_EVENTS, Evaluator, format_length
from clef.eval.hir import HirProgram
from clef.lexer.lexer import lex
from clef.parser.parser import parse_program
from clef.tac.execute import execute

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


def run(text: str, stage: str | Phase = Phase.IR) -> tuple[str | None, list[str]]:
    bag = DiagnosticBag()
    output = run_stage(text, stage, bag, optimize=True)
    return output, [f"t.clef:{d}" for d in bag]


def evaluate(text: str) -> tuple[HirProgram, list[str]]:
    bag = DiagnosticBag()
    program = parse_program(lex(SourceFile("t.clef", text), bag), bag)
    assert program is not None
    checked = Checker(program, bag).check()
    assert not bag.has_errors
    hir = Evaluator(checked.header, checked.functions, bag).evaluate(program)
    return hir, [f"t.clef:{d}" for d in bag]


# SPEC 6단계 예시
@pytest.mark.parametrize(
    ("source", "expected"),
    [
        (
            "track piano = | C4 E4 G4 | C4 E4 G4 E4 C4 |",
            [
                "t.clef:1:26: error[E301]: measure has length 3/4, expected 4/4 (missing 1/4)",
                "t.clef:1:43: error[E301]: measure has length 5/4, expected 4/4 (1/4 too long)",
            ],
        ),
        (
            "track piano = C4 E4 G4",
            [
                "t.clef:1:15: error[E301]: track 'piano' has length 3/4, "
                "which is not a multiple of the measure length 4/4"
            ],
        ),
        (
            "m1 = [C4 D4 E4 F4 G4 A4 B4]:1\ntrack piano = m1 C4:3",
            [
                "t.clef:1:6: error[E302]: note length 1/28 is not representable "
                "at 480 ticks per quarter note"
            ],
        ),
        (
            "track piano = C9:4",
            ["t.clef:1:15: error[E303]: pitch C9 (120) is outside the range of piano (A0 to C8)"],
        ),
        (
            "track piano = C4~ D4 E4:2",
            ["t.clef:1:15: error[E304]: tie from C4 has no matching note (the next note is D4)"],
        ),
        (
            "m1 = [C4 | D4 E4]:1\ntrack piano = m1 C4:3",
            ["t.clef:1:10: error[E306]: bar lines are not allowed inside a group"],
        ),
        (
            "track piano = C#4:4 + 2d",
            ["t.clef:1:21: error[E307]: pitch C#4 is not in the C major scale (use +2st instead)"],
        ),
        (
            "track piano = C4*0",
            ["t.clef:1:18: error[E402]: repeat count must be an integer of at least 1, found 0"],
        ),
        (
            "a = C4*1000\nb = a*1000\ntrack piano = b",
            ["t.clef:2:5: error[E403]: expansion limit exceeded (more than 100000 events)"],
        ),
    ],
)
def test_spec_evaluation_errors(source: str, expected: list[str]) -> None:
    for stage in (Phase.SEMANTIC_ANALYSIS, "hir", Phase.IR):
        output, diagnostics = run(source, stage)
        assert output is None
        assert diagnostics == expected


def test_sixteenth_track_is_e305() -> None:
    source = "\n".join(["track piano = C4:4"] * 16)
    output, diagnostics = run(source)
    assert output is None
    assert diagnostics == ["t.clef:16:7: error[E305]: too many tracks (at most 15)"]


def test_fifteen_tracks_skip_channel_nine() -> None:
    hir, diagnostics = evaluate("\n".join(["track piano = C4:4"] * 15))
    assert not diagnostics
    assert [t.channel for t in hir.tracks] == [0, 1, 2, 3, 4, 5, 6, 7, 8, 10, 11, 12, 13, 14, 15]


def test_failed_track_still_takes_a_channel() -> None:
    hir, diagnostics = evaluate("track bass = C2:4\ntrack piano = C4*0\ntrack flute = C5:4")
    assert len(diagnostics) == 1
    assert "E402" in diagnostics[0]
    assert [(t.instrument, t.channel) for t in hir.tracks] == [("bass", 0), ("flute", 2)]


# SPEC 경고 예시
def test_spec_unused_and_no_track_warnings() -> None:
    output, diagnostics = run("m1 = C4")
    assert output == HEADER
    assert diagnostics == [
        "t.clef:1:1: warning[W601]: 'm1' is defined but never used",
        "t.clef:1:1: warning[W602]: no track is defined",
    ]


def test_spec_parallel_length_warning_keeps_compiling() -> None:
    output, diagnostics = run("track piano = C4:4 & C4:2", "hir")
    assert diagnostics == [
        "t.clef:1:20: warning[W603]: parallel phrases have different lengths (4/4 and 2/4), "
        "the shorter one is padded with a rest"
    ]
    # 쉼표 이벤트는 생기지 않고 길이만 긴 쪽을 따른다.
    assert output == "track piano channel 0\nnote 0 1 60\nnote 0 1/2 60\n"


# SPEC 시간 계산 예시
def test_spec_time_examples() -> None:
    assert run("track piano = C4 E4 G4 E4")[1] == []
    assert run("track piano = | C4 E4 G4 |")[1] == [
        "t.clef:1:26: error[E301]: measure has length 3/4, expected 4/4 (missing 1/4)"
    ]
    output, diagnostics = run("track piano = [C4 D4 E4]:1 C4:3", "hir")
    assert not diagnostics
    assert output is not None
    assert output.splitlines()[1:4] == ["note 0 1/12 60", "note 1/12 1/12 62", "note 1/6 1/12 64"]
    assert run("track piano = E4:/7 C4:3")[1] == [
        "t.clef:1:15: error[E302]: note length 1/28 is not representable "
        "at 480 ticks per quarter note"
    ]
    output, diagnostics = run("track piano = E4:/3 E4:/3 E4:/3 C4:3")
    assert not diagnostics
    assert output is not None
    assert output.splitlines()[2] == "0 0 64 160"


# SPEC 온음계 이조의 계산 예시
@pytest.mark.parametrize(
    ("key", "expr", "pitch"),
    [
        ("C", "C4:4 + 2d", 64),
        ("C", "D4:4 + 2d", 65),
        ("C", "G4:4 + 2d", 71),
        ("C", "C4:4 - 1d", 59),
        ("C", "C4:4 + 7d", 72),
        ("G", "B4:4 + 2d", 74),
        ("A minor", "A4:4 + 2d", 72),
        ("C", "C#4:4 + 2st", 63),
        ("C", "C4:4 - 3st", 57),
    ],
)
def test_spec_transposition_table(key: str, expr: str, pitch: int) -> None:
    output, diagnostics = run(f"key {key}\ntrack piano = {expr}", "hir")
    assert not diagnostics
    assert output == f"track piano channel 0\nnote 0 1 {pitch}\n"


def test_transposition_leaves_rests_and_times() -> None:
    output, _ = run("track piano = (C4 _ E4 _) + 2d", "hir")
    assert output == (
        "track piano channel 0\nnote 0 1/4 64\nrest 1/4 1/4\nnote 1/2 1/4 67\nrest 3/4 1/4\n"
    )


def test_e307_hint_uses_the_signed_step_and_the_key_name() -> None:
    assert run("key A minor\ntrack piano = C#5:4 - 1d")[1] == [
        "t.clef:2:21: error[E307]: pitch C#5 is not in the A minor scale (use -1st instead)"
    ]


def test_e307_is_reported_once_per_statement() -> None:
    assert len(run("track piano = (C#4 D#4 F#4 G#4) + 2d")[1]) == 1


@pytest.mark.parametrize(
    ("source", "place", "reason"),
    [
        ("track piano = C4~ D4 E4:2", "1:15", "the next note is D4"),
        ("track piano = C4~ _ E4:2", "1:15", "the next event is a rest"),
        ("track piano = E4:2 C4:2~", "1:20", "there is no next note"),
        # 체인이면 마지막 붙임줄 음을 가리킨다.
        ("track piano = C4~ C4~ D4:2", "1:19", "the next note is D4"),
    ],
)
def test_e304_reasons(source: str, place: str, reason: str) -> None:
    assert run(source)[1] == [
        f"t.clef:{place}: error[E304]: tie from C4 has no matching note ({reason})"
    ]


def test_tie_matches_any_note_of_the_same_pitch_at_that_time() -> None:
    assert run("track piano = C4~ (E4 & C4) _:2")[1] == []
    assert run("track piano = (C4~ & C4~) C4 _:2")[1] == []


def test_e303_reports_each_source_position_once() -> None:
    message = "error[E303]: pitch C9 (120) is outside the range of piano (A0 to C8)"
    assert run("track piano = C9*4")[1] == [f"t.clef:1:15: {message}"]
    assert run("track piano = (C9 C9)*2")[1] == [
        f"t.clef:1:16: {message}",
        f"t.clef:1:19: {message}",
    ]


def test_e303_uses_the_instrument_of_the_track() -> None:
    assert run("track flute = B3:4")[1] == [
        "t.clef:1:15: error[E303]: pitch B3 (59) is outside the range of flute (C4 to C7)"
    ]
    assert run("track piano = B3:4")[1] == []


def test_failed_definition_is_poison_and_its_users_are_silent() -> None:
    assert run("a = C4*0\nb = a a\ntrack piano = b b")[1] == [
        "t.clef:1:8: error[E402]: repeat count must be an integer of at least 1, found 0"
    ]
    # 중단 없이 보고만 한 마디 오류도 이름을 poison으로 만든다.
    assert run("a = C4 E4 |\nb = a a\ntrack piano = b b")[1] == [
        "t.clef:1:11: error[E301]: measure has length 2/4, expected 4/4 (missing 2/4)"
    ]


def test_evaluation_continues_after_a_failed_statement() -> None:
    source = "a = C4:/7\nb = a a\nc = [C4 | D4]:1\ntrack piano = b c\ntrack flute = C1:4"
    assert [d.split(": ")[1] for d in run(source)[1]] == [
        "error[E302]",
        "error[E306]",
        "error[E303]",
    ]


def test_function_body_is_evaluated_only_when_called() -> None:
    body = "def bad(p: Phrase): Phrase = p*0\n"
    assert run(body + "track piano = C4:4")[1] == [
        "t.clef:1:5: warning[W601]: 'bad' is defined but never used"
    ]
    assert run(body + "track piano = bad(C4:4)")[1] == [
        "t.clef:1:32: error[E402]: repeat count must be an integer of at least 1, found 0"
    ]


def test_function_body_reads_globals_and_parameters_shadow_them() -> None:
    source = "p = C4 E4\ndef g(): Phrase = p p\ndef h(p: Phrase): Phrase = p\n"
    hir, _ = evaluate(source + "track piano = g()\ntrack piano = h(G4:4)")
    assert [str(e) for e in hir.tracks[0].events] == [
        "note 0 1/4 60",
        "note 1/4 1/4 64",
        "note 1/2 1/4 60",
        "note 3/4 1/4 64",
    ]
    assert [str(e) for e in hir.tracks[1].events] == ["note 0 1 67"]


def test_event_limit_boundary() -> None:
    assert MAX_EVENTS == 100_000
    assert run(f"a = C4*{MAX_EVENTS}\ntrack piano = a", Phase.SEMANTIC_ANALYSIS)[1] == []
    assert run(f"a = C4*{MAX_EVENTS + 1}\ntrack piano = a", Phase.SEMANTIC_ANALYSIS)[1] == [
        "t.clef:1:5: error[E403]: expansion limit exceeded (more than 100000 events)"
    ]


def test_event_limit_in_sequence_and_parallel() -> None:
    assert "E403" in run("a = C4*60000\ntrack piano = a a")[1][0]
    assert "E403" in run("a = C4*60000\ntrack piano = a & a")[1][0]


def test_call_limit_without_events() -> None:
    # f17은 f0을 2**17번(131072) 부른다. 이벤트는 하나도 늘지 않는다.
    chain = "def f0(i: Interval): Interval = i\n" + "".join(
        f"def f{n}(i: Interval): Interval = f{n - 1}(f{n - 1}(i))\n" for n in range(1, 18)
    )
    assert MAX_CALLS < 2**17
    diagnostics = run(chain + "track piano = C4:4 + f17(2d)", Phase.SEMANTIC_ANALYSIS)[1]
    assert len(diagnostics) == 1
    assert diagnostics[0].endswith("error[E403]: expansion limit exceeded (more than 100000 calls)")


def test_bar_checks_are_local_to_a_sequence() -> None:
    # 맨 앞, 연속한 마디선, 마지막 마디선 뒤는 검사하지 않는다.
    assert run("track piano = | | C4:4 | | C4:4")[1] == []
    # 괄호 안의 나열은 자기 시작을 마디의 시작으로 본다.
    assert run("track piano = C4:2 (C4:4 | C4:2) C4:4")[1] == []
    assert run("track piano = C4:2 C4:4 | C4:2 C4:4")[1] == [
        "t.clef:1:25: error[E301]: measure has length 6/4, expected 4/4 (2/4 too long)"
    ]


def test_bars_of_a_variable_are_checked_where_it_is_defined() -> None:
    assert run("a = | C4:4 |\ntrack piano = C4:2 a C4:2")[1] == []


def test_measure_length_follows_the_time_signature() -> None:
    source = "time 6/8\nunit 1/8\ntrack piano = | C4 E4 G4 C4 E4 | C4:6 |"
    assert run(source)[1] == [
        "t.clef:3:32: error[E301]: measure has length 5/8, expected 6/8 (missing 1/8)"
    ]
    assert run("time 3/4\ntrack piano = | C4 E4 G4 | C4:3 |")[1] == []


def test_group_scales_starts_and_durations() -> None:
    output, diagnostics = run("track piano = [C4:3 D4]:1 C4:3", "hir")
    assert not diagnostics
    assert output == "track piano channel 0\nnote 0 3/16 60\nnote 3/16 1/16 62\nnote 1/4 3/4 60\n"


def test_group_tick_check_waits_for_the_outermost_group() -> None:
    # 안쪽 묶음의 1/28은 바깥 묶음이 7배로 늘려 1/4이 되므로 통과한다.
    assert run("track piano = [[C4 D4 E4 F4 G4 A4 B4]:1]:7 C4")[1] == []
    assert run("track piano = [C4 [D4 E4 F4]:1 G4]:2 C4:2")[1] == [
        "t.clef:1:15: error[E302]: note length 1/18 is not representable "
        "at 480 ticks per quarter note"
    ]


def test_bar_inside_a_called_body_is_not_e306() -> None:
    source = "def m(p: Phrase): Phrase = | p p |\ntrack piano = [m(C4:2)]:4"
    assert run(source)[1] == []
    assert "E306" in run("def m(p: Phrase): Phrase = p p\ntrack piano = [m(C4 | E4)]:4")[1][0]


def test_repeat_of_an_empty_phrase_does_not_loop() -> None:
    output, diagnostics = run("a = C4:4 |\nb = (|)*1000000000\ntrack piano = a b")
    assert not diagnostics
    assert output == HEADER + "track piano channel 0\n0 0 60 1920\n"


@pytest.mark.parametrize(
    ("length", "denominator", "expected"),
    [
        (Fraction(3, 4), 4, "3/4"),
        (Fraction(1), 4, "4/4"),
        (Fraction(5, 8), 8, "5/8"),
        (Fraction(1, 28), 4, "1/28"),
        (Fraction(1, 8), 4, "1/8"),
    ],
)
def test_format_length(length: Fraction, denominator: int, expected: str) -> None:
    assert format_length(length, denominator) == expected
