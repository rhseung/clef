import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from itertools import pairwise
from typing import Self

type Interval = tuple[int, int]

MAX = 0x10FFFF


def _normalize(intervals: Iterable[Interval]) -> tuple[Interval, ...]:
    """구간 정렬하고 겹치거나 맞닿은 것 합치기

    >>> _normalize([(4, 6), (1, 3), (9, 9)])
    ((1, 6), (9, 9))
    """
    merged: list[Interval] = []
    for lo, hi in sorted(intervals):
        # +1은 [a-c], [d-f]처럼 맞닿은 것도 합치기
        if merged and lo <= merged[-1][1] + 1:
            merged[-1] = (merged[-1][0], max(merged[-1][1], hi))
        else:
            merged.append((lo, hi))
    return tuple(merged)


@dataclass(frozen=True, slots=True)
class CharSet:
    """코드 포인트의 닫힌 구간 모음

    Example:
        CharSet.range("a", "c") | CharSet.of("z") -> [a-cz]
    """

    intervals: tuple[Interval, ...] = ()

    @classmethod
    def of(cls, *chars: str) -> Self:
        """주어진 글자들

        >>> str(CharSet.of("c", "a", "b"))
        '[a-c]'
        """
        return cls(_normalize((ord(ch), ord(ch)) for ch in chars))

    @classmethod
    def range(cls, lo: str, hi: str) -> Self:
        """lo부터 hi까지

        Example:
            ("a", "c") -> [a-c]
        """
        if ord(lo) > ord(hi):
            raise ValueError(f"empty range '{lo}'-'{hi}'")
        return cls(((ord(lo), ord(hi)),))

    @classmethod
    def any(cls) -> Self:
        """모든 문자

        Example:
            U+0000 ~ U+10FFFF
        """
        return cls(((0, MAX),))

    def __or__(self, other: CharSet) -> CharSet:
        """합집합

        Example:
            [a-c] | [d-f] -> [a-f]
        """
        return CharSet(_normalize(self.intervals + other.intervals))

    def __invert__(self) -> CharSet:
        """여집합, 포함되지 않는 문자들만 모은 CharSet

        >>> (~CharSet.of("b")).intervals[0]
        (0, 97)
        """
        previous_ends = (-1, *(hi for _, hi in self.intervals))
        next_starts = (*(lo for lo, _ in self.intervals), MAX + 1)
        gaps = zip(previous_ends, next_starts, strict=True)
        return CharSet(tuple((end + 1, start - 1) for end, start in gaps if end + 1 <= start - 1))

    def __contains__(self, ch: str) -> bool:
        """글자가 들어 있는지

        Example:
            "b" in [a-c] -> True
        """
        return any(lo <= ord(ch) <= hi for lo, hi in self.intervals)

    def __bool__(self) -> bool:
        """비어 있지 않은지"""
        return bool(self.intervals)

    def __str__(self) -> str:
        r"""정규식 클래스로 그대로 쓸 수 있게 특수 문자는 이스케이프

        Example:
            [a-mz], [\^\-]
        """

        def part(lo: int, hi: int) -> str:
            """구간 하나의 표기"""
            first = re.escape(chr(lo))
            return first if lo == hi else f"{first}-{re.escape(chr(hi))}"

        return f"[{''.join(part(lo, hi) for lo, hi in self.intervals)}]"


def partition(sets: Sequence[CharSet]) -> list[CharSet]:
    """들어 있는 집합이 똑같은 문자끼리 한 종류로 묶음. 부분집합 구성에서 종류마다 전이를 계산하려고

    >>> sets = [CharSet.range("a", "z"), CharSet.range("a", "m")]
    >>> [str(c) for c in partition(sets)][1:]
    ['[a-m]', '[n-z]']
    """
    edges = (edge for s in sets for lo, hi in s.intervals for edge in (lo, hi + 1))
    points = sorted({0, MAX + 1, *edges})

    groups: dict[tuple[bool, ...], list[Interval]] = {}
    for lo, following in pairwise(points):
        signature = tuple(chr(lo) in s for s in sets)
        groups.setdefault(signature, []).append((lo, following - 1))

    return sorted((CharSet(_normalize(g)) for g in groups.values()), key=lambda c: c.intervals)
