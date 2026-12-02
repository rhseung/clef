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
    state = dict.fromkeys(functions, Visit.NEW)
    found = False

    for root in functions:
        if state[root] is not Visit.NEW:
            continue

        # 함수가 수천 개 이어지면 재귀 함수는 Python의 재귀 한도에 걸리므로 stack을 직접 둔다.
        # unvisited[i]는 path[i]의 본문에서 아직 보지 않은 호출이다
        state[root] = Visit.ACTIVE
        path: list[str] = [root]
        unvisited: list[Iterator[ast.Call]] = [iter(calls_in(functions[root].body))]

        while unvisited:
            call = next(unvisited[-1], None)
            if call is None:
                state[path.pop()] = Visit.DONE
                unvisited.pop()
                continue

            match state.get(call.name):
                case Visit.NEW:
                    state[call.name] = Visit.ACTIVE
                    path.append(call.name)
                    unvisited.append(iter(calls_in(functions[call.name].body)))
                case Visit.ACTIVE:
                    cycle = [*path[path.index(call.name) :], call.name]
                    message = f"function '{call.name}' is recursive ({' -> '.join(cycle)})"
                    diagnostics.report(Code.E401, call.span, message)
                    found = True
                case Visit.DONE | None:
                    pass

    return found
