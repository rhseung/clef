from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import StrEnum
from fractions import Fraction
from typing import ClassVar, override

from clef.common.span import Span
from clef.lexer.token import IntervalUnit, KwKey, KwTempo, KwTime, KwUnit, Token
from clef.music.pitch import Accidental, Letter, Mode


class Type(StrEnum):
    """Clef의 타입

    Example:
        Type("Note") = Type.NOTE
    """

    NOTE = "Note"
    INTERVAL = "Interval"
    PHRASE = "Phrase"
    INT = "Int"
    ERROR = "<error>"


@dataclass(frozen=True, slots=True, kw_only=True)
class Node:
    """AST node. span은 비교에서 뺌

    Example:
        NoteLiteral, Assign, TimeHeader
    """

    span: Span = field(compare=False)


@dataclass(frozen=True, slots=True, kw_only=True)
class ExpressionNode(Node, ABC):
    """식 node. depth와 size를 만들 때 계산

    Example:
        C4 + 2d -> depth 2, size 3
    """

    # describe()가 괄호를 칠지 정할 때 쓰는 우선순위. 클수록 세게 묶임: & 1, 나열 2, + - * 3, 그
    # 밖(literal, 호출 등) 4. child의 값이 필요한 수준보다 작으면 괄호를 침
    precedence: ClassVar[int] = 4
    depth: int = field(init=False, compare=False)
    size: int = field(init=False, compare=False)

    def __post_init__(self) -> None:
        """children에서 depth와 size 계산"""
        children = self.children()
        object.__setattr__(self, "depth", 1 + max((c.depth for c in children), default=0))
        object.__setattr__(self, "size", 1 + sum(c.size for c in children))

    def children(self) -> tuple[Expression, ...]:
        """하위 식들

        Example:
            C4 + 2d -> (C4, 2d)
        """
        return ()

    @abstractmethod
    def describe(self) -> str:
        """SPEC의 AST 표기

        Example:
            C4 + 2d -> Transpose(Note(C4), +2d)
        """


def _wrap(child: Expression, level: int) -> str:
    """결합이 level보다 약하면 괄호"""
    return f"({child})" if child.precedence < level else str(child)


def length_suffix(length: Fraction) -> str:
    """unit의 배수를 소스 표기로

    >>> length_suffix(Fraction(1, 2))
    ':/2'
    >>> length_suffix(Fraction(3, 2))
    ':3/2'
    """
    match length.numerator, length.denominator:
        case 1, 1:
            return ""
        case 1, denominator:
            return f":/{denominator}"
        case numerator, 1:
            return f":{numerator}"
        case numerator, denominator:
            return f":{numerator}/{denominator}"


@dataclass(frozen=True, slots=True, kw_only=True)
class NoteLiteral(ExpressionNode):
    """음

    Example:
        C#4:2~
    """

    letter: Letter
    accidental: Accidental
    octave: int
    length: Fraction = Fraction(1)
    tie: bool = False

    @property
    def name(self) -> str:
        """Example:
        C#4:2~ -> "C#4"
        """
        return f"{self.letter}{self.accidental}{self.octave}"

    @override
    def __str__(self) -> str:
        """Clef 소스 표기"""
        return f"{self.name}{length_suffix(self.length)}{'~' if self.tie else ''}"

    @override
    def describe(self) -> str:
        """Example:
        C4:/2~ -> Note(C4, 1/2, tie)
        """
        parts = [self.name]
        if self.length != 1:
            parts.append(str(self.length))
        if self.tie:
            parts.append("tie")
        return f"Note({', '.join(parts)})"


@dataclass(frozen=True, slots=True, kw_only=True)
class RestLiteral(ExpressionNode):
    """쉼표

    Example:
        _:2
    """

    length: Fraction = Fraction(1)

    @override
    def __str__(self) -> str:
        """Clef 소스 표기"""
        return f"_{length_suffix(self.length)}"

    @override
    def describe(self) -> str:
        """Example:
        _:2 -> Rest(2)
        """
        return "Rest" if self.length == 1 else f"Rest({self.length})"


@dataclass(frozen=True, slots=True, kw_only=True)
class IntLiteral(ExpressionNode):
    """정수

    Example:
        3
    """

    value: int

    @override
    def __str__(self) -> str:
        """Clef 소스 표기"""
        return str(self.value)

    @override
    def describe(self) -> str:
        """Example:
        3 -> 3
        """
        return str(self)


@dataclass(frozen=True, slots=True, kw_only=True)
class IntervalLiteral(ExpressionNode):
    """음정

    Example:
        2d, 3st
    """

    size_: int
    unit: IntervalUnit

    @override
    def __str__(self) -> str:
        """Clef 소스 표기"""
        return f"{self.size_}{self.unit}"

    @override
    def describe(self) -> str:
        """Example:
        2d -> 2d
        """
        return str(self)


