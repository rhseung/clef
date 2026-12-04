from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field, replace
from fractions import Fraction
from typing import assert_never, override

from clef.check.types import Header
from clef.common.span import Span
from clef.lexer.token import IntervalUnit
from clef.music.pitch import Key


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


def shifted(events: Sequence[Event], offset: Fraction) -> list[Event]:
    """start를 offset만큼 민 event

    Example:
        note 0 1/4 60을 1/2만큼 -> note 1/2 1/4 60
    """
    return [replace(event, start=event.start + offset) for event in events]


@dataclass(frozen=True, slots=True)
class IntervalValue:
    """Interval 타입의 값

    Example:
        2d -> IntervalValue(2, IntervalUnit.DIATONIC)
    """

    size: int
    unit: IntervalUnit

    @override
    def __str__(self) -> str:
        """Clef 소스 표기

        >>> str(IntervalValue(2, IntervalUnit.DIATONIC))
        '2d'
        """
        return f"{self.size}{self.unit}"


class OutOfScaleError(Exception):
    """d로 옮기려는 음이 key의 scale에 없음. pitch가 그 음

    Example:
        C major에서 C#4 + 2d -> OutOfScaleError(61)
    """

    def __init__(self, pitch: int) -> None:
        """scale 밖의 pitch를 기억"""
        super().__init__(pitch)
        self.pitch = pitch


@dataclass(frozen=True, slots=True)
class Phrase:
    """Note나 Phrase 타입의 값. event의 start는 phrase의 처음이 0

    Example:
        C4 E4 (unit 1/4) -> event 2개, length 1/2
    """

    events: tuple[Event, ...]
    length: Fraction

    @staticmethod
    def join(phrases: Iterable[Phrase]) -> Phrase:
        """차례로 이어 붙임. 나열(m1 m2)의 뜻

        Example:
            join([C4, E4]) (unit 1/4) -> note 0 1/4 60, note 1/4 1/4 64, length 1/2
        """
        events: list[Event] = []
        offset = Fraction(0)
        # 각 phrase의 event는 0에서 시작하니까, 지금까지 붙인 길이(offset)만큼 밀어서 붙임
        for phrase in phrases:
            events.extend(shifted(phrase.events, offset))
            offset += phrase.length
        return Phrase(tuple(events), offset)

    def parallel(self, other: Phrase) -> Phrase:
        """같은 시각에서 함께 시작. m1 & m2의 뜻이고 길이는 긴 쪽

        Example:
            (C4 E4) & G3:2 -> event 3개, length 1/2
        """
        # 둘 다 0에서 시작하니까 밀 필요 없이 합치기만 함. sorted는 stable이라 같은 시각이면
        # 왼쪽 것이 먼저. 짧은 쪽에 쉼표 event를 넣지는 않고 전체 길이만 긴 쪽에 맞춤
        events = sorted((*self.events, *other.events), key=lambda event: event.start)
        return Phrase(tuple(events), max(self.length, other.length))

    def transposed(self, steps: int, unit: IntervalUnit, key: Key) -> Phrase:
        """음마다 pitch를 steps만큼 옮김. 쉼표는 그대로. scale 밖의 음을 d로 옮기면 OutOfScaleError

        Example:
            C4를 2d (C major) -> E4, C4를 2st -> D4
        """

        def move(event: Event) -> Event:
            """event 하나를 옮김"""
            match event:
                case RestEvent():
                    return event
                case NoteEvent(pitch=pitch):
                    # st는 반음 단위라 MIDI 번호에 그냥 더하면 됨. d는 scale 위에서 몇 칸인지라
                    # key가 필요하고, scale에 없는 음(C major의 C#)은 몇 번째 음인지 정할 수 없음
                    if unit is IntervalUnit.SEMITONE:
                        return replace(event, pitch=pitch + steps)
                    moved = key.shift(pitch, steps)
                    if moved is None:
                        raise OutOfScaleError(pitch)
                    return replace(event, pitch=moved)
                case _:
                    assert_never(event)

        return Phrase(tuple(map(move, self.events)), self.length)

    def repeated(self, count: int) -> Phrase:
        """count번 이어 붙임. m1 * 3의 뜻

        Example:
            (C4 E4).repeated(2) -> C4 E4 C4 E4
        """
        events: list[Event] = []
        # event가 없는 phrase는 붙일 것이 없는데 count가 10억이면 빈 loop만 10억 번 돎.
        # 그래서 건너뛰고 길이만 곱함
        if self.events:
            for index in range(count):
                events.extend(shifted(self.events, self.length * index))
        return Phrase(tuple(events), self.length * count)

    def fitted(self, target: Fraction) -> Phrase:
        """전체 길이가 target이 되게 늘이거나 줄임. group([...]:n)의 뜻

        Example:
            [C4 D4 E4]:1 (unit 1/4) -> 길이 3/4를 1/4에 맞춰서 음 하나가 1/12
        """
        # 길이가 0이면 나눌 수 없음. 소리 없이 길이만 차지
        if not self.length:
            return Phrase((), target)
        # 시작 시각과 길이에 같은 비율을 곱함. 위 예시에서는 ratio가 1/3
        ratio = target / self.length
        events = tuple(
            replace(event, start=event.start * ratio, duration=event.duration * ratio)
            for event in self.events
        )
        return Phrase(events, target)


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
