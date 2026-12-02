from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from clef import ast
from clef.diagnostics import Code, DiagnosticBag
from clef.parser.rules import MAX_DEPTH

MAX_CALL_CHAIN = 64


def calls_in(expression: ast.Expression) -> list[ast.Call]:
    """식 안의 호출을 소스 순서로

    Example:
        f(g(m1)) h(m2) -> [f, g, h]
    """
    found: list[ast.Call] = []
    pending: list[ast.Expression] = [expression]
    while pending:
        node = pending.pop()
        if isinstance(node, ast.Call):
            found.append(node)
        pending.extend(reversed(node.children()))
    return found


def _dependency_order(functions: Mapping[str, ast.Definition]) -> list[str]:
    """호출되는 함수가 호출하는 함수보다 앞에 오는 순서

    Example:
        f가 g를 호출 -> [g, f]
    """
    order: list[str] = []
    seen: set[str] = set()
    for root in functions:
        pending: list[tuple[str, bool]] = [(root, False)]
        while pending:
            name, callees_done = pending.pop()
            if callees_done:
                order.append(name)
            elif name not in seen and name in functions:
                seen.add(name)
                pending.append((name, True))
                pending.extend((call.name, False) for call in calls_in(functions[name].body))
    return order


@dataclass(frozen=True, slots=True)
class Extent:
    """호출을 모두 펼쳤을 때의 크기

    Example:
        def f(p: Phrase): Phrase = p p, f(C4) -> depth 2, chain 1
    """

    depth: int = 0
    chain: int = 0


@dataclass(eq=False)
class Expansion:
    """식마다 Extent를 재고 한도를 넘은 호출을 보고

    Example:
        호출이 65단계로 이어짐 -> E403
    """

    diagnostics: DiagnosticBag
    functions: dict[str, Extent] = field(default_factory=dict, init=False)

    def measure(self, expression: ast.Expression, *, report: bool) -> Extent:
        """expression의 Extent. report면 한도를 처음 넘은 호출에 E403이나 E013"""
        parts = [self.measure(child, report=report) for child in expression.children()]
        depth = max((part.depth for part in parts), default=0)
        chain = max((part.chain for part in parts), default=0)
        if not isinstance(expression, ast.Call):
            return Extent(depth + 1, chain)

        body = self.functions.get(expression.name, Extent())
        total = Extent(max(depth, body.depth) + 1, max(chain, body.chain + 1))
        # 인수는 한도 안이고 이 호출에서 넘었을 때만 보고해야 한 문장에 한 번만 나온다
        if report and total.chain > MAX_CALL_CHAIN >= chain:
            message = f"expansion limit exceeded (calls are more than {MAX_CALL_CHAIN} deep)"
            self.diagnostics.report(Code.E403, expression.span, message)
        elif report and total.depth > MAX_DEPTH >= depth:
            message = f"nesting is too deep (more than {MAX_DEPTH} after expanding calls)"
            self.diagnostics.report(Code.E013, expression.span, message)
        return total


def check_expansion(
    functions: Mapping[str, ast.Definition],
    roots: Sequence[ast.Expression],
    diagnostics: DiagnosticBag,
) -> None:
    """roots의 호출을 펼친 깊이와 호출 단계 수 검사. 재귀가 없을 때만 부름

    Example:
        f1이 f2를, ..., f64가 f65를 호출하고 track이 f1을 호출 -> E403
    """
    expansion = Expansion(diagnostics)
    for name in _dependency_order(functions):
        expansion.functions[name] = expansion.measure(functions[name].body, report=False)
    for root in roots:
        expansion.measure(root, report=True)
