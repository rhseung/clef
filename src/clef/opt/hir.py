from collections.abc import Callable
from dataclasses import replace
from fractions import Fraction
from typing import ClassVar, override

from clef.eval.hir import Event, HirProgram, RestEvent
from clef.eval.ties import resolve_ties
from clef.opt.passes import Pass


def _map_tracks(
    hir: HirProgram, transform: Callable[[tuple[Event, ...]], list[Event]]
) -> HirProgram:
    """track마다 event에 transform을 적용한 새 program"""
    tracks = tuple(replace(track, events=tuple(transform(track.events))) for track in hir.tracks)
    return replace(hir, tracks=tracks)


def merge_rests(events: tuple[Event, ...]) -> list[Event]:
    """맞닿은 쉼표를 하나로

    Example:
        rest 0 1/4, rest 1/4 1/4, note 1/2 1/2 60 -> rest 0 1/2, note 1/2 1/2 60
    """
    merged: list[Event] = []
    # 쉼표가 끝나는 시각 -> 그 쉼표가 merged의 몇 번째인지. 새 쉼표의 시작 시각이 여기 있으면 앞
    # 쉼표와 맞닿은 것이라 길이만 더함
    rest_ends: dict[Fraction, int] = {}
    for event in events:
        if not isinstance(event, RestEvent):
            merged.append(event)
            continue
        index = rest_ends.pop(event.start, None)
        if index is None:
            index = len(merged)
            merged.append(event)
        else:
            previous = merged[index]
            merged[index] = replace(previous, duration=previous.duration + event.duration)
        # 합친 쉼표의 새 끝 시각으로 다시 등록. 그래야 세 개 이상도 줄줄이 합쳐짐
        rest_ends[event.start + event.duration] = index
    return merged


class MergeTies(Pass[HirProgram]):
    """tie로 이은 음을 하나로. LIR에는 tie가 없어서 -O0에서도 실행

    Example:
        note 0 1/4 60 tie, note 1/4 1/4 60 -> note 0 1/2 60
    """

    mandatory: ClassVar[bool] = True

    @override
    def run(self, value: HirProgram) -> HirProgram:
        """모든 track의 tie를 합친 program"""
        return _map_tracks(value, lambda events: resolve_ties(events)[0])


class MergeRests(Pass[HirProgram]):
    """맞닿은 쉼표를 하나로

    Example:
        rest 0 1/4, rest 1/4 1/4 -> rest 0 1/2
    """

    mandatory: ClassVar[bool] = False

    @override
    def run(self, value: HirProgram) -> HirProgram:
        """모든 track의 쉼표를 합친 program"""
        return _map_tracks(value, merge_rests)
