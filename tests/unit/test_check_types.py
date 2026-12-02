from fractions import Fraction
from itertools import product

import pytest

from clef.ast import Type
from clef.check.types import C_MAJOR, Header, Operator, accepts, result_type

N, P, INT, V, E = Type.NOTE, Type.PHRASE, Type.INT, Type.INTERVAL, Type.ERROR
VALUES = (N, P, INT, V)

# SPEC "연산자별 타입 규칙" 표. 여기에 없는 (연산자, 왼쪽, 오른쪽)은 모두 E201이다.
TABLE: dict[tuple[Operator, Type, Type], Type] = {
    **{(Operator.SEQUENCE, left, right): P for left in (N, P) for right in (N, P)},
    **{(Operator.PARALLEL, left, right): P for left in (N, P) for right in (N, P)},
    (Operator.TRANSPOSE, N, V): N,
    (Operator.TRANSPOSE, P, V): P,
    (Operator.REPEAT, N, INT): P,
    (Operator.REPEAT, P, INT): P,
}


@pytest.mark.parametrize(("op", "left", "right"), list(product(Operator, VALUES, VALUES)))
def test_operator_table_is_exactly_the_spec_table(op: Operator, left: Type, right: Type) -> None:
    assert result_type(op, left, right) == TABLE.get((op, left, right))


def test_table_has_twelve_valid_rows() -> None:
    valid = [row for row in product(Operator, VALUES, VALUES) if result_type(*row) is not None]
    assert len(valid) == len(TABLE) == 12


@pytest.mark.parametrize(("op", "other"), list(product(Operator, (*VALUES, E))))
def test_error_operand_gives_error_instead_of_a_new_e201(op: Operator, other: Type) -> None:
    assert result_type(op, E, other) is E
    assert result_type(op, other, E) is E


@pytest.mark.parametrize(
    ("op", "left", "right", "expected"),
    [
        (Operator.TRANSPOSE, N, V, N),  # C4 + 2d
        (Operator.TRANSPOSE, P, V, P),  # m1 + 2d
        (Operator.REPEAT, P, INT, P),  # m1 * 2
        (Operator.REPEAT, N, INT, P),  # C4 * 2는 Note가 아니라 Phrase
        (Operator.TRANSPOSE, N, N, None),  # C4 + C4
        (Operator.TRANSPOSE, V, V, None),  # 2d + 2d
        (Operator.TRANSPOSE, N, INT, None),
        (Operator.REPEAT, N, V, None),
        (Operator.REPEAT, INT, INT, None),
        (Operator.PARALLEL, V, N, None),
        (Operator.SEQUENCE, N, V, None),  # C4 2d
    ],
)
def test_spec_type_examples(op: Operator, left: Type, right: Type, expected: Type | None) -> None:
    assert result_type(op, left, right) == expected


@pytest.mark.parametrize(("expected", "actual"), list(product(VALUES, VALUES)))
def test_accepts_is_equality_plus_note_as_phrase(expected: Type, actual: Type) -> None:
    allowed = expected is actual or (expected is P and actual is N)
    assert accepts(expected, actual) is allowed


def test_phrase_is_not_accepted_as_note() -> None:
    assert accepts(P, N)
    assert not accepts(N, P)


@pytest.mark.parametrize("expected", [*VALUES, E])
def test_error_type_is_accepted_everywhere(expected: Type) -> None:
    assert accepts(expected, E)


@pytest.mark.parametrize("actual", VALUES)
def test_nothing_but_error_is_accepted_as_error(actual: Type) -> None:
    assert not accepts(E, actual)


def test_op_values_are_the_operator_symbols() -> None:
    assert [str(op) for op in Operator] == ["sequence", "&", "+", "*"]


def test_header_defaults() -> None:
    header = Header()
    assert (header.time_numerator, header.time_denominator) == (4, 4)
    assert header.key == C_MAJOR
    assert header.tempo == 120
    assert header.unit == Fraction(1, 4)
    assert str(C_MAJOR) == "C major"


@pytest.mark.parametrize(
    ("numerator", "denominator", "expected"),
    [(4, 4, Fraction(1)), (3, 4, Fraction(3, 4)), (6, 8, Fraction(3, 4)), (2, 2, Fraction(1))],
)
def test_measure_length(numerator: int, denominator: int, expected: Fraction) -> None:
    header = Header(time_numerator=numerator, time_denominator=denominator)
    assert header.measure == expected
