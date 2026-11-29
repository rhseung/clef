from typing import assert_never

from clef.automata.nfa import Nfa, StateId
from clef.automata.regex import Alt, Chars, Concat, Empty, Epsilon, Regex, Star


def thompson(nfa: Nfa, regex: Regex) -> tuple[StateId, StateId]:
    """정규식을 NFA에 추가하고 시작과 끝 상태를 반환

    Example:
        literal("a") -> (0, 1), 간선 0 -a-> 1
        a|b -> 새 시작과 끝을 두고 두 조각을 ε로 연결
    """
    match regex:
        case Concat(left=left, right=right):
            start, middle = thompson(nfa, left)
            next_start, end = thompson(nfa, right)
            nfa.add_eps(middle, next_start)
            return start, end
        case Alt(left=left, right=right):
            start, end = nfa.new_state(), nfa.new_state()
            for branch in (left, right):
                branch_start, branch_end = thompson(nfa, branch)
                nfa.add_eps(start, branch_start)
                nfa.add_eps(branch_end, end)
            return start, end
        case Star(body=body):
            start, end = nfa.new_state(), nfa.new_state()
            body_start, body_end = thompson(nfa, body)
            nfa.add_eps(start, body_start)
            nfa.add_eps(body_end, body_start)
            nfa.add_eps(start, end)
            nfa.add_eps(body_end, end)
            return start, end
        case Empty():
            return nfa.new_state(), nfa.new_state()
        case Epsilon():
            start, end = nfa.new_state(), nfa.new_state()
            nfa.add_eps(start, end)
            return start, end
        case Chars(chars=chars):
            start, end = nfa.new_state(), nfa.new_state()
            nfa.add_edge(start, chars, end)
            return start, end
        case _:
            assert_never(regex)
