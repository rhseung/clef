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
    # child부터 접음(bottom-up). 그래야 m1 + 1d + 2d + 3d처럼 길게 이어져도 안쪽부터 차례로 합쳐짐
    expression = map_children(expression, fold)
    # 모양이 (x ± a) ± b이고 a, b가 둘 다 literal이며 단위가 같을 때만 접음. d와 st는 한 칸의
    # 크기가 달라서(d는 scale에 따라 반음 1개나 2개) 더할 수 없음
    match expression:
        case ast.Transpose(
            operand=ast.Transpose(amount=ast.IntervalLiteral() as first) as inner,
            amount=ast.IntervalLiteral() as second,
        ) if first.unit is second.unit:
            total = inner.sign * first.size_ + expression.sign * second.size_
            # +3st -3st처럼 상쇄되면 transpose 자체를 없앰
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
