from dataclasses import dataclass, field
from fractions import Fraction
from typing import override

from clef.check.types import Header
from clef.common.span import Span
from clef.lexer.token import IntervalUnit


@dataclass(frozen=True, slots=True)
class NoteEvent:
    """음 하나. start와 duration은 온음표가 1이고 span은 이 음을 만든 소스 자리

    Example:
        C4:2~ (unit 1/4) -> note 0 1/2 60 tie
    """

    start: Fraction
    duration: Fraction
    pitch: int
    tie: bool
    # span은 오류 메시지의 위치용이라 == 비교에서는 뺌
    span: Span = field(compare=False)

    @override
    def __str__(self) -> str:
        """HIR 한 줄

        >>> str(NoteEvent(Fraction(0), Fraction(1, 4), 60, True, Span(1, 1, 3)))
        'note 0 1/4 60 tie'
        """
        tie = " tie" if self.tie else ""
        return f"note {self.start} {self.duration} {self.pitch}{tie}"


@dataclass(frozen=True, slots=True)
class RestEvent:
    """쉼표 하나

    Example:
        _:2 (unit 1/4) -> rest 0 1/2
    """

    start: Fraction
    duration: Fraction
    span: Span = field(compare=False)

    @override
    def __str__(self) -> str:
        """HIR 한 줄

        >>> str(RestEvent(Fraction(1, 4), Fraction(1, 4), Span(1, 1, 2)))
        'rest 1/4 1/4'
        """
        return f"rest {self.start} {self.duration}"


type Event = NoteEvent | RestEvent


@dataclass(frozen=True, slots=True)
class IntervalValue:
    """Interval 타입의 값

    Example:
        2d -> IntervalValue(2, IntervalUnit.DIATONIC)
    """

    size: int
    unit: IntervalUnit


@dataclass(frozen=True, slots=True)
class Phrase:
    """Note나 Phrase 타입의 값. event의 start는 phrase의 처음이 0

    Example:
        C4 E4 (unit 1/4) -> event 2개, length 1/2
    """

    events: tuple[Event, ...]
    length: Fraction


type Value = int | IntervalValue | Phrase


@dataclass(frozen=True, slots=True)
class HirTrack:
    """track 하나의 event

    Example:
        track piano = C4 -> "track piano channel 0\\nnote 0 1/4 60"
    """

    instrument: str
    channel: int
    events: tuple[Event, ...]

    @override
    def __str__(self) -> str:
        """머리 줄과 event마다 한 줄"""
        head = f"track {self.instrument} channel {self.channel}"
        return "\n".join([head, *map(str, self.events)])


@dataclass(frozen=True, slots=True)
class HirProgram:
    """high-level IR. 시간이 분수이고 tie와 쉼표가 남아 있음

    Example:
        show.py hir song.clef
    """

    header: Header
    tracks: tuple[HirTrack, ...]

    @override
    def __str__(self) -> str:
        """track을 차례로 이어 붙임"""
        return "\n".join(map(str, self.tracks))
