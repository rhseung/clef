from typing import ClassVar, override

from clef import ast
from clef.opt.passes import Pass, map_children, map_statements


def fold(expression: ast.Expression) -> ast.Expression:
    """잇단 두 transpose가 같은 단위면 하나로. 합이 0이면 없앰

    Example:
        m1 + 2d + 3d -> m1 + 5d
        m1 + 3st - 3st -> m1
        m1 + 2d + 3st -> 그대로
    """
    expression = map_children(expression, fold)
    match expression:
        case ast.Transpose(
            operand=ast.Transpose(amount=ast.IntervalLiteral() as first) as inner,
            amount=ast.IntervalLiteral() as second,
        ) if first.unit is second.unit:
            total = inner.sign * first.size_ + expression.sign * second.size_
            if total == 0:
                return inner.operand
            amount = ast.IntervalLiteral(span=second.span, size_=abs(total), unit=first.unit)
            return ast.Transpose(
                span=expression.span,
                operand=inner.operand,
                sign=1 if total > 0 else -1,
                amount=amount,
                operator_span=inner.operator_span,
            )
        case _:
            return expression


class FoldTranspose(Pass[ast.Program]):
    """transpose의 constant folding

    Example:
        track piano = m1 + 2d + 3d -> track piano = m1 + 5d
    """

    mandatory: ClassVar[bool] = False

    @override
    def run(self, value: ast.Program) -> ast.Program:
        """모든 statement의 식을 접은 program"""
        return map_statements(value, fold)
