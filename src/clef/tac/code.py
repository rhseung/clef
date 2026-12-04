from collections.abc import Mapping
from dataclasses import dataclass, replace
from enum import StrEnum
from fractions import Fraction
from typing import assert_never, override

from clef.check.types import Header
from clef.eval.hir import IntervalValue, NoteEvent, Phrase, RestEvent, Value


class Operation(StrEnum):
    """instruction 하나가 하는 일. 값은 출력에 쓰는 표기

    Example:
        t1 = m1 ++ m2 -> Operation.SEQUENCE
    """

    COPY = "="
    SEQUENCE = "++"
    PARALLEL = "&"
    UP = "+"
    DOWN = "-"
    REPEAT = "*"
    FIT = "fit"
    TRACK = "track"


# address는 instruction의 operand 자리에 오는 것. str이면 이름(변수 m1이나 temporary t1)이고,
# 나머지는 constant. 이름과 달리 constant는 값이 이미 정해져 있어서 instruction 없이 그대로 씀.
# Fraction은 fit이 맞출 길이
type Address = str | Value | Fraction


def format_address(address: Address) -> str:
    """operand 하나의 표기. 음은 pitch 번호와 길이로

    >>> format_address("t1")
    't1'
    >>> format_address(IntervalValue(2, "d"))
    '2d'
    >>> format_address(Fraction(1, 4))
    '1/4'
    """
    match address:
        case str() | int() | IntervalValue() | Fraction():
            return str(address)
        case Phrase(events=(NoteEvent(duration=duration, pitch=pitch, tie=tie),)):
            return f"{pitch}:{duration}{'~' if tie else ''}"
        case Phrase(events=(RestEvent(duration=duration),)):
            return f"_:{duration}"
        case Phrase():
            # generator가 만드는 phrase constant는 음 하나, 쉼표 하나, 아니면 마디선뿐인 빈 phrase
            return "empty"
        case _:
            assert_never(address)


@dataclass(frozen=True, slots=True)
class Instruction:
    """three-address code 한 줄. result = left operation right

    Example:
        Instruction("t1", Operation.UP, "m1", IntervalValue(2, "d")) -> "t1 = m1 + 2d"
    """

    result: str
    operation: Operation
    left: Address
    right: Address | None = None

    def defines(self) -> str | None:
        """이 줄이 값을 넣는 이름(def). track은 값을 만들지 않아서 None

        Example:
            t1 = m1 + 2d -> "t1", track piano t1 -> None
        """
        return None if self.operation is Operation.TRACK else self.result

    def uses(self) -> list[str]:
        """이 줄이 읽는 이름(use). constant는 이름이 아니라서 빠짐

        Example:
            t2 = t1 ++ 60:1/4 -> ["t1"]
        """
        return [address for address in (self.left, self.right) if isinstance(address, str)]

    def renamed(self, names: Mapping[str, Address]) -> Instruction:
        """operand 중 names에 있는 이름을 그 값으로 바꾼 instruction

        Example:
            (t3 = m1 + 2d).renamed({"m1": "t2"}) -> t3 = t2 + 2d
        """

        def rename(address: Address | None) -> Address | None:
            """이름이면 names에서 찾아 바꿈"""
            return names.get(address, address) if isinstance(address, str) else address

        left = rename(self.left)
        assert left is not None
        return replace(self, left=left, right=rename(self.right))

    @override
    def __str__(self) -> str:
        """TAC 한 줄

        >>> str(Instruction("t1", Operation.REPEAT, "m1", 2))
        't1 = m1 * 2'
        >>> str(Instruction("m1", Operation.COPY, "t1"))
        'm1 = t1'
        >>> str(Instruction("piano", Operation.TRACK, "t1"))
        'track piano t1'
        """
        left = format_address(self.left)
        if self.operation is Operation.TRACK:
            return f"{self.operation} {self.result} {left}"
        if self.right is None:
            return f"{self.result} = {left}"
        return f"{self.result} = {left} {self.operation} {format_address(self.right)}"


@dataclass(frozen=True, slots=True)
class TacProgram:
    """three-address code로 쓴 program. jump가 없어서 전체가 basic block 하나

    Example:
        m1 = C4 E4, track piano = m1 + 2d ->
        "t1 = 60:1/4 ++ 64:1/4\\nm1 = t1\\nt2 = m1 + 2d\\ntrack piano t2"
    """

    header: Header
    code: tuple[Instruction, ...]

    @override
    def __str__(self) -> str:
        """instruction마다 한 줄"""
        return "\n".join(map(str, self.code))
