from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import ClassVar, override

from clef.automata.regex import Regex, between, literal, one_of
from clef.common.span import Span
from clef.music.pitch import Accidental, Letter

RULES: list[tuple[Regex, type[Token]]] = []


def pattern[T: Token](source: Regex | str) -> Callable[[type[T]], type[T]]:
    """토큰 클래스를 렉서 규칙으로 등록. 문자열이면 그 글자 그대로이고 spelling에 남김

    Example:
        @pattern("+")
        class Plus(Token): ...
    """

    def register(token: type[T]) -> type[T]:
        """RULES에 추가"""
        match source:
            case str():
                token.spelling = source
                regex = literal(source)
            case _:
                regex = source
        RULES.append((regex, token))
        return token

    return register


@dataclass(frozen=True, slots=True, kw_only=True)
class Token:
    """토큰의 바탕 클래스

    Example:
        1:6 NOTE C#4
    """

    kind: ClassVar[str]
    spelling: ClassVar[str | None] = None  # 글자가 정해진 토큰만 가짐
    lexeme: str
    span: Span
    space_before: bool = False

    def __str__(self) -> str:
        """--phase lex의 한 줄

        >>> str(Plus(lexeme="+", span=Span(1, 2, 3)))
        '1:2 PLUS +'
        """
        return f"{self.span.line}:{self.span.col} {self.kind} {self.lexeme}"

    @classmethod
    def from_lexeme(cls, lexeme: str, span: Span, space_before: bool = False) -> Token:
        """잘라낸 글자로 토큰 생성

        Example:
            Plus.from_lexeme("+", Span(1, 4, 5))
        """
        return cls(lexeme=lexeme, span=span, space_before=space_before)


_digit = between("0", "9")
_lower = between("a", "z")
_letter = between("A", "G")
_accidental = one_of("#", "b")
_ident_tail = _lower | between("A", "Z") | _digit | one_of("_")


@pattern(literal("\n"))
class Newline(Token):
    """문장의 끝. `(`, `[` 안에서는 만들지 않고 연속된 줄바꿈은 하나로 합친다"""

    kind = "NEWLINE"

    @override
    def __str__(self) -> str:
        r"""줄바꿈은 글자로 표기

        Example:
            1:9 NEWLINE \n
        """
        return f"{self.span.line}:{self.span.col} {self.kind} \\n"


@pattern("time")
class KwTime(Token):
    """`time 3/4` 박자표 헤더"""

    kind = "KW_TIME"


@pattern("key")
class KwKey(Token):
    """`key A minor` 조성 헤더"""

    kind = "KW_KEY"


@pattern("tempo")
class KwTempo(Token):
    """`tempo 90` 빠르기 헤더"""

    kind = "KW_TEMPO"


@pattern("unit")
class KwUnit(Token):
    """`unit 1/8` 기준 길이 헤더"""

    kind = "KW_UNIT"


@pattern("track")
class KwTrack(Token):
    """`track piano = m1` 트랙 문장"""

    kind = "KW_TRACK"


@pattern("def")
class KwDef(Token):
    """`def f(p: Phrase): Phrase = p` 함수 정의"""

    kind = "KW_DEF"


@pattern("major")
class KwMajor(Token):
    """`key G major`"""

    kind = "KW_MAJOR"


@pattern("minor")
class KwMinor(Token):
    """`key A minor`"""

    kind = "KW_MINOR"


@pattern("Note")
class KwNote(Token):
    """Note 타입

    Example:
        `n: Note`
    """

    kind = "KW_NOTE"


@pattern("Interval")
class KwInterval(Token):
    """Interval 타입

    Example:
        `i: Interval`
    """

    kind = "KW_INTERVAL"


@pattern("Phrase")
class KwPhrase(Token):
    """Phrase 타입

    Example:
        `p: Phrase`
    """

    kind = "KW_PHRASE"


@pattern("Int")
class KwInt(Token):
    """Int 타입

    Example:
        `k: Int`
    """

    kind = "KW_INT"


class IntervalUnit(StrEnum):
    """온음계 계단(d)이나 반음(st)

    Example:
        2d, 3st
    """

    DIATONIC = "d"
    SEMITONE = "st"


@pattern(_letter + _accidental.optional() + _digit)
@dataclass(frozen=True, slots=True, kw_only=True)
class NoteToken(Token):
    """C#4, Bb3"""

    kind = "NOTE"
    letter: Letter
    accidental: Accidental
    octave: int

    @classmethod
    @override
    def from_lexeme(cls, lexeme: str, span: Span, space_before: bool = False) -> Token:
        """음이름, 임시표, 옥타브 분리

        >>> NoteToken.from_lexeme("C#4", Span(1, 1, 4)).octave
        4
        """
        return cls(
            lexeme=lexeme,
            span=span,
            space_before=space_before,
            letter=Letter(lexeme[0]),
            accidental=Accidental(lexeme[1:-1]),
            octave=int(lexeme[-1]),
        )


