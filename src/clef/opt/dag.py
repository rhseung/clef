from dataclasses import replace
from typing import ClassVar, override

from clef.opt.passes import Pass
from clef.tac.code import Address, Instruction, Operation, TacProgram

# DAG의 interior node 하나. operation과 child 둘이 같으면 같은 node
type Node = tuple[Operation, Address, Address | None]


class CommonSubexpression(Pass[TacProgram]):
    """DAG를 만들면서 duplicate subexpression을 찾아 copy로 바꿈

    Example:
        t1 = m1 + 2d, t2 = m1 + 2d, t3 = t1 ++ t2
        -> t1 = m1 + 2d, t2 = t1, t3 = t1 ++ t1
    """

    mandatory: ClassVar[bool] = False

    @override
    def run(self, value: TacProgram) -> TacProgram:
        """같은 (operation, left, right)를 두 번째로 만나면 처음 계산한 이름을 다시 씀"""
        # node -> 그 node에 처음 붙인 이름(label). 같은 node를 또 만들려고 하면 여기서 찾아짐.
        # 그래프를 따로 그리지 않아도 이 표가 DAG 역할을 함: child가 이름이나 constant라서
        # key 자체가 "어떤 node들을 child로 갖는가"를 담고 있음
        labels: dict[Node, str] = {}
        # 같은 node에 붙은 다른 이름 -> 첫 이름. 뒤에 나오는 operand를 첫 이름으로 통일해야
        # t1 ++ t2 와 t1 ++ t1 이 같은 node라는 것을 알아볼 수 있음
        same: dict[str, Address] = {}
        code: list[Instruction] = []
        for instruction in value.code:
            instruction = instruction.renamed(same)
            match instruction.operation:
                case Operation.COPY:
                    # m1 = t1: 새 node가 아니라 t1의 node에 이름 m1을 하나 더 붙이는 것
                    same[instruction.result] = instruction.left
                case Operation.TRACK:
                    # track은 값을 만들지 않으니까 node가 없음
                    pass
                case _:
                    node = (instruction.operation, instruction.left, instruction.right)
                    first = labels.setdefault(node, instruction.result)
                    # 이미 있는 node면 다시 계산하지 않고 첫 이름에서 copy (u = x + y -> u = t).
                    # Clef는 이름에 값을 한 번만 넣으니까 그 사이에 operand가 바뀌었을 걱정이 없음
                    if first != instruction.result:
                        same[instruction.result] = first
                        instruction = Instruction(instruction.result, Operation.COPY, first)
            code.append(instruction)
        return replace(value, code=tuple(code))
