from collections.abc import Iterable

from clef.automata.charset import partition
from clef.automata.dfa import Dfa
from clef.automata.nfa import Nfa, StateId


def eps_closure(nfa: Nfa, states: Iterable[StateId]) -> frozenset[StateId]:
    """ε 간선으로 갈 수 있는 상태 전부

    Example:
        0 -ε-> 1 -ε-> 2 일 때 {0} -> {0, 1, 2}
    """
    closure = set(states)
    pending = list(closure)

    while pending:
        for target in nfa.eps[pending.pop()] - closure:
            closure.add(target)
            pending.append(target)

    return frozenset(closure)


def subset_construct(nfa: Nfa, start: StateId) -> Dfa:
    """NFA를 DFA로 변환

    Example:
        (a|b)*abb -> 상태 5개짜리 DFA
    """
    classes = partition([edge.on for edges in nfa.edges.values() for edge in edges])
    representatives = [chr(c.intervals[0][0]) for c in classes]
    ranges = sorted((lo, index) for index, c in enumerate(classes) for lo, _ in c.intervals)

    first = eps_closure(nfa, [start])
    numbers = {first: 0}
    pending = [first]
    delta: list[tuple[int | None, ...]] = []
    accept: dict[int, int] = {}

    for current in pending:
        rules = [nfa.accept[s] for s in current if s in nfa.accept]
        if rules:
            accept[numbers[current]] = min(rules)

        row = list[int | None]()
        for ch in representatives:
            moved = [e.to for s in current for e in nfa.edges[s] if ch in e.on]
            if not moved:
                row.append(None)
                continue

            target = eps_closure(nfa, moved)
            if target not in numbers:
                numbers[target] = len(numbers)
                pending.append(target)

            row.append(numbers[target])
        delta.append(tuple(row))

    return Dfa(
        starts=tuple(lo for lo, _ in ranges),
        class_ids=tuple(index for _, index in ranges),
        delta=tuple(delta),
        accept=accept,
    )
