from bisect import bisect_right
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Dfa:
    """문자 대신 문자 종류로 전이하는 DFA

    Example:
        starts=(0, 97, 98), class_ids=(0, 1, 0): "a"만 종류 1, 나머지는 종류 0
    """

    starts: tuple[int, ...]
    class_ids: tuple[int, ...]
    delta: tuple[tuple[int | None, ...], ...]
    accept: dict[int, int]

    def class_of(self, ch: str) -> int:
        """글자가 속한 종류 번호

        Example:
            literal("ab")의 DFA에서 "x"와 "가"는 같은 종류
        """
        return self.class_ids[bisect_right(self.starts, ord(ch)) - 1]

    def step(self, state: int, ch: str) -> int | None:
        """다음 상태. 갈 곳이 없으면 None

        Example:
            literal("ab"): 0 -"a"-> 1, 0 -"b"-> None
        """
        return self.delta[state][self.class_of(ch)]

    def accepts(self, text: str) -> bool:
        """문자열 전체를 받아들이는지

        Example:
            literal("ab"): "ab" -> True, "a" -> False, "abc" -> False
        """
        state = 0

        for ch in text:
            following = self.step(state, ch)
            if following is None:
                return False
            state = following

        return state in self.accept