@pattern(_letter + _accidental.optional())
@dataclass(frozen=True, slots=True, kw_only=True)
class PitchClassToken(Token):
    """C, F#, Bb"""

    kind = "PITCHCLASS"
    letter: Letter
    accidental: Accidental

    @classmethod
    @override
    def from_lexeme(cls, lexeme: str, span: Span, space_before: bool = False) -> Token:
        """음이름과 임시표 분리

        Example:
            "Bb" -> letter=B, accidental=b
        """
        return cls(
            lexeme=lexeme,
            span=span,
            space_before=space_before,
            letter=Letter(lexeme[0]),
            accidental=Accidental(lexeme[1:]),
        )


@pattern(_digit.plus() + (literal("d") | literal("st")))
@dataclass(frozen=True, slots=True, kw_only=True)
class IntervalToken(Token):
    """2d, 3st"""

    kind = "INTERVAL"
    size: int
    unit: IntervalUnit

    @classmethod
    @override
    def from_lexeme(cls, lexeme: str, span: Span, space_before: bool = False) -> Token:
        """크기와 단위 분리

        >>> IntervalToken.from_lexeme("3st", Span(1, 1, 4)).size
        3
        """
        unit = IntervalUnit.SEMITONE if lexeme.endswith("st") else IntervalUnit.DIATONIC
        digits = lexeme.removesuffix(unit)
        return cls(
            lexeme=lexeme,
            span=span,
            space_before=space_before,
            size=int(digits.lstrip("0") or "0"),
            unit=unit,
        )


@pattern(_digit.plus())
@dataclass(frozen=True, slots=True, kw_only=True)
class IntToken(Token):
    """4, 480"""

    kind = "INT"
    value: int

    @classmethod
    @override
    def from_lexeme(cls, lexeme: str, span: Span, space_before: bool = False) -> Token:
        """정수 값 읽기

        Example:
            "007" -> value=7
        """
        value = int(lexeme.lstrip("0") or "0")
        return cls(lexeme=lexeme, span=span, space_before=space_before, value=value)


@pattern(_lower + _ident_tail.star())
class IdentToken(Token):
    """m1, c4, bass_line"""

    kind = "IDENT"


@pattern("_")
class Rest(Token):
    """`_`, `_:2` 쉼표"""

    kind = "REST"


@pattern("=")
class Eq(Token):
    """`m1 = C4` 정의와 트랙의 ="""

    kind = "EQ"


@pattern("+")
class Plus(Token):
    """`m1 + 2d` 위로 이조"""

    kind = "PLUS"


@pattern("-")
class Minus(Token):
    """`m1 - 3st` 아래로 이조. 음수 리터럴은 없다"""

    kind = "MINUS"


@pattern("*")
class Star(Token):
    """`(C4 E4)*2` 반복"""

    kind = "STAR"


@pattern("&")
class Amp(Token):
    """`m1 & m2` 병렬. 우선순위가 가장 낮다"""

    kind = "AMP"


@pattern(":")
class Colon(Token):
    """`C4:2` 길이 접미사, `p: Phrase` 타입 표기"""

    kind = "COLON"


@pattern("/")
class Slash(Token):
    """`time 3/4`, `C4:3/2` 분수. 어느 쪽인지는 파서가 정한다"""

    kind = "SLASH"


@pattern("(")
class LParen(Token):
    """`f(m1)` 앞에 공백이 없으면 호출, 있으면 괄호"""

    kind = "LPAREN"


@pattern(")")
class RParen(Token):
    """`)`

    Example:
        `f(m1)`
    """

    kind = "RPAREN"


@pattern("[")
class LBracket(Token):
    """`[A4 B4 C5]:2` 묶음. 뒤에 길이가 반드시 붙는다"""

    kind = "LBRACKET"


@pattern("]")
class RBracket(Token):
    """`]`

    Example:
        `[C4 D4]:1`
    """

    kind = "RBRACKET"


@pattern(",")
class Comma(Token):
    """`up(m1, 2d)` 인자와 매개변수 구분"""

    kind = "COMMA"


@pattern("|")
class Bar(Token):
    """`C4 D4 E4 F4 |` 마디선. 앞 마디의 길이를 검사한다"""

    kind = "BAR"


@pattern("~")
class Tie(Token):
    """`E4~ E4` 붙임줄. 다음 같은 높이의 음과 잇는다"""

    kind = "TIE"


class Eof(Token):
    """입력의 끝"""

    kind = "EOF"
