from collections.abc import Iterator, Sequence
from dataclasses import dataclass

from clef.automata.dfa import Dfa
from clef.automata.nfa import Nfa
from clef.automata.subset import subset_construct
from clef.automata.thompson import thompson
from clef.common.span import Span
from clef.lexer.rules import Rule


@dataclass(frozen=True, slots=True)
class Lexeme:
    """잘라낸 조각 하나. rule이 None이면 어느 규칙에도 안 맞는 글자

    Example:
        Lexeme("C4", Span(1, 1, 3), TokenRule(..., NoteToken))
        Lexeme("?", Span(1, 6, 7), None)
    """

    text: str
    span: Span
    rule: Rule | None


def compile_rules(rules: Sequence[Rule]) -> Dfa:
    """규칙 전부를 DFA 하나로 변환. 앞 규칙이 우선

    Example:
        [time 키워드, IDENT] -> "time"은 0번, "timer"는 1번
    """
    nfa = Nfa()
    start = nfa.new_state()
    for number, rule in enumerate(rules):
        rule_start, rule_end = thompson(nfa, rule.regex)
        nfa.add_eps(start, rule_start)
        nfa.accept[rule_end] = number

    return subset_construct(nfa, start)


def _longest_match(dfa: Dfa, text: str, begin: int) -> tuple[int, int] | None:
    """begin부터 가장 길게 맞는 (끝 위치, 규칙 번호). 없으면 None

    Example:
        "timer", 0 -> (5, IDENT 규칙 번호)
        "?", 0 -> None
    """
    state = 0
    last: tuple[int, int] | None = None
    for position in range(begin, len(text)):
        following = dfa.step(state, text[position])
        if following is None:
            break
        state = following
        if state in dfa.accept:
            last = (position + 1, dfa.accept[state])
    return last


def scan(dfa: Dfa, rules: Sequence[Rule], text: str) -> Iterator[Lexeme]:
    """입력을 앞에서부터 잘라 위치와 함께 냄. 공백과 주석도 냄

    Example:
        "C4 D4" -> "C4", " ", "D4"
        "?" -> rule이 None인 한 글자
    """
    position, line, column = 0, 1, 1

    while position < len(text):
        found = _longest_match(dfa, text, position)
        end, rule = (position + 1, None) if found is None else (found[0], rules[found[1]])
        piece = text[position:end]
        yield Lexeme(piece, Span(line, column, column + len(piece)), rule)

        if piece == "\n":
            line, column = line + 1, 1
        else:
            column += len(piece)
        position = end
