from collections.abc import Mapping
from dataclasses import dataclass, field
from fractions import Fraction
from functools import reduce
from typing import assert_never

from clef import ast
from clef.check.types import Header
from clef.eval.hir import IntervalValue, NoteEvent, Phrase, RestEvent
from clef.music.pitch import midi_of
from clef.tac.code import Address, Instruction, Operation, TacProgram

EMPTY = Phrase((), Fraction(0))


@dataclass(eq=False)
class Generator:
    """AST를 훑으면서 three-address code를 만듦. 의미 분석을 통과한 program만 받음

    Example:
        Generator(header, functions).generate(program) -> TacProgram
    """

    header: Header
    functions: Mapping[str, ast.Definition]
    _code: list[Instruction] = field(default_factory=list, init=False)
    _taken: set[str] = field(default_factory=set, init=False)
    _temporaries: int = field(default=0, init=False)

    def generate(self, program: ast.Program) -> TacProgram:
        """statement를 순서대로 TAC로

        Example:
            m1 = C4 E4 -> t1 = 60:1/4 ++ 64:1/4, m1 = t1
        """
        # 사용자가 변수 이름을 t1이라고 지었을 수도 있어서, new_temp가 피해 갈 이름을 모아 둠
        self._taken = {
            statement.name for statement in program.statements if isinstance(statement, ast.Assign)
        }
        for statement in program.statements:
            self.gen_statement(statement)
        return TacProgram(self.header, tuple(self._code))

    def new_temp(self) -> str:
        """아직 안 쓴 temporary 이름. t1, t2, ..."""
        while True:
            self._temporaries += 1
            name = f"t{self._temporaries}"
            if name not in self._taken:
                return name

    def gen(self, result: str, operation: Operation, left: Address, right: Address | None) -> str:
        """instruction 한 줄을 내보내고 result를 돌려줌"""
        self._code.append(Instruction(result, operation, left, right))
        return result

    def gen_statement(self, statement: ast.Statement) -> None:
        """statement 하나의 TAC

        Example:
            track piano = m1 + 2d -> t2 = m1 + 2d, track piano t2
        """
        match statement:
            case ast.Assign(name=name, expression=expression):
                # 식의 값이 들어 있는 address를 구한 다음 변수에 copy
                self.gen(name, Operation.COPY, self.gen_expr(expression, {}), None)
            case ast.TrackStatement(instrument=instrument, expression=expression):
                self.gen(instrument, Operation.TRACK, self.gen_expr(expression, {}), None)
            case ast.Definition():
                # 함수 정의는 code가 없음. 호출하는 자리마다 본문을 펼쳐서(inline) 내보냄
                pass
            case _:
                assert_never(statement)

    def gen_expr(self, expression: ast.Expression, scope: Mapping[str, Address]) -> Address:
        """식의 TAC를 내보내고, 그 값이 들어 있는 address를 돌려줌. scope는 parameter -> argument

        Example:
            (m1 + 2d) * 2 -> t1 = m1 + 2d, t2 = t1 * 2 를 내보내고 "t2"
        """
        # child를 먼저 방문해서 address를 받고, 그걸 operand로 instruction 하나를 만든 뒤
        # 새 temporary를 parent에게 돌려줌 (postorder). literal과 이름은 instruction이 필요 없음
        match expression:
            case ast.NoteLiteral():
                # C4:2 -> pitch는 MIDI 번호 60, 길이는 unit을 곱한 절대 길이. header를 여기서 다 씀
                duration = expression.length * self.header.unit
                pitch = midi_of(expression.letter, expression.accidental, expression.octave)
                note = NoteEvent(Fraction(0), duration, pitch, expression.tie, expression.span)
                return Phrase((note,), duration)
            case ast.RestLiteral():
                duration = expression.length * self.header.unit
                return Phrase((RestEvent(Fraction(0), duration, expression.span),), duration)
            case ast.IntLiteral(value=value):
                return value
            case ast.IntervalLiteral(size_=size, unit=unit):
                return IntervalValue(size, unit)
            case ast.Variable(name=name):
                # parameter면 넘겨받은 argument의 address, 아니면 전역 변수라 이름 그대로
                return scope.get(name, name)
            case ast.Call(name=name, arguments=arguments):
                # 재귀는 E401로 막혀 있어서 호출을 본문으로 펼쳐도 반드시 끝남. argument를 먼저
                # 계산하고(call by value), 본문은 parameter 이름만 보이는 새 scope에서 펼침
                definition = self.functions[name]
                addresses = [self.gen_expr(argument, scope) for argument in arguments]
                names = (parameter.name for parameter in definition.parameters)
                return self.gen_expr(definition.body, dict(zip(names, addresses, strict=True)))
            case ast.BarMark():
                return EMPTY
            case ast.Sequence(items=items):
                # 마디 길이는 의미 분석이 이미 확인했으니까 마디선은 버림. 나머지를 왼쪽부터
                # 둘씩 이어서 a b c 를 t1 = a ++ b, t2 = t1 ++ c 로 만듦
                addresses = [
                    self.gen_expr(item, scope)
                    for item in items
                    if not isinstance(item, ast.BarMark)
                ]
                return reduce(self._sequence, addresses) if addresses else EMPTY
            case ast.Parallel(left=left, right=right):
                return self._binary(Operation.PARALLEL, left, right, scope)
            case ast.Transpose(operand=operand, sign=sign, amount=amount):
                operation = Operation.UP if sign > 0 else Operation.DOWN
                return self._binary(operation, operand, amount, scope)
            case ast.Repeat(operand=operand, count=count):
                return self._binary(Operation.REPEAT, operand, count, scope)
            case ast.Group(body=body, length=length):
                # [C4 D4 E4]:1 -> 본문을 먼저 만들고, 전체 길이를 unit을 곱한 절대 길이에 맞춤
                address = self.gen_expr(body, scope)
                return self.gen(self.new_temp(), Operation.FIT, address, length * self.header.unit)
            case _:
                assert_never(expression)

    def _sequence(self, left: Address, right: Address) -> Address:
        """Example:
        t1, 67:1/4 -> t2 = t1 ++ 67:1/4 를 내보내고 "t2"
        """
        return self.gen(self.new_temp(), Operation.SEQUENCE, left, right)

    def _binary(
        self,
        operation: Operation,
        left: ast.Expression,
        right: ast.Expression,
        scope: Mapping[str, Address],
    ) -> Address:
        """Example:
        m1 + 2d -> t1 = m1 + 2d 를 내보내고 "t1"
        """
        left_address = self.gen_expr(left, scope)
        right_address = self.gen_expr(right, scope)
        return self.gen(self.new_temp(), operation, left_address, right_address)
