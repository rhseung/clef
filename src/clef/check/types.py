from dataclasses import dataclass
from enum import StrEnum
from fractions import Fraction

from clef.ast import Type
from clef.music.pitch import Accidental, Key, Letter, Mode


class Operator(StrEnum):
    """타입 규칙이 있는 연산. 값은 진단에 쓰는 표기

    Example:
        m1 & m2 -> Operator.PARALLEL
    """

    SEQUENCE = "sequence"
    PARALLEL = "&"
    TRANSPOSE = "+"
    REPEAT = "*"


def result_type(operator: Operator, left: Type, right: Type) -> Type | None:
    """SPEC의 연산자 타입 표. 표에 없으면 None(E201)

    >>> result_type(Operator.TRANSPOSE, Type.NOTE, Type.INTERVAL)
    <Type.NOTE: 'Note'>
    >>> result_type(Operator.TRANSPOSE, Type.NOTE, Type.NOTE) is None
    True
    """
    match operator, left, right:
        case (_, Type.ERROR, _) | (_, _, Type.ERROR):
            return Type.ERROR
        case (
            (Operator.SEQUENCE | Operator.PARALLEL),
            (Type.NOTE | Type.PHRASE),
            (Type.NOTE | Type.PHRASE),
        ):
            return Type.PHRASE
        case Operator.TRANSPOSE, Type.NOTE, Type.INTERVAL:
            return Type.NOTE
        case Operator.TRANSPOSE, Type.PHRASE, Type.INTERVAL:
            return Type.PHRASE
        case Operator.REPEAT, (Type.NOTE | Type.PHRASE), Type.INT:
            return Type.PHRASE
        case _:
            return None


def accepts(expected: Type, actual: Type) -> bool:
    """actual을 expected 자리에 쓸 수 있는지. Note는 Phrase 자리에 들어감

    >>> accepts(Type.PHRASE, Type.NOTE)
    True
    >>> accepts(Type.NOTE, Type.PHRASE)
    False
    """
    return actual in (expected, Type.ERROR) or (expected is Type.PHRASE and actual is Type.NOTE)


C_MAJOR = Key(Letter.C, Accidental.NATURAL, Mode.MAJOR)


@dataclass(frozen=True, slots=True)
class Header:
    """확정한 header. 안 쓴 것은 기본값

    Example:
        header 없음 -> 4/4, C major, tempo 120, unit 1/4
    """

    time_numerator: int = 4
    time_denominator: int = 4
    key: Key = C_MAJOR
    tempo: int = 120
    unit: Fraction = Fraction(1, 4)

    @property
    def measure(self) -> Fraction:
        """한 마디의 길이. 온음표가 1

        Example:
            time 3/4 -> 3/4
        """
        return Fraction(self.time_numerator, self.time_denominator)
