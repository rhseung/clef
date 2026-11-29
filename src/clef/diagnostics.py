from collections.abc import Iterator
from dataclasses import dataclass
from enum import Enum, StrEnum, auto, unique

from clef.common.span import Span

MAX_DIAGNOSTICS = 50


class Severity(StrEnum):
    """오류인지 경고인지

    Example:
        error[E101], warning[W601]
    """

    ERROR = auto()
    WARNING = auto()


@unique
class Code(Enum):
    """에러 코드. 값은 docs/errors.md에 실을 설명

    Example:
        Code.E307.name -> "E307", Code.E307.value -> 설명
    """

    E001 = "unexpected character"
    E002 = "invalid note"
    E003 = "invalid interval"
    E004 = "integer literal too large"
    E005 = "empty program"
    E010 = "unexpected token"
    E011 = "unclosed bracket"
    E012 = "length with zero numerator or denominator"
    E013 = "nesting too deep"
    E101 = "undefined name"
    E102 = "duplicate header"
    E103 = "name defined twice"
    E104 = "unknown instrument"
    E105 = "header value out of range"
    E201 = "operator is not defined for these types"
    E203 = "wrong number or type of arguments"
    E204 = "function body does not match the return type"
    E301 = "wrong measure length"
    E302 = "length is not a whole number of ticks"
    E303 = "pitch outside the instrument range"
    E304 = "tie without a matching note"
    E305 = "too many tracks"
    E306 = "bar line inside a group"
    E307 = "diatonic transposition of a note outside the scale"
    E401 = "recursive function"
    E402 = "repeat count is less than 1"
    E403 = "expansion limit exceeded"
    W601 = "unused definition"
    W602 = "no track"
    W603 = "parallel phrases of different lengths"

    @property
    def severity(self) -> Severity:
        """W로 시작하면 경고

        Example:
            Code.W601 -> warning, Code.E101 -> error
        """
        return Severity.WARNING if self.name.startswith("W") else Severity.ERROR


@dataclass(frozen=True, slots=True)
class Diagnostic:
    """진단 하나

    Example:
        1:21: error[E307]: pitch C#4 is not in the C major scale (use +2st instead)
    """

    span: Span
    code: Code
    message: str
    help: str | None = None

    def __str__(self) -> str:
        """파일 이름을 뺀 한 줄

        >>> str(Diagnostic(Span(1, 21, 22), Code.E307, "message"))
        '1:21: error[E307]: message'
        """
        hint = f" ({self.help})" if self.help else ""
        place = f"{self.span.line}:{self.span.col}"
        return f"{place}: {self.code.severity}[{self.code.name}]: {self.message}{hint}"


class DiagnosticBag:
    """진단 모으는 곳

    Example:
        bag.report(Code.E101, span, "undefined name 'm2'")
        for diagnostic in bag: print(diagnostic)
    """

    def __init__(self) -> None:
        """빈 목록으로 시작"""
        self._items: list[Diagnostic] = []

    def report(self, code: Code, span: Span, message: str, help: str | None = None) -> None:
        """진단 추가

        Example:
            report(Code.E104, span, "unknown instrument 'pino'", "did you mean 'piano'?")
        """
        self._items.append(Diagnostic(span, code, message, help))

    @property
    def has_errors(self) -> bool:
        """경고가 아닌 오류가 있는지

        Example:
            W602만 있으면 False
        """
        return any(d.code.severity is Severity.ERROR for d in self._items)

    def __iter__(self) -> Iterator[Diagnostic]:
        """중복 없이 (줄, 열, 코드) 순

        Example:
            같은 위치의 W602, W601 -> W601, W602
        """
        yield from sorted(
            dict.fromkeys(self._items), key=lambda d: (d.span.line, d.span.col, d.code.name)
        )

    def capped(self) -> tuple[list[Diagnostic], int]:
        """출력할 앞부분과 넘친 개수

        Example:
            진단 53개 -> (앞의 50개, 3)
        """
        ordered = list(self)
        return ordered[:MAX_DIAGNOSTICS], max(0, len(ordered) - MAX_DIAGNOSTICS)
