from collections.abc import Sequence
from dataclasses import replace
from fractions import Fraction
from typing import assert_never

from clef.eval.hir import Event, NoteEvent, RestEvent


def resolve_ties(events: Sequence[Event]) -> tuple[list[Event], list[NoteEvent]]:
    """tie로 이은 음을 합친 event와, 이어질 음을 찾지 못한 음

    Example:
        C4~ C4 E4:2 -> ([C4 길이 2, E4:2], [])
        C4~ D4 -> ([C4~, D4], [C4~])
    """
    merged: list[Event] = []
    # (이어질 시각, pitch) -> 그 자리의 음을 기다리는 음의 merged 안 위치.
    # 같은 key를 여럿이 기다리면 다음 음 하나에 모두 이어진다(SPEC의 E304 규칙)
    waiting: dict[tuple[Fraction, int], list[int]] = {}

    def wait(index: int, note: NoteEvent) -> None:
        """note가 tie이면 이어질 자리에 등록"""
        if note.tie:
            waiting.setdefault((note.start + note.duration, note.pitch), []).append(index)

    for event in sorted(events, key=lambda each: each.start):
        match event:
            case NoteEvent(start=start, pitch=pitch):
                sources = waiting.pop((start, pitch), [])
                if not sources:
                    merged.append(event)
                    wait(len(merged) - 1, event)
                for index in sources:
                    source = merged[index]
                    assert isinstance(source, NoteEvent)
                    # 더 이어져야 하는데 상대가 없으면 E304는 마지막 tie 음을 가리켜야 한다
                    longer = replace(
                        source,
                        duration=source.duration + event.duration,
                        tie=event.tie,
                        span=event.span,
                    )
                    merged[index] = longer
                    wait(index, longer)
            case RestEvent():
                merged.append(event)
            case _:
                assert_never(event)

    unmatched: list[NoteEvent] = []
    for indexes in waiting.values():
        for index in indexes:
            note = merged[index]
            assert isinstance(note, NoteEvent)
            unmatched.append(note)
    return merged, unmatched
