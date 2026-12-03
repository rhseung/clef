from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from enum import Enum, auto
from fractions import Fraction
from typing import assert_never

from clef import ast
from clef.ast import Type
from clef.check.calls import check_expansion
from clef.check.recursion import report_recursion
from clef.check.types import Header, Operator, accepts, result_type
from clef.common.span import Span
from clef.diagnostics import Code, DiagnosticBag
from clef.music.instruments import Instrument
from clef.music.pitch import Key

# tempo로 받는 범위와, did you mean을 띄울 최대 edit distance
MIN_TEMPO = 4
MAX_TEMPO = 1000
MAX_SUGGESTION_DISTANCE = 2


class SymbolKind(Enum):
    """전역 이름의 종류

    Example:
        m1 = C4 -> VARIABLE, def f(...) -> FUNCTION
    """

    VARIABLE = auto()
    FUNCTION = auto()


@dataclass(slots=True)
class Symbol:
    """symbol table의 한 칸. type_은 변수의 타입이나 함수의 반환 타입

    Example:
        def f(p: Phrase): Note = ... -> Symbol(FUNCTION, Type.NOTE, span, (p,))
    """

    kind: SymbolKind
    type_: Type
    span: Span
    parameters: tuple[ast.Parameter, ...] = ()
    used: bool = False


@dataclass(frozen=True, slots=True)
class CheckResult:
    """검사 결과. bindings가 --phase sema의 출력

    Example:
        m1 = C4 E4 -> bindings ["m1 : Phrase"]
    """

    header: Header
    functions: dict[str, ast.Definition]
    bindings: list[str]


def edit_distance(left: str, right: str) -> int:
    """Levenshtein 거리

    >>> edit_distance("pino", "piano")
    1
    """
    # DP 표를 통째로 만들지 않고 두 줄(previous, current)만 들고 감. previous[j]는 left의 앞
    # i-1글자를 right의 앞 j글자로 바꾸는 최소 횟수
    previous = list(range(len(right) + 1))
    for row, left_character in enumerate(left, 1):
        current = [row]
        for column, right_character in enumerate(right, 1):
            # 세 후보는 차례로 삭제, 삽입, 교체. 글자가 같으면 교체 비용이 0
            current.append(
                min(
                    previous[column] + 1,
                    current[column - 1] + 1,
                    previous[column - 1] + (left_character != right_character),
                )
            )
        previous = current
    return previous[-1]


def did_you_mean(name: str, candidates: Iterable[str]) -> str | None:
    """거리가 2 이하인 가장 가까운 이름으로 만든 도움말

    >>> did_you_mean("pino", ["piano", "bass"])
    "did you mean 'piano'?"
    >>> did_you_mean("xylophone", ["piano", "bass"]) is None
    True
    """
    best, distance = None, MAX_SUGGESTION_DISTANCE + 1
    for candidate in candidates:
        # 글자 수 차이만큼은 무조건 넣거나 빼야 하니까 거리가 그보다 작을 수 없음. 그래서 길이
        # 차이가 이미 지금 최선 이상이면 계산 자체를 건너뜀
        if abs(len(candidate) - len(name)) < distance:
            found = edit_distance(name, candidate)
            if found < distance:
                best, distance = candidate, found
    return None if best is None else f"did you mean '{best}'?"


def _is_power_of_two(value: int) -> bool:
    """Example:
    8 -> True, 6 -> False
    """
    # 2의 거듭제곱은 bit가 하나만 켜져 있어서 1을 빼고 &하면 0이 됨. 8 = 1000, 7 = 0111
    return value > 0 and value & (value - 1) == 0


