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
    # tie(C4~)는 "내가 끝나는 시각에 같은 pitch의 음이 오면 그 음과 합쳐 달라"는 뜻.
    # waiting은 (끝나는 시각, pitch) -> 기다리는 음이 merged의 몇 번째인지.
    # 화음에서 같은 자리를 여럿이 기다리면 다음 음 하나에 전부 이어짐 (SPEC의 E304 규칙)
    waiting: dict[tuple[Fraction, int], list[int]] = {}

    def wait(index: int, note: NoteEvent) -> None:
        """note가 tie이면 이어질 자리에 등록"""
        if note.tie:
            waiting.setdefault((note.start + note.duration, note.pitch), []).append(index)

    # 시작 시각 순으로 봐야 기다리는 음이 항상 먼저 등록돼 있음
    for event in sorted(events, key=lambda each: each.start):
        match event:
            case NoteEvent(start=start, pitch=pitch):
                # 이 음을 기다리던 음이 있는지 봄. 없으면 그냥 새 음이고, 있으면 이 음은 merged에
                # 넣지 않고 기다리던 음의 길이에 더함
                sources = waiting.pop((start, pitch), [])
                if not sources:
                    merged.append(event)
                    wait(len(merged) - 1, event)
                for index in sources:
                    source = merged[index]
                    assert isinstance(source, NoteEvent)
                    # tie와 span은 뒤 음의 것으로 바꿈. 뒤 음도 tie(C4~ C4~ C4)면 wait로 다시
                    # 등록돼서 계속 이어지고, 끝내 상대를 못 찾으면 E304가 마지막 tie 음의 자리를
                    # 가리키게 됨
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

    # 끝까지 waiting에 남은 것이 이어질 음을 못 찾은 tie
    unmatched: list[NoteEvent] = []
    for indexes in waiting.values():
        for index in indexes:
            note = merged[index]
            assert isinstance(note, NoteEvent)
            unmatched.append(note)
    return merged, unmatched
