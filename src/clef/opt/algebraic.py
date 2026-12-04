from dataclasses import replace
from typing import ClassVar, override

from clef.eval.hir import IntervalValue, Phrase
from clef.music.pitch import Key
from clef.opt.passes import Pass
from clef.tac.code import Address, Instruction, Operation, TacProgram


def _steps(instruction: Instruction) -> int:
    """부호를 붙인 이조 크기

    Example:
        t1 = m1 - 2d -> -2
    """
    assert isinstance(instruction.right, IntervalValue)
    size = instruction.right.size
    return size if instruction.operation is Operation.UP else -size


def _transposition(target: str, operand: Address, steps: int, like: IntervalValue) -> Instruction:
    """operand를 steps만큼 옮기는 instruction. 0이면 copy

    Example:
        ("t2", "m1", -1, 2d) -> t2 = m1 - 1d
    """
    if steps == 0:
        return Instruction(target, Operation.COPY, operand)
    operation = Operation.UP if steps > 0 else Operation.DOWN
    return Instruction(target, operation, operand, replace(like, size=abs(steps)))


def simplify(
    instruction: Instruction, definitions: dict[str, Instruction], key: Key
) -> Instruction:
    """instruction 하나를 더 싼 것으로. 바꿀 것이 없으면 그대로

    Example:
        t1 = m1 * 1 -> t1 = m1
        t2 = t1 + 3d (t1 = m1 + 2d) -> t2 = m1 + 5d
        t1 = 60:1/4 + 2d (C major) -> t1 = 64:1/4
    """
    left, right = instruction.left, instruction.right
    match instruction.operation, right:
        # x * 1 은 x와 같음. 교재의 t = x * 1 -> t = x
        case Operation.REPEAT, 1:
            return Instruction(instruction.result, Operation.COPY, left)
        case ((Operation.UP | Operation.DOWN), IntervalValue() as interval):
            steps = _steps(instruction)
            # constant folding: 음 하나짜리 constant는 지금 바로 옮겨서 새 constant로 만듦.
            # 2 * 3 을 6으로 미리 계산해 두는 것과 같은 일
            if isinstance(left, Phrase):
                folded = left.transposed(steps, interval.unit, key)
                return Instruction(instruction.result, Operation.COPY, folded)
            # (x + a) + b 는 단위가 같으면 x + (a + b). d와 st는 한 칸의 크기가 달라서
            # (d는 scale에 따라 반음 1개나 2개) 서로 더할 수 없음
            inner = definitions.get(left) if isinstance(left, str) else None
            if (
                inner is not None
                and inner.operation in (Operation.UP, Operation.DOWN)
                and isinstance(inner.right, IntervalValue)
                and inner.right.unit is interval.unit
            ):
                total = _steps(inner) + steps
                return _transposition(instruction.result, inner.left, total, interval)
            # x + 0 은 x와 같음. 교재의 t = x + 0 -> t = x
            return _transposition(instruction.result, left, steps, interval)
        case _:
            return instruction


class Algebraic(Pass[TacProgram]):
    """algebraic transformation과 constant folding (peephole optimization)

    Example:
        t1 = m1 + 2d, t2 = t1 + 3d -> t1 = m1 + 2d, t2 = m1 + 5d
    """

    mandatory: ClassVar[bool] = False

    @override
    def run(self, value: TacProgram) -> TacProgram:
        """instruction을 위에서부터 하나씩 보면서 simplify"""
        # 이름 -> 그 이름에 값을 넣은 instruction. Clef는 같은 이름에 두 번 대입할 수 없어서
        # (E103) 이름 하나에 정의가 하나뿐이고, 그래서 중간에 값이 바뀌었는지 걱정할 필요가 없음
        definitions: dict[str, Instruction] = {}
        # copy로 밝혀진 이름 -> 원래 address. t1 = m1 을 보고 나면 뒤에서는 t1 대신 m1을 씀
        copies: dict[str, Address] = {}
        code: list[Instruction] = []
        for instruction in value.code:
            simplified = simplify(instruction.renamed(copies), definitions, value.header.key)
            if simplified.operation is Operation.COPY:
                copies[simplified.result] = simplified.left
            definitions[simplified.result] = simplified
            code.append(simplified)
        return replace(value, code=tuple(code))
