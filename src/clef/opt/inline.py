from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from typing import ClassVar, assert_never, override

from clef import ast
from clef.check.calls import calls_in
from clef.opt.passes import Pass, map_children

MAX_NODES = 100_000
MAX_INLINED_CALLS = 10_000


class TooLargeError(Exception):
    """펼친 결과가 한도를 넘었다는 신호. Expander 밖으로 나가지 않음

    Example:
        node가 MAX_NODES를 넘으면 그 statement는 펼치지 않음
    """


def _has_bar(expression: ast.Expression) -> bool:
    """Example:
    | C4 E4 | -> True
    """
    pending = [expression]
    while pending:
        node = pending.pop()
        if isinstance(node, ast.BarMark):
            return True
        pending.extend(node.children())
    return False


@dataclass(eq=False)
class Expander:
    """statement 하나의 호출을 본문으로 바꿈. 호출 수는 statement마다 셈

    Example:
        Expander(functions).inline(twice(m1)) -> m1 m1
    """

    functions: Mapping[str, ast.Definition]
    _calls: int = field(default=0, init=False)

    def inline(self, expression: ast.Expression) -> ast.Expression:
        """호출을 펼친 식. 너무 커지면 원래 식"""
        try:
            return self._expand(expression, {})
        except TooLargeError:
            return expression

    def _expand(
        self, expression: ast.Expression, scope: Mapping[str, ast.Expression]
    ) -> ast.Expression:
        """scope의 parameter를 argument로 바꾸고 호출을 펼침"""
        match expression:
            case ast.Variable(name=name) if name in scope:
                return scope[name]
            case ast.Call(name=name):
                arguments = tuple(
                    self._expand(argument, scope) for argument in expression.arguments
                )
                definition = self.functions.get(name)
                # 마디선이 든 식이 group 안으로 펼쳐지면 원래 program에 없던 E306이 생긴다
                if definition is None or any(map(_has_bar, (definition.body, *arguments))):
                    return replace(expression, arguments=arguments)
                self._calls += 1
                if self._calls > MAX_INLINED_CALLS:
                    raise TooLargeError
                bound = dict(
                    zip(
                        (parameter.name for parameter in definition.parameters),
                        arguments,
                        strict=True,
                    )
                )
                return self._expand(definition.body, bound)
            case _:
                result = map_children(expression, lambda child: self._expand(child, scope))
                if result.size > MAX_NODES:
                    raise TooLargeError
                return result


class Inline(Pass[ast.Program]):
    """함수 호출을 본문으로 바꿈. 호출이 하나도 남지 않으면 정의도 지움

    Example:
        def twice(p: Phrase): Phrase = p p, track piano = twice(m1)
        -> track piano = m1 m1
    """

    mandatory: ClassVar[bool] = False

    @override
    def run(self, value: ast.Program) -> ast.Program:
        """Assign과 track의 식을 펼친 program"""
        functions = {
            statement.name: statement
            for statement in value.statements
            if isinstance(statement, ast.Definition)
        }
        statements: list[ast.Statement] = []
        calls_remain = False
        for statement in value.statements:
            match statement:
                case ast.Assign() | ast.TrackStatement():
                    expression = Expander(functions).inline(statement.expression)
                    calls_remain = calls_remain or bool(calls_in(expression))
                    statements.append(replace(statement, expression=expression))
                case ast.Definition():
                    statements.append(statement)
                case _:
                    assert_never(statement)
        if not calls_remain:
            statements = [
                statement for statement in statements if not isinstance(statement, ast.Definition)
            ]
        return replace(value, statements=tuple(statements))