@dataclass(eq=False)
class Checker:
    """이름과 타입 검사

    Example:
        Checker(program, diagnostics).check() -> CheckResult
    """

    program: ast.Program
    diagnostics: DiagnosticBag
    _globals: dict[str, Symbol] = field(default_factory=dict, init=False)
    _functions: dict[str, ast.Definition] = field(default_factory=dict, init=False)
    _bindings: list[str] = field(default_factory=list, init=False)

    def check(self) -> CheckResult:
        """header, 선언, statement, 재귀, 펼친 깊이, 경고 순으로 검사"""
        # 순서가 중요함. _declare가 함수 이름을 전부 먼저 등록해 둬야 뒤에 정의한 함수를 앞에서
        # 불러도 E101이 안 남. 변수는 반대로 아래 loop를 돌면서 등록하기 때문에 정의보다 먼저 쓰면
        # E101
        header = self._header()
        duplicates = self._declare()
        roots: list[ast.Expression] = []
        has_track = False
        for statement in self.program.statements:
            match statement:
                case ast.Assign(name=name, expression=expression):
                    found = self._type_of(expression, {})
                    roots.append(expression)
                    # E103으로 보고한 중복 정의는 symbol table에 다시 넣지 않음. 첫 정의가 살아
                    # 있어야 하니까.
                    # in 대신 is로 보는 이유: AST의 ==는 span을 비교하지 않아서, in을 쓰면 글자가
                    # 똑같은 첫 번째 줄까지 중복으로 잡혀 버림
                    if not any(statement is duplicate for duplicate in duplicates):
                        self._globals[name] = Symbol(SymbolKind.VARIABLE, found, statement.span)
                        self._bindings.append(f"{name} : {found}")
                case ast.Definition():
                    self._definition(statement)
                case ast.TrackStatement():
                    has_track = True
                    roots.append(statement.expression)
                    self._track(statement)
                case _:
                    assert_never(statement)

        # 재귀가 있으면 펼친 크기가 끝이 없어서 잴 수 없음. 그때는 expansion 검사를 건너뜀
        if not report_recursion(self._functions, self.diagnostics):
            check_expansion(self._functions, roots, self.diagnostics)
        # used는 _variable과 _call이 이름을 찾을 때마다 켜 둔 것. 끝까지 꺼져 있으면 W601
        for name, symbol in self._globals.items():
            if not symbol.used:
                message = f"'{name}' is defined but never used"
                self.diagnostics.report(Code.W601, symbol.span, message)
        # track이 없으면 소리가 안 나는 program. 가리킬 자리가 따로 없어서 파일 맨 앞(1:1)에 붙임
        if not has_track:
            self.diagnostics.report(Code.W602, Span(1, 1, 1), "no track is defined")
        return CheckResult(header, self._functions, self._bindings)

    def _header(self) -> Header:
        """header 확정. 두 번 쓰면 E102, 범위 밖이면 E105

        Example:
            tempo 0 -> E105, tempo 90 두 번 -> E102
        """
        # 기본값에서 시작해서 실제로 쓴 header만 replace로 덮어씀 (Header가 frozen이라 새로 만듦).
        # 값이 잘못됐으면 오류만 내고 기본값을 그대로 둬서 뒤 검사가 계속 돌 수 있게 함
        header = Header()
        seen: set[type[ast.HeaderDeclaration]] = set()
        for declaration in self.program.headers:
            # header 종류는 class로 구분함. 같은 class가 또 나오면 중복이고, 뒤에 쓴 것은 버리고
            # 첫 값을 유지
            if type(declaration) in seen:
                message = f"duplicate header '{declaration.keyword.spelling}'"
                self.diagnostics.report(Code.E102, declaration.span, message)
                continue
            seen.add(type(declaration))
            match declaration:
                case ast.TimeHeader(numerator=numerator, denominator=denominator):
                    if numerator < 1:
                        self._invalid(declaration, "the numerator must be at least 1")
                    elif not _is_power_of_two(denominator):
                        self._invalid(declaration, "the denominator must be a power of two")
                    else:
                        header = replace(
                            header, time_numerator=numerator, time_denominator=denominator
                        )
                case ast.UnitHeader(numerator=numerator, denominator=denominator):
                    if numerator >= 1 and denominator >= 1:
                        header = replace(header, unit=Fraction(numerator, denominator))
                    else:
                        self._invalid(declaration, "both numbers must be at least 1")
                case ast.TempoHeader(bpm=bpm):
                    if MIN_TEMPO <= bpm <= MAX_TEMPO:
                        header = replace(header, tempo=bpm)
                    else:
                        reason = f"the tempo must be from {MIN_TEMPO} to {MAX_TEMPO}"
                        self._invalid(declaration, reason)
                case ast.KeyHeader(letter=letter, accidental=accidental, mode=mode):
                    header = replace(header, key=Key(letter, accidental, mode))
                case _:
                    assert_never(declaration)
        return header

    def _invalid(self, declaration: ast.HeaderDeclaration, reason: str) -> None:
        """Example:
        tempo 0 -> "invalid header 'tempo 0': the tempo must be from 4 to 1000"
        """
        message = f"invalid header '{declaration}': {reason}"
        self.diagnostics.report(Code.E105, declaration.span, message)

    def _declare(self) -> list[ast.Statement]:
        """함수를 먼저 등록하고 두 번 정의한 이름을 E103으로 보고. 중복인 statement를 반환

        Example:
            m1 = C4, m1 = D4 -> 둘째 줄에 "'m1' is already defined at line 1"
        """
        first: dict[str, int] = {}
        duplicates: list[ast.Statement] = []
        for statement in self.program.statements:
            if isinstance(statement, ast.TrackStatement):
                continue
            # 오류가 가리킬 자리. 함수는 이름 부분만, 변수는 statement 전체
            span = statement.name_span if isinstance(statement, ast.Definition) else statement.span
            if statement.name in first:
                message = f"'{statement.name}' is already defined at line {first[statement.name]}"
                self.diagnostics.report(Code.E103, span, message)
                duplicates.append(statement)
                continue
            first[statement.name] = span.line
            # 함수만 여기서 미리 등록함. 변수는 check()의 loop에서 타입을 구한 다음에 등록
            if isinstance(statement, ast.Definition):
                self._functions[statement.name] = statement
                self._globals[statement.name] = Symbol(
                    SymbolKind.FUNCTION, statement.return_type, span, statement.parameters
                )
        return duplicates

    def _definition(self, definition: ast.Definition) -> None:
        """본문 타입이 반환 타입과 다르면 E204, parameter 이름이 겹치면 E103

        Example:
            def f(p: Phrase): Note = p -> E204
        """
        parameters: dict[str, Type] = {}
        for parameter in definition.parameters:
            if parameter.name in parameters:
                message = f"'{parameter.name}' is already defined at line {parameter.span.line}"
                self.diagnostics.report(Code.E103, parameter.span, message)
            parameters[parameter.name] = parameter.type_
        # 본문은 parameter를 local scope로 주고 검사함. 전역 이름도 보이지만 이름이 같으면
        # parameter가 먼저
        found = self._type_of(definition.body, parameters)
        if not accepts(definition.return_type, found):
            message = (
                f"function '{definition.name}' returns {definition.return_type}, "
                f"but its body has type {found}"
            )
            self.diagnostics.report(Code.E204, definition.body.span, message)
        signature = ", ".join(str(parameter.type_) for parameter in definition.parameters)
        self._bindings.append(f"{definition.name} : ({signature}) -> {definition.return_type}")

    def _track(self, track: ast.TrackStatement) -> None:
        """악기 이름이 없으면 E104, 식이 Note나 Phrase가 아니면 E201

        Example:
            track pino = C4 -> E104 (did you mean 'piano'?)
        """
        if Instrument.find(track.instrument) is None:
            names = [instrument.name.lower() for instrument in Instrument]
            self.diagnostics.report(
                Code.E104,
                track.instrument_span,
                f"unknown instrument '{track.instrument}'",
                did_you_mean(track.instrument, names),
            )
        found = self._type_of(track.expression, {})
        if not accepts(Type.PHRASE, found):
            message = f"track must be Note or Phrase, found {found}"
            self.diagnostics.report(Code.E201, track.expression.span, message)
        self._bindings.append(f"track {track.instrument} : {found}")

    def _type_of(self, expression: ast.Expression, parameters: dict[str, Type]) -> Type:
        """식의 타입. 오류를 보고한 식은 Type.ERROR라서 같은 원인이 이어지지 않음

        Example:
            C4 + 2d -> Note, m1 * 2 -> Phrase, C4 + C4 -> E201과 <error>
        """
        # AST를 재귀로 내려가면서 타입을 bottom-up으로 정함 (synthesized attribute). literal은
        # 타입이 정해져 있고, 연산은 child의 타입을 먼저 구한 뒤 _operator로 표를 봄
        match expression:
            case ast.NoteLiteral():
                return Type.NOTE
            # 쉼표와 마디선은 pitch가 없어서 Note가 아니라 Phrase로 침
            case ast.RestLiteral() | ast.BarMark():
                return Type.PHRASE
            case ast.IntLiteral():
                return Type.INT
            case ast.IntervalLiteral():
                return Type.INTERVAL
            case ast.Variable():
                return self._variable(expression, parameters)
            case ast.Call():
                return self._call(expression, parameters)
            case ast.Sequence(items=items):
                for item in items:
                    self._require_phrase(item, parameters, "sequence items must be Note or Phrase")
                return Type.PHRASE
            case ast.Group(body=body):
                self._require_phrase(body, parameters, "group body must be Note or Phrase")
                return Type.PHRASE
            case ast.Parallel(left=left, right=right):
                types = (self._type_of(left, parameters), self._type_of(right, parameters))
                hint = "expected Note or Phrase on both sides"
                return self._operator(Operator.PARALLEL, "&", expression.operator_span, types, hint)
            case ast.Transpose(operand=operand, sign=sign, amount=amount):
                types = (self._type_of(operand, parameters), self._type_of(amount, parameters))
                symbol = "+" if sign > 0 else "-"
                hint = "expected (Note + Interval) or (Phrase + Interval)"
                return self._operator(
                    Operator.TRANSPOSE, symbol, expression.operator_span, types, hint
                )
            case ast.Repeat(operand=operand, count=count):
                types = (self._type_of(operand, parameters), self._type_of(count, parameters))
                hint = "expected (Note * Int) or (Phrase * Int)"
                return self._operator(Operator.REPEAT, "*", expression.operator_span, types, hint)
            case _:
                assert_never(expression)

    def _operator(
        self, operator: Operator, symbol: str, span: Span, types: tuple[Type, Type], hint: str
    ) -> Type:
        """이항 연산의 결과 타입. 표에 없으면 E201

        Example:
            C4 + C4 -> "operator '+' is not defined for (Note, Note)"
        """
        found = result_type(operator, *types)
        if found is None:
            message = f"operator '{symbol}' is not defined for ({types[0]}, {types[1]})"
            self.diagnostics.report(Code.E201, span, message, hint)
            return Type.ERROR
        return found

    def _require_phrase(
        self, expression: ast.Expression, parameters: dict[str, Type], rule: str
    ) -> None:
        """Note나 Phrase가 아니면 E201

        Example:
            C4 2d -> "sequence items must be Note or Phrase, found Interval"
        """
        found = self._type_of(expression, parameters)
        if not accepts(Type.PHRASE, found):
            self.diagnostics.report(Code.E201, expression.span, f"{rule}, found {found}")

    def _undefined(self, name: str, span: Span, candidates: Iterable[str]) -> Type:
        """E101. 비슷한 이름이 있으면 도움말에 넣음

        Example:
            track piano = m2 -> "undefined name 'm2' (did you mean 'm1'?)"
        """
        hint = did_you_mean(name, candidates)
        self.diagnostics.report(Code.E101, span, f"undefined name '{name}'", hint)
        return Type.ERROR

    def _variable(self, variable: ast.Variable, parameters: dict[str, Type]) -> Type:
        """이름의 타입. parameter가 전역보다 먼저이고, 함수를 호출 없이 쓰면 E203"""
        # scope는 두 겹뿐임: 함수의 parameter와 전역. 안쪽(parameter)부터 찾음
        if variable.name in parameters:
            return parameters[variable.name]
        symbol = self._globals.get(variable.name)
        if symbol is None:
            return self._undefined(variable.name, variable.span, [*parameters, *self._globals])
        symbol.used = True
        if symbol.kind is SymbolKind.FUNCTION:
            message = f"'{variable.name}' is a function and must be called"
            self.diagnostics.report(Code.E203, variable.span, message)
            return Type.ERROR
        return symbol.type_

    def _call(self, call: ast.Call, parameters: dict[str, Type]) -> Type:
        """호출의 타입. argument의 개수나 타입이 다르면 E203

        Example:
            def f(p: Phrase): Phrase = p, f(C4, C4) -> "'f' expects 1 argument, found 2"
        """
        # 함수를 못 찾더라도 인수 안의 오류는 보고해야 해서 인수부터 검사
        arguments = [self._type_of(argument, parameters) for argument in call.arguments]
        # parameter가 같은 이름의 함수를 가리고 있으면 그 이름은 함수가 아니라서 부를 수 없음
        symbol = None if call.name in parameters else self._globals.get(call.name)
        if symbol is None or symbol.kind is not SymbolKind.FUNCTION:
            names = [
                name for name, other in self._globals.items() if other.kind is SymbolKind.FUNCTION
            ]
            return self._undefined(call.name, call.span, names)
        symbol.used = True
        expected = symbol.parameters
        # 개수가 틀리면 짝을 지을 수 없어서 타입 비교는 생략. 그래도 반환 타입은 돌려줘서 바깥
        # 식의 검사는 이어짐
        if len(arguments) != len(expected):
            plural = "" if len(expected) == 1 else "s"
            message = (
                f"'{call.name}' expects {len(expected)} argument{plural}, found {len(arguments)}"
            )
            self.diagnostics.report(Code.E203, call.span, message)
            return symbol.type_
        for number, (argument, found, parameter) in enumerate(
            zip(call.arguments, arguments, expected, strict=True), 1
        ):
            if not accepts(parameter.type_, found):
                message = (
                    f"argument {number} of '{call.name}' must be {parameter.type_}, found {found}"
                )
                self.diagnostics.report(Code.E203, argument.span, message)
        return symbol.type_
