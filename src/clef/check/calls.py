from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from clef import ast
from clef.diagnostics import Code, DiagnosticBag
from clef.parser.rules import MAX_DEPTH

# 함수가 함수를 부르는 단계를 몇 번까지 허용할지. 재귀는 E401로 따로 막으니까 여기 걸리는 건 f1 ->
# f2 -> f3 ... 처럼 그냥 길게 이어진 경우뿐임
MAX_CALL_CHAIN = 64


def calls_in(expression: ast.Expression) -> list[ast.Call]:
    """식 안의 호출을 소스 순서로

    Example:
        f(g(m1)) h(m2) -> [f, g, h]
    """
    found: list[ast.Call] = []
    # 재귀 대신 stack으로 tree를 훑음. pop은 뒤에서 꺼내니까 children을 뒤집어 넣어야 왼쪽 child가
    # 먼저 나오고, 그래서 결과가 소스에 쓴 순서가 됨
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
        # postorder DFS를 stack으로 한 것 (topological sort).
        # (이름, False)는 "이제 들어감", (이름, True)는 "부르는 함수들을 다 보고 돌아옴".
        # True로 다시 꺼낼 때 order에 넣으니까 불리는 쪽이 항상 부르는 쪽보다 앞에 옴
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
        # bottom-up으로 계산함. child들의 Extent를 먼저 구하고 그중 제일 큰 값을 씀
        parts = [self.measure(child, report=report) for child in expression.children()]
        depth = max((part.depth for part in parts), default=0)
        chain = max((part.chain for part in parts), default=0)
        # 호출이 아닌 node는 tree가 한 층 깊어질 뿐이고 chain은 그대로
        if not isinstance(expression, ast.Call):
            return Extent(depth + 1, chain)

        # 호출이면 그 자리에 함수 본문이 통째로 들어온다고 보고 계산함. 본문의 Extent는
        # check_expansion이 미리 채워 둔 표에서 꺼냄.
        # depth는 인수 쪽과 본문 쪽 중 깊은 것 + 1, chain은 본문의 chain에 이 호출 한 단계를 더한
        # 것
        body = self.functions.get(expression.name, Extent())
        total = Extent(max(depth, body.depth) + 1, max(chain, body.chain + 1))
        # 조건이 total > 한도 >= chain 인 이유: 인수만 봤을 땐 괜찮았는데 이 호출 때문에 처음 넘은
        # 자리에서만 보고하려고. 안 그러면 바깥을 감싼 호출마다 같은 오류가 또 나옴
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
    # 1단계: 함수 본문의 Extent를 불리는 함수부터 채움. 그래야 f를 잴 때 g의 값이 이미 있음.
    # 오류는 실제로 펼쳐지는 자리(변수, track의 식)에서만 내려고 여기선 report=False
    for name in _dependency_order(functions):
        expansion.functions[name] = expansion.measure(functions[name].body, report=False)
    # 2단계: 변수와 track의 식을 재면서 한도를 넘는 호출을 보고
    for root in roots:
        expansion.measure(root, report=True)
