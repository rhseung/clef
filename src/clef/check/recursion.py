from collections.abc import Iterator, Mapping
from enum import Enum, auto

from clef import ast
from clef.check.calls import calls_in
from clef.diagnostics import Code, DiagnosticBag


class Visit(Enum):
    """depth-first search에서 함수 하나의 상태

    Example:
        NEW -> ACTIVE(본문을 보는 중) -> DONE
    """

    NEW = auto()
    ACTIVE = auto()
    DONE = auto()


def report_recursion(functions: Mapping[str, ast.Definition], diagnostics: DiagnosticBag) -> bool:
    """call graph의 cycle을 E401로 보고. 하나라도 있으면 True

    Example:
        def f(p: Phrase): Phrase = g(p), def g(p: Phrase): Phrase = f(p)
        -> g 안의 f(p) 자리에 "function 'f' is recursive (f -> g -> f)"
    """
    # DFS로 cycle을 찾는 방법 그대로. ACTIVE는 "지금 path 위에 있음"이라는 뜻이라 ACTIVE인 함수를
    # 다시 만나면 그게 back edge, 즉 재귀
    state = dict.fromkeys(functions, Visit.NEW)
    found = False

    for root in functions:
        if state[root] is not Visit.NEW:
            continue

        # 재귀 함수로 짜면 편한데, 함수 수천 개가 줄줄이 이어진 입력에서는 Python 재귀 한도에
        # 걸려서 죽음. 그래서 호출 stack을 직접 들고 다님.
        # path는 root부터 지금 함수까지의 이름이고, unvisited[i]는 path[i]의 본문에서 아직 안 본
        # 호출들. iterator라서 next로 하나씩 꺼내면 어디까지 봤는지가 저절로 기억됨
        state[root] = Visit.ACTIVE
        path: list[str] = [root]
        unvisited: list[Iterator[ast.Call]] = [iter(calls_in(functions[root].body))]

        while unvisited:
            call = next(unvisited[-1], None)
            # 이 함수의 호출을 다 봤으면 DONE으로 바꾸고 한 칸 돌아감 (재귀 함수였다면 return하는
            # 자리)
            if call is None:
                state[path.pop()] = Visit.DONE
                unvisited.pop()
                continue

            match state.get(call.name):
                case Visit.NEW:
                    # 처음 보는 함수면 그 안으로 들어감 (재귀 함수였다면 자기를 다시 부르는 자리)
                    state[call.name] = Visit.ACTIVE
                    path.append(call.name)
                    unvisited.append(iter(calls_in(functions[call.name].body)))
                case Visit.ACTIVE:
                    # path에서 이 함수가 처음 나온 자리부터가 cycle. 끝에 이름을 한 번 더 붙여서
                    # "f -> g -> f"처럼 보여 줌
                    cycle = [*path[path.index(call.name) :], call.name]
                    message = f"function '{call.name}' is recursive ({' -> '.join(cycle)})"
                    diagnostics.report(Code.E401, call.span, message)
                    found = True
                # DONE은 이미 끝까지 본 함수라 여기서 cycle이 생길 수 없음. None은 정의가 없는
                # 이름인데 그건 Checker가 E101로 이미 보고함
                case Visit.DONE | None:
                    pass

    return found
