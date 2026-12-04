from fractions import Fraction

import pytest

from clef.check.types import Header
from clef.common.span import Span
from clef.driver import optimize_tac
from clef.eval.hir import IntervalValue, NoteEvent, Phrase
from clef.lexer.token import IntervalUnit
from clef.music.pitch import Accidental, Key, Letter, Mode
from clef.opt.algebraic import Algebraic
from clef.opt.dag import CommonSubexpression
from clef.opt.liveness import DeadCode
from clef.tac.code import Address, Instruction, Operation, TacProgram
from clef.tac.execute import execute

C4 = Phrase((NoteEvent(Fraction(0), Fraction(1), 60, False, Span(1, 1, 2)),), Fraction(1))
SYMBOLS = {str(operation): operation for operation in Operation}


def address(text: str) -> Address:
    if text == "C4":
        return C4
    if text.endswith("st"):
        return IntervalValue(int(text[:-2]), IntervalUnit.SEMITONE)
    if text.endswith("d") and text[:-1].isdigit():
        return IntervalValue(int(text[:-1]), IntervalUnit.DIATONIC)
    return int(text) if text.isdigit() else text


def instruction(line: str) -> Instruction:
    words = line.split()
    if words[0] == "track":
        return Instruction(words[1], Operation.TRACK, address(words[2]))
    if len(words) == 3:
        return Instruction(words[0], Operation.COPY, address(words[2]))
    return Instruction(words[0], SYMBOLS[words[3]], address(words[2]), address(words[4]))


def program(*lines: str) -> TacProgram:
    return TacProgram(Header(), tuple(map(instruction, lines)))


def lines(tac: TacProgram) -> list[str]:
    return str(tac).splitlines()


def test_the_helper_reads_back_what_it_prints() -> None:
    source = ["x = C4", "t1 = x + 2d", "t2 = t1 * 3", "t3 = t2 - 1st", "track piano t3"]
    assert lines(program(*source)) == ["x = 60:1", *source[1:]]


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("t1 = x * 1", "t1 = x"),
        ("t1 = x * 2", "t1 = x * 2"),
        ("t1 = x + 0d", "t1 = x"),
        ("t1 = x - 0st", "t1 = x"),
        ("t1 = x + 2d", "t1 = x + 2d"),
        ("t1 = x ++ x", "t1 = x ++ x"),
    ],
)
def test_algebraic_identities(before: str, after: str) -> None:
    assert lines(Algebraic().run(program(before))) == [after]


@pytest.mark.parametrize(
    ("second", "expected"),
    [
        ("t2 = t1 + 3d", "t2 = x + 5d"),
        ("t2 = t1 - 3d", "t2 = x - 1d"),
        ("t2 = t1 - 2d", "t2 = x"),
        ("t2 = t1 + 3st", "t2 = t1 + 3st"),
    ],
)
def test_two_transpositions_of_the_same_unit_become_one(second: str, expected: str) -> None:
    result = Algebraic().run(program("t1 = x + 2d", second))
    assert lines(result) == ["t1 = x + 2d", expected]


def test_a_chain_of_transpositions_folds_all_the_way() -> None:
    result = Algebraic().run(program("t1 = x + 1d", "t2 = t1 + 2d", "t3 = t2 + 3d"))
    assert lines(result)[-1] == "t3 = x + 6d"


def test_folding_sees_through_a_copy() -> None:
    result = Algebraic().run(program("t1 = x + 2d", "a = t1", "t2 = a + 3d"))
    assert lines(result)[-1] == "t2 = x + 5d"


def test_a_constant_note_is_transposed_at_compile_time() -> None:
    result = Algebraic().run(program("t1 = C4 + 2d", "t2 = C4 - 1st", "t3 = t1 ++ t2"))
    assert lines(result) == ["t1 = 64:1", "t2 = 59:1", "t3 = 64:1 ++ 59:1"]


def test_the_key_decides_a_diatonic_constant() -> None:
    g_major = Header(key=Key(Letter.G, Accidental.NATURAL, Mode.MAJOR))
    g4 = Phrase((NoteEvent(Fraction(0), Fraction(1), 67, False, Span(1, 1, 2)),), Fraction(1))
    tac = TacProgram(
        g_major,
        (Instruction("t1", Operation.UP, g4, IntervalValue(6, IntervalUnit.DIATONIC)),),
    )
    assert lines(Algebraic().run(tac)) == ["t1 = 78:1"]


def test_a_repeated_subexpression_becomes_a_copy() -> None:
    result = CommonSubexpression().run(
        program("t1 = x + 2d", "t2 = x + 2d", "t3 = t1 ++ t2", "track piano t3")
    )
    assert lines(result) == ["t1 = x + 2d", "t2 = t1", "t3 = t1 ++ t1", "track piano t3"]


def test_names_copied_from_the_same_node_count_as_the_same_operand() -> None:
    result = CommonSubexpression().run(
        program("t1 = x * 2", "a = t1", "t2 = a + 2d", "b = t1", "t3 = b + 2d", "track piano t3")
    )
    assert lines(result) == [
        "t1 = x * 2",
        "a = t1",
        "t2 = t1 + 2d",
        "b = t1",
        "t3 = t2",
        "track piano t2",
    ]


def test_different_operations_or_operands_are_different_nodes() -> None:
    source = [
        "t1 = x + 2d",
        "t2 = x - 2d",
        "t3 = x + 2st",
        "t4 = y + 2d",
        "t5 = x ++ y",
        "t6 = y ++ x",
    ]
    assert lines(CommonSubexpression().run(program(*source))) == source


def test_equal_constants_are_the_same_leaf() -> None:
    result = CommonSubexpression().run(program("t1 = C4 ++ C4", "t2 = C4 ++ C4"))
    assert lines(result) == ["t1 = 60:1 ++ 60:1", "t2 = t1"]


def test_dead_code_drops_what_nothing_uses() -> None:
    source = ["x = C4", "t1 = x * 2", "t2 = x + 2d", "a = t2", "track piano t2"]
    assert lines(DeadCode().run(program(*source))) == ["x = 60:1", "t2 = x + 2d", "track piano t2"]


def test_dead_code_follows_a_chain_of_dead_definitions() -> None:
    result = DeadCode().run(program("t1 = C4 * 2", "t2 = t1 + 2d", "t3 = t2 * 3", "track piano C4"))
    assert lines(result) == ["track piano 60:1"]


def test_dead_code_keeps_every_track() -> None:
    source = ["t1 = C4 * 2", "track piano t1", "track bass t1"]
    assert lines(DeadCode().run(program(*source))) == ["t1 = 60:1 * 2", *source[1:]]


def test_a_program_without_tracks_has_no_live_code() -> None:
    assert DeadCode().run(program("t1 = C4 * 2", "a = t1")).code == ()


def test_the_passes_work_together() -> None:
    tac = program(
        "t1 = C4 ++ C4",
        "m1 = t1",
        "t2 = m1 + 2d",
        "t3 = t2 + 3d",
        "t4 = m1 + 5d",
        "unused = t4",
        "t5 = t3 ++ t4",
        "t6 = t5 * 1",
        "track piano t6",
    )
    optimized = optimize_tac(tac, optimize=True)
    assert lines(optimized) == [
        "t1 = 60:1 ++ 60:1",
        "t3 = t1 + 5d",
        "t5 = t3 ++ t3",
        "track piano t5",
    ]
    assert execute(optimized) == execute(tac)
    assert optimize_tac(tac, optimize=False) == tac
