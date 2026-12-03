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
    # SPEC의 타입 표를 match로 그대로 옮긴 것. 한쪽이 이미 ERROR면 그 식은 벌써 보고한 것이라
    # None(=E201) 대신 ERROR를 돌려줌. 같은 원인으로 오류가 두 번 나오지 않게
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
    # ERROR는 어디든 통과(위와 같은 이유). Note는 음 하나짜리 Phrase로 볼 수 있어서 Phrase 자리에
    # 들어가고, 반대는 안 됨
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
