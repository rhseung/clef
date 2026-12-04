from dataclasses import replace
from typing import ClassVar, override

from clef.opt.passes import Pass
from clef.tac.code import Instruction, TacProgram


class DeadCode(Pass[TacProgram]):
    """liveness analysis로 dead code를 지움. 아무도 안 쓰는 이름에 값을 넣는 줄이 dead code

    Example:
        t1 = m1 + 2d, t2 = t1, track piano t1 -> t1 = m1 + 2d, track piano t1
    """

    mandatory: ClassVar[bool] = False

    @override
    def run(self, value: TacProgram) -> TacProgram:
        """맨 아래 줄부터 거꾸로 올라가면서 live가 아닌 이름을 정의하는 줄을 버림"""
        # live = 지금 위치 아래에서 아직 쓰일 이름들. 시작값은 out(B)인데, program이 끝난 뒤에는
        # 아무 이름도 쓰이지 않으니까 빈 집합. jump가 없어서 basic block이 하나뿐이라
        # in/out을 반복해서 푸는 과정 없이 한 번 훑으면 끝남
        live: set[str] = set()
        kept: list[Instruction] = []
        for instruction in reversed(value.code):
            defined = instruction.defines()
            # x = y op z 에서 x가 live가 아니면 이 줄은 dead. 지우고 live는 그대로 둠.
            # track은 defines()가 None이라 여기 안 걸림: 소리를 내는 side effect가 있어서 항상 남김
            if defined is not None:
                if defined not in live:
                    continue
                live.discard(defined)
            # 남기는 줄이면 live = (live - {x}) ∪ {y, z}
            live.update(instruction.uses())
            kept.append(instruction)
        # 맨 위까지 오면 live는 in(B). 여기 남은 이름은 값을 넣기 전에 쓰였다는 뜻인데,
        # 그런 program은 의미 분석이 E101로 걸렀으니 비어 있어야 함
        assert not live
        kept.reverse()
        return replace(value, code=tuple(kept))
