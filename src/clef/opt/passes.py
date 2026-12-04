from collections.abc import Sequence
from typing import ClassVar, Protocol


class Pass[T](Protocol):
    """최적화 하나. mandatory면 -O0에서도 실행

    Example:
        class DeadCode(Pass[TacProgram])
    """

    mandatory: ClassVar[bool]

    def run(self, value: T) -> T:
        """value를 바꾼 새 값"""
        ...


def run_passes[T](passes: Sequence[Pass[T]], value: T, *, optimize: bool) -> T:
    """pass를 순서대로 적용. optimize가 꺼지면 mandatory만

    Example:
        run_passes([MergeTies(), MergeRests()], hir, optimize=False) -> MergeTies만 실행
    """
    for each in passes:
        # -O0이어도 MergeTies처럼 뒤 단계에 꼭 필요한 pass는 돌아야 함
        if optimize or each.mandatory:
            value = each.run(value)
    return value
