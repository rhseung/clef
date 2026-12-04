from fractions import Fraction
from pathlib import Path

import pytest

from clef.check.checker import Checker
from clef.common.span import SourceFile, Span
from clef.diagnostics import DiagnosticBag
from clef.driver import Analyzed, generate_tac
from clef.eval.evaluator import Evaluator
from clef.eval.hir import IntervalValue, NoteEvent, Phrase, RestEvent
from clef.lexer.lexer import lex
from clef.lexer.token import IntervalUnit
from clef.parser.parser import parse_program
from clef.tac.code import Instruction, Operation, format_address
from clef.tac.execute import execute

SPAN = Span(1, 1, 1)
TWO_STEPS = IntervalValue(2, IntervalUnit.DIATONIC)
ROOT = Path(__file__).parents[2]


def analyze(text: str) -> Analyzed:
    source = SourceFile("t.clef", text)
    bag = DiagnosticBag()
    program = parse_program(lex(source, bag), bag)
    assert program is not None
    checked = Checker(program, bag).check()
    Evaluator(checked.header, checked.functions, bag).evaluate(program)
    assert not bag.has_errors, [str(d) for d in bag]
    return Analyzed(program, checked)


def tac(text: str) -> list[str]:
    return str(generate_tac(analyze(text))).splitlines()


def note(pitch: int, duration: Fraction, *, tie: bool = False) -> Phrase:
    return Phrase((NoteEvent(Fraction(0), duration, pitch, tie, SPAN),), duration)


@pytest.mark.parametrize(
    ("address", "expected"),
    [
        ("t1", "t1"),
        (3, "3"),
        (TWO_STEPS, "2d"),
        (IntervalValue(3, IntervalUnit.SEMITONE), "3st"),
        (Fraction(3, 4), "3/4"),
        (note(60, Fraction(1, 4)), "60:1/4"),
        (note(60, Fraction(1, 2), tie=True), "60:1/2~"),
        (Phrase((RestEvent(Fraction(0), Fraction(1, 4), SPAN),), Fraction(1, 4)), "_:1/4"),
        (Phrase((), Fraction(0)), "empty"),
    ],
)
def test_format_address(
    address: str | int | IntervalValue | Fraction | Phrase, expected: str
) -> None:
    assert format_address(address) == expected


@pytest.mark.parametrize(
    ("instruction", "expected"),
    [
        (Instruction("t1", Operation.SEQUENCE, "m1", "m2"), "t1 = m1 ++ m2"),
        (Instruction("t1", Operation.PARALLEL, "m1", "m2"), "t1 = m1 & m2"),
        (Instruction("t1", Operation.UP, "m1", TWO_STEPS), "t1 = m1 + 2d"),
        (Instruction("t1", Operation.DOWN, "m1", TWO_STEPS), "t1 = m1 - 2d"),
        (Instruction("t1", Operation.REPEAT, "m1", 3), "t1 = m1 * 3"),
        (Instruction("t1", Operation.FIT, "m1", Fraction(1, 4)), "t1 = m1 fit 1/4"),
        (Instruction("m1", Operation.COPY, "t1"), "m1 = t1"),
        (Instruction("piano", Operation.TRACK, "t1"), "track piano t1"),
    ],
)
def test_instruction_prints_one_line(instruction: Instruction, expected: str) -> None:
    assert str(instruction) == expected


def test_defines_and_uses() -> None:
    add = Instruction("t2", Operation.SEQUENCE, "t1", note(60, Fraction(1, 4)))
    assert add.defines() == "t2"
    assert add.uses() == ["t1"]
    track = Instruction("piano", Operation.TRACK, "t2")
    assert track.defines() is None
    assert track.uses() == ["t2"]
    assert Instruction("t1", Operation.REPEAT, "m1", 2).uses() == ["m1"]


def test_renamed_replaces_only_the_operands() -> None:
    before = Instruction("t3", Operation.SEQUENCE, "m1", "t1")
    after = before.renamed({"m1": "t2", "t3": "t9", "t1": note(60, Fraction(1, 4))})
    assert str(after) == "t3 = t2 ++ 60:1/4"
    assert before.renamed({}) == before


def test_literals_are_constants_and_need_no_instruction() -> None:
    assert tac("track piano = C4:4") == ["track piano 60:1"]
    assert tac("unit 1/8\ntrack piano = C#4:8") == ["track piano 61:1"]


def test_a_sequence_becomes_a_chain_of_two_operand_instructions() -> None:
    assert tac("track piano = C4 E4 G4:2") == [
        "t1 = 60:1/4 ++ 64:1/4",
        "t2 = t1 ++ 67:1/2",
        "track piano t2",
    ]


