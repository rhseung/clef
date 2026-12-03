from collections.abc import Callable, Sequence
from dataclasses import replace
from typing import ClassVar, Protocol, assert_never

from clef import ast


class Pass[T](Protocol):
    """최적화 하나. mandatory면 -O0에서도 실행

    Example:
        class Inline(Pass[ast.Program])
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


def map_children(
    expression: ast.Expression, transform: Callable[[ast.Expression], ast.Expression]
) -> ast.Expression:
    """child마다 transform을 적용한 새 node. depth와 size는 다시 계산됨

    Example:
        map_children(m1 + 2d, transform) -> transform(m1) + transform(2d)
    """
    # AST는 frozen이라 고칠 수 없고 replace로 새 node를 만듦. leaf는 child가 없으니 그대로.
    # pass마다 이 match를 다시 쓰지 않으려고 한 곳에 모아 둔 것
    match expression:
        case (
            ast.NoteLiteral()
            | ast.RestLiteral()
            | ast.IntLiteral()
            | ast.IntervalLiteral()
            | ast.Variable()
            | ast.BarMark()
        ):
            return expression
        case ast.Call():
            return replace(expression, arguments=tuple(map(transform, expression.arguments)))
        case ast.Sequence():
            return replace(expression, items=tuple(map(transform, expression.items)))
        case ast.Parallel():
            return replace(
                expression, left=transform(expression.left), right=transform(expression.right)
            )
        case ast.Transpose():
            return replace(
                expression,
                operand=transform(expression.operand),
                amount=transform(expression.amount),
            )
        case ast.Repeat():
            return replace(
                expression,
                operand=transform(expression.operand),
                count=transform(expression.count),
            )
        case ast.Group():
            return replace(expression, body=transform(expression.body))
        case _:
            assert_never(expression)


def map_statements(
    program: ast.Program, transform: Callable[[ast.Expression], ast.Expression]
) -> ast.Program:
    """statement마다 그 식에 transform을 적용한 새 program

    Example:
        map_statements(program, fold)
    """

    def apply(statement: ast.Statement) -> ast.Statement:
        """statement 하나의 식을 바꿈"""
        match statement:
            case ast.Assign() | ast.TrackStatement():
                return replace(statement, expression=transform(statement.expression))
            case ast.Definition():
                return replace(statement, body=transform(statement.body))
            case _:
                assert_never(statement)

    return replace(program, statements=tuple(map(apply, program.statements)))
