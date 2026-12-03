from dataclasses import dataclass
from fractions import Fraction
from typing import override

from clef.check.types import Header
from clef.eval.evaluator import TICKS_PER_QUARTER, TICKS_PER_WHOLE
from clef.eval.hir import HirProgram, HirTrack, NoteEvent


@dataclass(frozen=True, order=True, slots=True)
class LirEvent:
    """MIDI note 하나. field 순서가 정렬 순서

    Example:
        C4 한 박 -> "0 0 60 480" (tick, channel, pitch, duration)
    """

    # order=True라서 (tick, channel, pitch, duration) tuple처럼 비교됨. sorted만 부르면 시각 순
    tick: int
    channel: int
    pitch: int
    duration: int

    @override
    def __str__(self) -> str:
        """LIR 한 줄

        >>> str(LirEvent(480, 0, 64, 480))
        '480 0 64 480'
        """
        return f"{self.tick} {self.channel} {self.pitch} {self.duration}"


@dataclass(frozen=True, slots=True)
class LirTrack:
    """track 하나의 event. 시각 순

    Example:
        "track piano channel 0\\n0 0 60 480"
    """

    instrument: str
    channel: int
    events: tuple[LirEvent, ...]

    @override
    def __str__(self) -> str:
        """머리 줄과 event마다 한 줄"""
        head = f"track {self.instrument} channel {self.channel}"
        return "\n".join([head, *map(str, self.events)])


@dataclass(frozen=True, slots=True)
class LirProgram:
    """low-level IR. 시간이 정수 tick이고 tie와 쉼표가 없음

    Example:
        ./run.sh --phase ir song.clef
    """

    header: Header
    tracks: tuple[LirTrack, ...]

    @override
    def __str__(self) -> str:
        """header 한 줄과 track들

        Example:
            "ppq 480 tempo 120 time 4/4 key C major\\ntrack piano channel 0\\n..."
        """
        header = self.header
        head = (
            f"ppq {TICKS_PER_QUARTER} tempo {header.tempo} "
            f"time {header.time_numerator}/{header.time_denominator} key {header.key}"
        )
        return "\n".join([head, *map(str, self.tracks)])


def ticks(value: Fraction) -> int:
    """온음표가 1인 길이를 tick으로

    >>> ticks(Fraction(1, 4))
    480
    """
    scaled = value * TICKS_PER_WHOLE
    # Evaluator가 E302로 막기 때문에 원래는 여기 올 수 없음. 그래도 왔다면 compiler의 bug니까
    # 조용히 반올림하지 않고 죽게 함
    if scaled.denominator != 1:
        raise ValueError(f"{value} is not a whole number of ticks")
    return scaled.numerator


def _lower_track(track: HirTrack) -> LirTrack:
    """쉼표를 버리고 (tick, channel, pitch) 순으로 정렬"""
    # LIR에는 "언제, 어떤 음이, 얼마나"만 있으면 돼서 쉼표는 버림. 쉼표 뒤 음이 언제 시작하는지는
    # 이미 그 음의 start에 들어 있음
    events = sorted(
        LirEvent(ticks(event.start), track.channel, event.pitch, ticks(event.duration))
        for event in track.events
        if isinstance(event, NoteEvent)
    )
    return LirTrack(track.instrument, track.channel, tuple(events))


def lower(hir: HirProgram) -> LirProgram:
    """HIR에서 LIR

    Example:
        note 1/4 1/4 64 -> 480 0 64 480, rest는 사라짐
    """
    return LirProgram(hir.header, tuple(map(_lower_track, hir.tracks)))
