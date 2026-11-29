import re
from dataclasses import dataclass
from functools import reduce
from typing import assert_never

from clef.automata.charset import CharSet


class _Operators:
    """정규식 연산자

    Example:
        a + b, a | b, a.star(), a.plus(), a.optional()
    """

    __slots__ = ()

    def __add__(self: Regex, other: Regex) -> Regex:
        """연결

        Example:
            a + b -> ab
        """
        return Concat(self, other)

    def __or__(self: Regex, other: Regex) -> Regex:
        """선택

        Example:
            a | b -> a|b
        """
        return Alt(self, other)

    def star(self: Regex) -> Regex:
        """0번 이상 반복

        Example:
            a.star() -> a*
        """
        return Star(self)

    def plus(self: Regex) -> Regex:
        """1번 이상 반복

        Example:
            a.plus() -> aa*
        """
        return Concat(self, Star(self))

    def optional(self: Regex) -> Regex:
        """있거나 없거나

        Example:
            a.optional() -> a|ε
        """
        return Alt(self, Epsilon())


@dataclass(frozen=True, slots=True)
class Empty(_Operators):
    """아무 문자열도 아님

    Example:
        ""도 "a"도 안 맞음
    """


@dataclass(frozen=True, slots=True)
class Epsilon(_Operators):
    """빈 문자열

    Example:
        ""만 맞음
    """


@dataclass(frozen=True, slots=True)
class Chars(_Operators):
    """집합 안의 글자 하나

    Example:
        [a-z]
    """

    chars: CharSet


@dataclass(frozen=True, slots=True)
class Concat(_Operators):
    """연결

    Example:
        ab
    """

    left: Regex
    right: Regex


@dataclass(frozen=True, slots=True)
class Alt(_Operators):
    """선택

    Example:
        a|b
    """

    left: Regex
    right: Regex


@dataclass(frozen=True, slots=True)
class Star(_Operators):
    """0번 이상 반복

    Example:
        a*: "", "a", "aaa"
    """

    body: Regex


type Regex = Empty | Epsilon | Chars | Concat | Alt | Star


def one_of(*chars: str) -> Regex:
    """주어진 글자 중 하나

    Example:
        one_of("#", "b") -> [#b]
    """
    return Chars(CharSet.of(*chars))


def between(lo: str, hi: str) -> Regex:
    """lo부터 hi까지의 글자 하나

    Example:
        between("0", "9") -> [0-9]
    """
    return Chars(CharSet.range(lo, hi))


def literal(text: str) -> Regex:
    """문자열 그대로인 정규식

    >>> literal("ab") == one_of("a") + one_of("b")
    True
    """
    if not text:
        return Epsilon()
    return reduce(lambda left, right: left + right, (one_of(ch) for ch in text))


def to_pattern(regex: Regex) -> re.Pattern[str]:
    """같은 언어를 re 문법으로 바꿈. 오토마타 검사의 정답

    >>> to_pattern(literal("ab")).pattern
    '[a][b]'
    """

    def source(node: Regex) -> str:
        """노드 하나의 re 문법"""
        match node:
            case Empty():
                return "(?!)"
            case Epsilon():
                return "(?:)"
            case Chars(chars=chars):
                return str(chars) if chars else "(?!)"
            case Concat(left=left, right=right):
                return source(left) + source(right)
            case Alt(left=left, right=right):
                return f"(?:{source(left)}|{source(right)})"
            case Star(body=body):
                return f"(?:{source(body)})*"
            case _:
                assert_never(node)

    return re.compile(source(regex))