@dataclass(frozen=True, slots=True, kw_only=True)
class Variable(ExpressionNode):
    """이름 참조

    Example:
        m1
    """

    name: str

    @override
    def __str__(self) -> str:
        """Clef 소스 표기"""
        return self.name

    @override
    def describe(self) -> str:
        """Example:
        m1 -> Variable(m1)
        """
        return f"Variable({self.name})"


@dataclass(frozen=True, slots=True, kw_only=True)
class Call(ExpressionNode):
    """함수 호출

    Example:
        f(m1, 2)
    """

    name: str
    arguments: tuple[Expression, ...]

    @override
    def children(self) -> tuple[Expression, ...]:
        """하위 식들"""
        return self.arguments

    @override
    def __str__(self) -> str:
        """Clef 소스 표기"""
        return f"{self.name}({', '.join(map(str, self.arguments))})"

    @override
    def describe(self) -> str:
        """Example:
        f(m1) -> Call(f, [Variable(m1)])
        """
        arguments = ", ".join(argument.describe() for argument in self.arguments)
        return f"Call({self.name}, [{arguments}])"


@dataclass(frozen=True, slots=True, kw_only=True)
class BarMark(ExpressionNode):
    """마디선

    Example:
        |
    """

    precedence = 2

    @override
    def __str__(self) -> str:
        """Clef 소스 표기"""
        return "|"

    @override
    def describe(self) -> str:
        """Example:
        | -> Bar
        """
        return "Bar"


@dataclass(frozen=True, slots=True, kw_only=True)
class Sequence(ExpressionNode):
    """나열

    Example:
        C4 E4 G4
    """

    precedence = 2
    items: tuple[Expression, ...]

    @override
    def children(self) -> tuple[Expression, ...]:
        """하위 식들"""
        return self.items

    @override
    def __str__(self) -> str:
        """Clef 소스 표기"""
        return " ".join("|" if isinstance(i, BarMark) else _wrap(i, 3) for i in self.items)

    @override
    def describe(self) -> str:
        """Example:
        C4 E4 -> Sequence[Note(C4), Note(E4)]
        """
        return f"Sequence[{', '.join(item.describe() for item in self.items)}]"


@dataclass(frozen=True, slots=True, kw_only=True)
class Parallel(ExpressionNode):
    """동시에 연주

    Example:
        m1 & m2
    """

    precedence = 1
    left: Expression
    right: Expression
    operator_span: Span = field(compare=False)

    @override
    def children(self) -> tuple[Expression, ...]:
        """하위 식들"""
        return (self.left, self.right)

    @override
    def __str__(self) -> str:
        """Clef 소스 표기"""
        return f"{_wrap(self.left, 1)} & {_wrap(self.right, 2)}"

    @override
    def describe(self) -> str:
        """Example:
        m1 & m2 -> Parallel(Variable(m1), Variable(m2))
        """
        return f"Parallel({self.left.describe()}, {self.right.describe()})"


@dataclass(frozen=True, slots=True, kw_only=True)
class Transpose(ExpressionNode):
    """이조

    Example:
        m1 + 2d
    """

    precedence = 3
    operand: Expression
    sign: int
    amount: Expression
    operator_span: Span = field(compare=False)

    @override
    def children(self) -> tuple[Expression, ...]:
        """하위 식들"""
        return (self.operand, self.amount)

    @override
    def __str__(self) -> str:
        """Clef 소스 표기"""
        op = "+" if self.sign > 0 else "-"
        return f"{_wrap(self.operand, 3)} {op} {_wrap(self.amount, 4)}"

    @override
    def describe(self) -> str:
        """Example:
        m1 + 2d -> Transpose(Variable(m1), +2d)
        """
        operator = "+" if self.sign > 0 else "-"
        return f"Transpose({self.operand.describe()}, {operator}{self.amount.describe()})"


@dataclass(frozen=True, slots=True, kw_only=True)
class Repeat(ExpressionNode):
    """반복

    Example:
        m1 * 4
    """

    precedence = 3
    operand: Expression
    count: Expression
    operator_span: Span = field(compare=False)

    @override
    def children(self) -> tuple[Expression, ...]:
        """하위 식들"""
        return (self.operand, self.count)

    @override
    def __str__(self) -> str:
        """Clef 소스 표기"""
        return f"{_wrap(self.operand, 3)} * {_wrap(self.count, 4)}"

    @override
    def describe(self) -> str:
        """Example:
        m1 * 4 -> Repeat(Variable(m1), 4)
        """
        return f"Repeat({self.operand.describe()}, {self.count.describe()})"


@dataclass(frozen=True, slots=True, kw_only=True)
class Group(ExpressionNode):
    """전체 길이를 정한 묶음

    Example:
        [C4 E4 G4]:1
    """

    body: Expression
    length: Fraction

    @override
    def children(self) -> tuple[Expression, ...]:
        """하위 식들"""
        return (self.body,)

    @override
    def __str__(self) -> str:
        """Clef 소스 표기"""
        return f"[{self.body}]{length_suffix(self.length) or ':1'}"

    @override
    def describe(self) -> str:
        """Example:
        [C4 E4]:1 -> Group(Sequence[Note(C4), Note(E4)], 1)
        """
        return f"Group({self.body.describe()}, {self.length})"


