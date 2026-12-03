from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from typing import ClassVar, assert_never, override

from clef import ast
from clef.check.calls import calls_in
from clef.opt.passes import Pass, map_children

# 펼친 결과가 이보다 커지면 inlining을 포기함. 포기해도 호출이 그대로 남을 뿐이라 program의 뜻은
# 같음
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
        # 최적화는 실패해도 되니까 오류를 내지 않고 원래 식을 돌려줌
        try:
            return self._expand(expression, {})
        except TooLargeError:
            return expression

    def _expand(
        self, expression: ast.Expression, scope: Mapping[str, ast.Expression]
    ) -> ast.Expression:
        """scope의 parameter를 argument로 바꾸고 호출을 펼침"""
        match expression:
            # parameter를 인수 식으로 바꿔 넣음(substitution). scope에 없는 이름은 전역 변수라
            # 아래 case _ 로 가서 그대로 남음
            case ast.Variable(name=name) if name in scope:
                return scope[name]
            case ast.Call(name=name):
                # 인수부터 펼침 (안쪽 호출이 먼저)
                arguments = tuple(
                    self._expand(argument, scope) for argument in expression.arguments
                )
                definition = self.functions.get(name)
                # 펼치지 않는 경우가 둘. (1) 정의가 없는 이름. (2) 본문이나 인수에 마디선이 있을
                # 때: 호출이 group [ ] 안에 있으면 펼치는 순간 group 안에 마디선이 생겨서, 원래
                # program에는 없던 E306이 나옴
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
                # 본문을 새 scope로 다시 펼침. 본문 안의 호출도 여기서 같이 펼쳐짐
                return self._expand(definition.body, bound)
            case _:
                # 나머지 node는 child만 펼치고 자기는 그대로. size는 node를 만들 때 계산되니까
                # 그걸로 한도를 확인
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
                    # Expander를 statement마다 새로 만들어서 호출 수 한도가 statement 단위로 걸림
                    expression = Expander(functions).inline(statement.expression)
                    calls_remain = calls_remain or bool(calls_in(expression))
                    statements.append(replace(statement, expression=expression))
                case ast.Definition():
                    statements.append(statement)
                case _:
                    assert_never(statement)
        # 호출이 하나라도 남았으면(포기한 경우) 정의가 필요하니 전부 남김. 다 펼쳤으면 정의는
        # 아무도 안 쓰는 dead code라 지움
        if not calls_remain:
            statements = [
                statement for statement in statements if not isinstance(statement, ast.Definition)
            ]
        return replace(value, statements=tuple(statements))
