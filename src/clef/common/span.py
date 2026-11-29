from dataclasses import dataclass


@dataclass(frozen=True, order=True, slots=True)
class Span:
    """소스 안의 한 구간. line, col은 1부터이고 한 토큰은 한 line 안에 있음

    Example:
        `m1 = C4`의 C4 -> Span(line=1, col=6, end_col=8)
    """

    line: int
    col: int
    end_col: int


@dataclass(frozen=True, slots=True)
class SourceFile:
    """파일 이름과 내용

    Example:
        SourceFile("a.clef", "track piano = C4")
    """

    name: str
    text: str
