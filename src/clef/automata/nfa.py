from dataclasses import dataclass, field

from clef.automata.charset import CharSet

type StateId = int


@dataclass(frozen=True, slots=True)
class Edge:
    """문자 간선

    Example:
        Edge(CharSet.range("a", "z"), 1)  # a~z를 읽고 1번 상태로
    """

    on: CharSet
    to: StateId


@dataclass
class Nfa:
    """ε 간선이 있는 NFA

    Example:
        0 -a-> 1: edges={0: [Edge([a], 1)], 1: []}, eps={0: set(), 1: set()}
    """

    eps: dict[StateId, set[StateId]] = field(default_factory=dict)
    edges: dict[StateId, list[Edge]] = field(default_factory=dict)
    accept: dict[StateId, int] = field(default_factory=dict)
    state_count: int = field(default=0)

    def new_state(self) -> StateId:
        """새 상태 번호

        Example:
            처음 부르면 0, 다음은 1
        """
        state = self.state_count
        self.state_count += 1

        self.eps[state] = set()
        self.edges[state] = []

        return state

    def add_eps(self, source: StateId, target: StateId):
        """ε 간선 추가

        Example:
            add_eps(0, 1)  # 0 -ε-> 1
        """
        self.eps[source].add(target)

    def add_edge(self, source: StateId, on: CharSet, target: StateId):
        """문자 간선 추가

        Example:
            add_edge(0, CharSet.of("a"), 1)  # 0 -a-> 1
        """
        self.edges[source].append(Edge(on, target))