def test_an_assignment_copies_the_temporary_into_the_variable() -> None:
    assert tac("m1 = C4:2 E4:2\ntrack piano = m1") == [
        "t1 = 60:1/2 ++ 64:1/2",
        "m1 = t1",
        "track piano m1",
    ]


def test_children_come_before_the_parent() -> None:
    assert tac("m1 = C4:4\ntrack piano = (m1 + 2d) * 2 & m1 * 2") == [
        "m1 = 60:1",
        "t1 = m1 + 2d",
        "t2 = t1 * 2",
        "t3 = m1 * 2",
        "t4 = t2 & t3",
        "track piano t4",
    ]


def test_down_and_semitones() -> None:
    assert tac("m1 = C4:4\ntrack piano = m1 - 3st")[1] == "t1 = m1 - 3st"


def test_a_group_fits_its_body_into_an_absolute_length() -> None:
    assert tac("track piano = [C4 D4 E4]:1 G4:3") == [
        "t1 = 60:1/4 ++ 62:1/4",
        "t2 = t1 ++ 64:1/4",
        "t3 = t2 fit 1/4",
        "t4 = t3 ++ 67:3/4",
        "track piano t4",
    ]


def test_bar_lines_are_dropped() -> None:
    assert tac("track piano = | C4:2 E4:2 | G4:4 |") == [
        "t1 = 60:1/2 ++ 64:1/2",
        "t2 = t1 ++ 67:1",
        "track piano t2",
    ]


def test_calls_are_expanded_with_the_arguments_in_place_of_the_parameters() -> None:
    source = (
        "def twice(p: Phrase): Phrase = p p\n"
        "def up(p: Phrase, i: Interval): Phrase = p + i\n"
        "m1 = C4:2\n"
        "track piano = twice(up(m1, 2d))"
    )
    assert tac(source) == ["m1 = 60:1/2", "t1 = m1 + 2d", "t2 = t1 ++ t1", "track piano t2"]


def test_a_parameter_shadows_a_global_of_the_same_name() -> None:
    source = "p = C4:2\ndef twice(p: Phrase): Phrase = p p\ntrack piano = twice(E4:2) p p"
    assert tac(source) == [
        "p = 60:1/2",
        "t1 = 64:1/2 ++ 64:1/2",
        "t2 = t1 ++ p",
        "t3 = t2 ++ p",
        "track piano t3",
    ]


def test_int_and_interval_variables_are_copied_too() -> None:
    assert tac("n = 2\ni = 3st\ntrack piano = (C4:2 + i) * n") == [
        "n = 2",
        "i = 3st",
        "t1 = 60:1/2 + i",
        "t2 = t1 * n",
        "track piano t2",
    ]


def test_temporaries_avoid_the_names_of_variables() -> None:
    assert tac("t1 = C4:2\ntrack piano = t1 t1") == [
        "t1 = 60:1/2",
        "t2 = t1 ++ t1",
        "track piano t2",
    ]


def test_execute_gives_each_track_its_channel() -> None:
    hir = execute(generate_tac(analyze("track piano = C4:4\ntrack bass = C2:4")))
    assert str(hir) == "track piano channel 0\nnote 0 1 60\ntrack bass channel 1\nnote 0 1 36"


PROGRAMS = [
    "track piano = C4 E4 G4:2",
    "track piano = [C4 D4 E4]:1 G4:3",
    "track piano = (C4 E4 G4 C5) & C3:4",
    "track piano = C4 _ E4:2",
    "track piano = (C4 E4)*2",
    "track piano = C4:2~ C4:2",
    "key G\ntrack piano = (G4 A4 B4 D5) + 2d",
    "key A minor\ntrack piano = (A4 B4 C5 E5) - 1d",
    "track piano = (C4 E4) + 3st (C4 E4) - 3st",
    "track piano = [[C4 D4]:1 E4]:2 G4:2",
    "n = 2\ni = 2d\ndef f(p: Phrase, k: Int, j: Interval): Phrase = (p + j) * k\n"
    "track piano = f(C4 E4, n, i)",
    "def twice(p: Phrase): Phrase = p p\nm1 = C4 E4\ntrack piano = twice(m1 + 2d)\n"
    "track bass = twice(twice(C2))",
    *(path.read_text(encoding="utf-8") for path in sorted(ROOT.glob("examples/*.clef"))),
    *(
        path.read_text(encoding="utf-8")
        for path in sorted(ROOT.glob("examples/demo/*/*.clef"))
        if path.stem != "error" and path.parent.name in ("sema", "ir")
    ),
]


@pytest.mark.parametrize("text", PROGRAMS)
def test_executing_the_tac_gives_the_events_the_evaluator_gives(text: str) -> None:
    analyzed = analyze(text)
    checked = analyzed.checked
    expected = Evaluator(checked.header, checked.functions, DiagnosticBag()).evaluate(
        analyzed.program
    )
    assert execute(generate_tac(analyzed)) == expected