type Expression = (
    NoteLiteral
    | RestLiteral
    | IntLiteral
    | IntervalLiteral
    | Variable
    | Call
    | BarMark
    | Sequence
    | Parallel
    | Transpose
    | Repeat
    | Group
)


@dataclass(frozen=True, slots=True, kw_only=True)
class TimeHeader(Node):
    """박자표

    Example:
        time 3/4
    """

    keyword: ClassVar[type[Token]] = KwTime
    numerator: int
    denominator: int

    @override
    def __str__(self) -> str:
        """Clef 소스 표기"""
        return f"{self.keyword.spelling} {self.numerator}/{self.denominator}"


@dataclass(frozen=True, slots=True, kw_only=True)
class KeyHeader(Node):
    """조성

    Example:
        key A minor
    """

    keyword: ClassVar[type[Token]] = KwKey
    letter: Letter
    accidental: Accidental
    mode: Mode

    @override
    def __str__(self) -> str:
        """Clef 소스 표기"""
        return f"{self.keyword.spelling} {self.letter}{self.accidental} {self.mode}"


@dataclass(frozen=True, slots=True, kw_only=True)
class TempoHeader(Node):
    """빠르기

    Example:
        tempo 90
    """

    keyword: ClassVar[type[Token]] = KwTempo
    bpm: int

    @override
    def __str__(self) -> str:
        """Clef 소스 표기"""
        return f"{self.keyword.spelling} {self.bpm}"


@dataclass(frozen=True, slots=True, kw_only=True)
class UnitHeader(Node):
    """기준 길이

    Example:
        unit 1/8
    """

    keyword: ClassVar[type[Token]] = KwUnit
    numerator: int
    denominator: int

    @override
    def __str__(self) -> str:
        """Clef 소스 표기"""
        return f"{self.keyword.spelling} {self.numerator}/{self.denominator}"


type HeaderDeclaration = TimeHeader | KeyHeader | TempoHeader | UnitHeader


@dataclass(frozen=True, slots=True, kw_only=True)
class Parameter(Node):
    """매개변수

    Example:
        p: Phrase
    """

    name: str
    type_: Type

    @override
    def __str__(self) -> str:
        """Clef 소스 표기"""
        return f"{self.name}: {self.type_}"


@dataclass(frozen=True, slots=True, kw_only=True)
class Assign(Node):
    """이름 정의

    Example:
        m1 = C4 E4
    """

    name: str
    expression: Expression

    @override
    def __str__(self) -> str:
        """Clef 소스 표기"""
        return f"{self.name} = {self.expression}"

    def describe(self) -> str:
        """Example:
        m1 = C4 -> Assign(m1, Note(C4))
        """
        return f"Assign({self.name}, {self.expression.describe()})"


@dataclass(frozen=True, slots=True, kw_only=True)
class Definition(Node):
    """함수 정의

    Example:
        def f(p: Phrase): Phrase = p * 2
    """

    name: str
    parameters: tuple[Parameter, ...]
    return_type: Type
    body: Expression
    name_span: Span = field(compare=False)

    @override
    def __str__(self) -> str:
        """Clef 소스 표기"""
        parameters = ", ".join(map(str, self.parameters))
        return f"def {self.name}({parameters}): {self.return_type} = {self.body}"

    def describe(self) -> str:
        """Example:
        def f(p: Phrase): Phrase = p -> Definition(f, [p: Phrase], Phrase, Variable(p))
        """
        parameters = ", ".join(map(str, self.parameters))
        return (
            f"Definition({self.name}, [{parameters}], {self.return_type}, {self.body.describe()})"
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class TrackStatement(Node):
    """트랙

    Example:
        track piano = m1
    """

    instrument: str
    expression: Expression
    instrument_span: Span = field(compare=False)

    @override
    def __str__(self) -> str:
        """Clef 소스 표기"""
        return f"track {self.instrument} = {self.expression}"

    def describe(self) -> str:
        """Example:
        track piano = m1 -> Track(piano, Variable(m1))
        """
        return f"Track({self.instrument}, {self.expression.describe()})"


type Statement = Assign | Definition | TrackStatement


@dataclass(frozen=True, slots=True)
class Program:
    """프로그램 전체. header와 statement를 나눠 가짐

    Example:
        key C, m1 = C4
    """

    headers: tuple[HeaderDeclaration, ...]
    statements: tuple[Statement, ...]

    @override
    def __str__(self) -> str:
        """Clef 소스 표기"""
        return "".join(f"{line}\n" for line in (*self.headers, *self.statements))

    def describe(self) -> str:
        """statement마다 한 줄"""
        return "\n".join(statement.describe() for statement in self.statements)
