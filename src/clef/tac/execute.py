from fractions import Fraction
from typing import assert_never

from clef.eval.hir import HirProgram, HirTrack, IntervalValue, Phrase, Value
from clef.music.instruments import channel_for
from clef.tac.code import Address, Operation, TacProgram


def execute(tac: TacProgram) -> HirProgram:
    """TAC를 위에서부터 한 줄씩 실행해서 track마다 event를 만듦

    Example:
        t1 = 60:1/4 ++ 64:1/4, track piano t1
        -> track piano channel 0, note 0 1/4 60, note 1/4 1/4 64
    """
    # 이름 -> 값. jump가 없어서 위에서 아래로 한 번만 내려가면 되고, 이름을 쓰는 줄보다
    # 값을 넣는 줄이 항상 위에 있음
    values: dict[str, Value | Fraction] = {}
    tracks: list[HirTrack] = []

    def value_of(address: Address | None) -> Value | Fraction | None:
        """이름이면 values에서 꺼내고 constant면 그대로"""
        return values[address] if isinstance(address, str) else address

    for instruction in tac.code:
        left = value_of(instruction.left)
        right = value_of(instruction.right)
        # 타입은 의미 분석이 확인했음. 아래 assert는 pyrefly(type checker)에게 타입을 알려 주는 용도
        match instruction.operation:
            case Operation.COPY:
                assert left is not None
                values[instruction.result] = left
            case Operation.SEQUENCE:
                assert isinstance(left, Phrase)
                assert isinstance(right, Phrase)
                values[instruction.result] = Phrase.join((left, right))
            case Operation.PARALLEL:
                assert isinstance(left, Phrase)
                assert isinstance(right, Phrase)
                values[instruction.result] = left.parallel(right)
            case Operation.UP | Operation.DOWN:
                assert isinstance(left, Phrase)
                assert isinstance(right, IntervalValue)
                steps = right.size if instruction.operation is Operation.UP else -right.size
                values[instruction.result] = left.transposed(steps, right.unit, tac.header.key)
            case Operation.REPEAT:
                assert isinstance(left, Phrase)
                assert isinstance(right, int)
                values[instruction.result] = left.repeated(right)
            case Operation.FIT:
                assert isinstance(left, Phrase)
                assert isinstance(right, Fraction)
                values[instruction.result] = left.fitted(right)
            case Operation.TRACK:
                assert isinstance(left, Phrase)
                # track을 쓴 순서대로 MIDI channel을 줌. 개수는 의미 분석이 E305로 확인했음
                channel = channel_for(len(tracks))
                assert channel is not None
                tracks.append(HirTrack(instruction.result, channel, left.events))
            case _:
                assert_never(instruction.operation)
    return HirProgram(tac.header, tuple(tracks))
