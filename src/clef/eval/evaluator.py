from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from fractions import Fraction
from typing import assert_never

from clef import ast
from clef.check.types import Header
from clef.common.span import Span
from clef.diagnostics import Code, DiagnosticBag
from clef.eval.hir import (
    Event,
    HirProgram,
    HirTrack,
    IntervalValue,
    NoteEvent,
    Phrase,
    RestEvent,
    Value,
)
from clef.eval.ties import resolve_ties
from clef.lexer.token import IntervalUnit
from clef.music.instruments import Instrument, channel_for
from clef.music.pitch import midi_of, pitch_name

# MIDI는 시간을 정수 tick으로만 적음. 4분음표 하나를 480 tick으로 잡으면 온음표는 1920 tick. 길이
# x 1920이 정수가 안 되는 음(예: 1/28)은 적을 수 없어서 E302
TICKS_PER_QUARTER = 480
TICKS_PER_WHOLE = TICKS_PER_QUARTER * 4
# 폭주를 막는 한도들. (C4 * 1000) * 1000 같은 입력에 멈춰 버리지 않으려고 둠
MAX_EVENTS = 100_000
MAX_CALLS = 100_000
MAX_TRACKS = 15

# 이름 -> 값. None은 "이 변수는 평가하다가 오류가 났음"(poison)이라는 표시. 그 변수를 쓰는
# statement는 오류를 또 내지 않고 조용히 포기함
type Environment = dict[str, Value | None]


class EvalAbortError(Exception):
    """지금 statement를 포기하고 다음으로 넘어가는 신호. Evaluator 밖으로 나가지 않음

    Example:
        m1 = C4 * 0 -> E402를 보고하고 m1은 poison
    """


def format_length(length: Fraction, time_denominator: int) -> str:
    """길이를 박자표의 분모로 표기. 안 되면 기약분수

    >>> format_length(Fraction(3, 4), 4)
    '3/4'
    >>> format_length(Fraction(1, 2), 4)
    '2/4'
    >>> format_length(Fraction(1, 28), 4)
    '1/28'
    """
    count = length * time_denominator
    if count.denominator == 1:
        return f"{count}/{time_denominator}"
    return str(length)


def _shifted(events: Sequence[Event], offset: Fraction) -> list[Event]:
    """start를 offset만큼 민 event"""
    return [replace(event, start=event.start + offset) for event in events]


@dataclass(eq=False)
class Evaluator:
    """AST를 시간과 pitch가 정해진 event로 바꿈

    Example:
        Evaluator(header, functions, diagnostics).evaluate(program) -> HirProgram
    """

    header: Header
    functions: Mapping[str, ast.Definition]
    diagnostics: DiagnosticBag
    _globals: Environment = field(default_factory=dict, init=False)
    _failed: bool = field(default=False, init=False)
    _calls: int = field(default=0, init=False)

    def evaluate(self, program: ast.Program) -> HirProgram:
        """statement를 순서대로 평가. 오류가 난 statement의 이름은 poison"""
        tracks: list[HirTrack] = []
        track_index = 0
        for statement in program.statements:
            # 둘 다 statement마다 새로 셈. _failed는 "이 statement에서 오류가 났는가"
            self._failed = False
            self._calls = 0
            match statement:
                case ast.Assign(name=name, expression=expression):
                    try:
                        value = self._evaluate(expression, {}, in_group=False)
                        # _error는 멈추지 않는 오류라 값이 나오기는 하는데, 믿을 수 없으니
                        # poison으로 저장
                        self._globals[name] = None if self._failed else value
                    except EvalAbortError:
                        self._globals[name] = None
                case ast.TrackStatement():
                    try:
                        track = self._track(statement, track_index)
                        if track is not None:
                            tracks.append(track)
                    except EvalAbortError:
                        pass
                    # 오류가 난 track도 index는 올림. channel이 소스에 쓴 순서대로 정해지게
                    track_index += 1
                # 함수 정의는 여기서 할 일이 없음. 호출될 때 _call이 본문을 평가
                case ast.Definition():
                    pass
                case _:
                    assert_never(statement)
        return HirProgram(self.header, tuple(tracks))

    def _error(self, code: Code, span: Span, message: str, help: str | None = None) -> None:
        """진단을 내고 지금 statement를 실패로 표시"""
        # 오류는 두 종류. _error는 표시만 하고 계속 가서 같은 statement의 다른 오류도 찾고,
        # _abort는 값을 만들 수 없을 때 예외를 던져 statement를 통째로 포기
        self._failed = True
        self.diagnostics.report(code, span, message, help)

    def _abort(
        self, code: Code, span: Span, message: str, help: str | None = None
    ) -> EvalAbortError:
        """진단을 내고 raise할 예외를 반환

        Example:
            raise self._abort(Code.E402, span, "...")
        """
        self._error(code, span, message, help)
        return EvalAbortError()

    def _require_ticks(self, value: Fraction, span: Span) -> None:
        """tick으로 나누어떨어지지 않으면 E302

        Example:
            [C4 D4 E4 F4 G4 A4 B4]:1 -> 1/28은 1920으로 나누어떨어지지 않음
        """
        # Fraction은 항상 기약분수라서 분모가 1이면 정수라는 뜻
        if (value * TICKS_PER_WHOLE).denominator != 1:
            shown = format_length(value, self.header.time_denominator)
            message = (
                f"note length {shown} is not representable "
                f"at {TICKS_PER_QUARTER} ticks per quarter note"
            )
            raise self._abort(Code.E302, span, message)

    def _limit(self, count: int, span: Span) -> None:
        """event가 MAX_EVENTS를 넘으면 E403"""
        if count > MAX_EVENTS:
            message = f"expansion limit exceeded (more than {MAX_EVENTS} events)"
            raise self._abort(Code.E403, span, message)

    def _evaluate(self, expression: ast.Expression, local: Environment, *, in_group: bool) -> Value:
        """식의 값. in_group이면 길이 검사를 바깥 group에 맡김

        Example:
            C4 (unit 1/4) -> Phrase((note 0 1/4 60,), 1/4)
        """
        # 모든 값의 시각은 "자기 phrase의 처음이 0"인 상대 시각. 이어 붙일 때 _shifted로 밂.
        # 길이는 온음표가 1인 Fraction이라 셋잇단 같은 것도 오차 없이 계산됨
        match expression:
            # C4:2는 unit의 2배 길이. group([...]:n) 안에서는 어차피 다시 늘이고 줄이니까 tick
            # 검사를 여기서 하지 않고 group이 끝난 뒤로 미룸
            case ast.NoteLiteral():
                duration = expression.length * self.header.unit
                if not in_group:
                    self._require_ticks(duration, expression.span)
                pitch = midi_of(expression.letter, expression.accidental, expression.octave)
                note = NoteEvent(Fraction(0), duration, pitch, expression.tie, expression.span)
                return Phrase((note,), duration)
            case ast.RestLiteral():
                duration = expression.length * self.header.unit
                if not in_group:
                    self._require_ticks(duration, expression.span)
                return Phrase((RestEvent(Fraction(0), duration, expression.span),), duration)
            case ast.IntLiteral(value=value):
                return value
            case ast.IntervalLiteral(size_=size, unit=unit):
                return IntervalValue(size, unit)
            case ast.Variable(name=name):
                found = local[name] if name in local else self._globals.get(name)
                # 정의 안 된 이름은 Checker가 이미 걸렀으니까 여기서 None이면 poison뿐. 오류를 또
                # 내지 않고 포기
                if found is None:
                    raise EvalAbortError
                return found
            case ast.Call():
                return self._call(expression, local, in_group=in_group)
            # 마디선은 소리가 없으니 빈 phrase. 길이 검사는 _sequence가 함
            case ast.BarMark():
                return Phrase((), Fraction(0))
            case ast.Sequence():
                return self._sequence(expression, local, in_group=in_group)
            case ast.Parallel():
                return self._parallel(expression, local, in_group=in_group)
            case ast.Transpose():
                return self._transpose(expression, local, in_group=in_group)
            case ast.Repeat():
                return self._repeat(expression, local, in_group=in_group)
            case ast.Group():
                return self._group(expression, local, in_group=in_group)
            case _:
                assert_never(expression)

    def _phrase(self, expression: ast.Expression, local: Environment, *, in_group: bool) -> Phrase:
        """Phrase인 값. 타입은 Checker가 이미 확인함"""
        value = self._evaluate(expression, local, in_group=in_group)
        # Checker를 통과했으면 타입은 맞음. assert는 pyrefly에게 타입을 알려 주는 용도
        assert isinstance(value, Phrase)
        return value

    def _call(self, call: ast.Call, local: Environment, *, in_group: bool) -> Value:
        """argument를 먼저 평가하고 parameter에 묶어 본문을 평가(call by value)

        Example:
            def twice(p: Phrase): Phrase = p p, twice(C4) -> C4 C4
        """
        # event 수 한도(MAX_EVENTS)만으로는 부족함. Interval만 주고받는 함수는 event를 하나도 안
        # 만들면서 호출만 지수적으로 늘 수 있어서 호출 횟수도 따로 셈
        self._calls += 1
        if self._calls > MAX_CALLS:
            message = f"expansion limit exceeded (more than {MAX_CALLS} calls)"
            raise self._abort(Code.E403, call.span, message)
        # call by value: 인수를 먼저 값으로 만든 다음 parameter 이름에 묶음
        arguments = [
            self._evaluate(argument, local, in_group=in_group) for argument in call.arguments
        ]
        definition = self.functions[call.name]
        # 본문은 이 scope만 local로 봄. 호출한 쪽의 local은 넘어가지 않음
        scope: Environment = {
            parameter.name: value
            for parameter, value in zip(definition.parameters, arguments, strict=True)
        }
        return self._evaluate(definition.body, scope, in_group=in_group)

    def _sequence(self, sequence: ast.Sequence, local: Environment, *, in_group: bool) -> Phrase:
        """item을 이어 붙임. 마디선을 만나면 앞 마디선부터의 길이를 검사

        Example:
            | C4 E4 G4 | (4/4) -> E301 (missing 1/4)
        """
        events: list[Event] = []
        # offset은 지금까지 이어 붙인 길이 = 다음 item이 시작할 시각. last_bar는 직전 마디선의
        # 시각
        offset = last_bar = Fraction(0)
        for item in sequence.items:
            if isinstance(item, ast.BarMark):
                length = offset - last_bar
                # 마디선 사이의 길이가 한 마디와 다르면 E301. 길이 0은 맨 앞의 | 이거나 | | 처럼
                # 연달아 쓴 경우라 넘어감
                if length and length != self.header.measure:
                    self._bar_error(item.span, length)
                last_bar = offset
                continue
            phrase = self._phrase(item, local, in_group=in_group)
            self._limit(len(events) + len(phrase.events), sequence.span)
            # item의 event는 0에서 시작하니까 offset만큼 밀어서 붙임
            events.extend(_shifted(phrase.events, offset))
            offset += phrase.length
        return Phrase(tuple(events), offset)

    def _bar_error(self, span: Span, length: Fraction) -> None:
        """Example:
        "measure has length 3/4, expected 4/4 (missing 1/4)"
        """
        denominator = self.header.time_denominator
        measure = self.header.measure
        if length < measure:
            detail = f"missing {format_length(measure - length, denominator)}"
        else:
            detail = f"{format_length(length - measure, denominator)} too long"
        message = (
            f"measure has length {format_length(length, denominator)}, "
            f"expected {format_length(measure, denominator)}"
        )
        self._error(Code.E301, span, message, detail)

    def _parallel(self, parallel: ast.Parallel, local: Environment, *, in_group: bool) -> Phrase:
        """두 phrase를 같은 시각에서 시작. 길이가 다르면 W603이고 긴 쪽이 길이

        Example:
            (C4 E4 G4 C5) & C3:4 -> event 5개, 길이 4/4
        """
        left = self._phrase(parallel.left, local, in_group=in_group)
        right = self._phrase(parallel.right, local, in_group=in_group)
        self._limit(len(left.events) + len(right.events), parallel.span)
        if left.length != right.length:
            denominator = self.header.time_denominator
            message = (
                "parallel phrases have different lengths "
                f"({format_length(left.length, denominator)} "
                f"and {format_length(right.length, denominator)}), "
                "the shorter one is padded with a rest"
            )
            self.diagnostics.report(Code.W603, parallel.operator_span, message)
        # 둘 다 0에서 시작하니까 밀 필요 없이 합치기만 함. sorted는 stable이라 같은 시각이면 왼쪽
        # 것이 먼저.
        # 짧은 쪽에 쉼표 event를 따로 넣지는 않고 전체 길이만 긴 쪽에 맞춤
        events = sorted((*left.events, *right.events), key=lambda event: event.start)
        return Phrase(tuple(events), max(left.length, right.length))

    def _transpose(self, node: ast.Transpose, local: Environment, *, in_group: bool) -> Phrase:
        """음마다 pitch를 옮김. d는 key의 scale을 따르고 scale 밖의 음이면 E307

        Example:
            C4 + 2d (C major) -> E4, C#4 + 2d -> E307
        """
        phrase = self._phrase(node.operand, local, in_group=in_group)
        amount = self._evaluate(node.amount, local, in_group=in_group)
        assert isinstance(amount, IntervalValue)
        # "- 2d"는 sign이 -1이라 steps가 -2
        steps = node.sign * amount.size
        key = self.header.key

        def move(event: Event) -> Event:
            """event 하나를 옮김. 쉼표는 그대로"""
            match event:
                case RestEvent():
                    return event
                case NoteEvent(pitch=pitch):
                    # st는 반음 단위라 MIDI 번호에 그냥 더하면 됨. d는 scale 위에서 몇 칸인지라
                    # key가 필요하고, scale에 없는 음(C major의 C#)은 몇 번째 음인지 정할 수
                    # 없어서 E307
                    if amount.unit is IntervalUnit.SEMITONE:
                        return replace(event, pitch=pitch + steps)
                    shifted = key.shift(pitch, steps)
                    if shifted is None:
                        message = f"pitch {pitch_name(pitch)} is not in the {key} scale"
                        hint = f"use {steps:+d}{IntervalUnit.SEMITONE} instead"
                        raise self._abort(Code.E307, node.operator_span, message, hint)
                    return replace(event, pitch=shifted)
                case _:
                    assert_never(event)

        return Phrase(tuple(map(move, phrase.events)), phrase.length)

    def _repeat(self, node: ast.Repeat, local: Environment, *, in_group: bool) -> Phrase:
        """phrase를 count번 이어 붙임. count가 1보다 작으면 E402

        Example:
            (C4 E4) * 2 -> C4 E4 C4 E4
        """
        phrase = self._phrase(node.operand, local, in_group=in_group)
        count = self._evaluate(node.count, local, in_group=in_group)
        assert isinstance(count, int)
        if count < 1:
            message = f"repeat count must be an integer of at least 1, found {count}"
            raise self._abort(Code.E402, node.count.span, message)
        # 실제로 복사하기 전에 개수부터 계산해서 한도를 넘으면 바로 멈춤
        self._limit(len(phrase.events) * count, node.span)
        events: list[Event] = []
        # event가 없는 phrase는 붙일 것이 없는데 count가 10억이면 빈 loop만 10억 번 돎. 그래서
        # 건너뛰고 길이만 곱함
        if phrase.events:
            for index in range(count):
                events.extend(_shifted(phrase.events, phrase.length * index))
        return Phrase(tuple(events), phrase.length * count)

    def _group(self, node: ast.Group, local: Environment, *, in_group: bool) -> Phrase:
        """본문을 전체 길이에 맞게 늘이거나 줄임. 안에 마디선이 있으면 E306

        Example:
            [C4 D4 E4]:1 (unit 1/4) -> 음 하나가 1/12
        """
        # 먼저 본문 안에 마디선이 있는지 tree를 훑어봄. group은 박자를 늘이고 줄이는 것이라
        # 마디선을 둘 수 없음
        pending: list[ast.Expression] = [node.body]
        while pending:
            inner = pending.pop()
            if isinstance(inner, ast.BarMark):
                message = "bar lines are not allowed inside a group"
                raise self._abort(Code.E306, inner.span, message)
            pending.extend(reversed(inner.children()))

        phrase = self._phrase(node.body, local, in_group=True)
        target = node.length * self.header.unit
        # 본문 길이가 0이면 나눌 수 없음. 소리 없이 길이만 차지
        if not phrase.length:
            return Phrase((), target)
        # 예: [C4 D4 E4]:1, unit 1/4 -> 본문 3/4를 1/4에 맞추니까 ratio가 1/3. 시작 시각과 길이에
        # 똑같이 곱함
        ratio = target / phrase.length
        events = tuple(
            replace(event, start=event.start * ratio, duration=event.duration * ratio)
            for event in phrase.events
        )
        # tick 검사는 가장 바깥 group에서만. 안쪽 group의 중간 값은 tick에 안 맞아도 최종 값만
        # 맞으면 됨
        if not in_group:
            for event in events:
                self._require_ticks(event.duration, node.span)
                self._require_ticks(event.start, node.span)
        return Phrase(events, target)

    def _track(self, track: ast.TrackStatement, index: int) -> HirTrack | None:
        """track의 event. 오류가 있으면 None

        Example:
            track piano = C4:4 -> HirTrack("piano", 0, (note 0 1 60,))
        """
        # track 순서대로 MIDI channel을 받음. 다 쓰면 None이라 E305
        channel = channel_for(index)
        if channel is None:
            message = f"too many tracks (at most {MAX_TRACKS})"
            self._error(Code.E305, track.instrument_span, message)
            return None
        instrument = Instrument.find(track.instrument)
        # 없는 악기는 Checker가 E104로 걸렀음
        assert instrument is not None
        phrase = self._phrase(track.expression, {}, in_group=False)
        # 평가 중에 오류가 있었으면 아래 검사는 믿을 수 없는 값으로 하게 되니까 생략
        if self._failed:
            return None

        # 아래 셋은 track 전체가 만들어진 뒤에야 볼 수 있는 검사
        self._check_length(track, phrase)
        self._check_range(instrument, phrase)
        self._check_ties(phrase)
        return HirTrack(track.instrument, channel, phrase.events)

    def _check_length(self, track: ast.TrackStatement, phrase: Phrase) -> None:
        """track 길이가 마디 길이의 배수가 아니면 E301

        Example:
            track piano = C4 E4 G4 (4/4) -> 길이 3/4
        """
        measure = self.header.measure
        if (phrase.length / measure).denominator != 1:
            denominator = self.header.time_denominator
            message = (
                f"track '{track.instrument}' has length "
                f"{format_length(phrase.length, denominator)}, which is not a multiple "
                f"of the measure length {format_length(measure, denominator)}"
            )
            self._error(Code.E301, track.expression.span, message)

    def _check_range(self, instrument: Instrument, phrase: Phrase) -> None:
        """악기의 음역 밖인 음마다 E303. 반복으로 생긴 사본은 한 번만

        Example:
            track piano = C9:4 -> "pitch C9 (120) is outside the range of piano (A0 to C8)"
        """
        # C9 * 4는 event가 4개지만 소스의 같은 자리에서 나온 것이라 span이 같음. span으로 중복을
        # 걸러서 한 번만 보고
        reported: set[Span] = set()
        for event in phrase.events:
            if not isinstance(event, NoteEvent) or event.pitch in instrument:
                continue
            if event.span not in reported:
                reported.add(event.span)
                message = (
                    f"pitch {pitch_name(event.pitch)} ({event.pitch}) is outside the range of "
                    f"{instrument.name.lower()} ({pitch_name(instrument.low)} "
                    f"to {pitch_name(instrument.high)})"
                )
                self._error(Code.E303, event.span, message)

    def _check_ties(self, phrase: Phrase) -> None:
        """이어질 같은 pitch의 음이 없는 tie마다 E304

        Example:
            C4~ D4 -> "tie from C4 has no matching note (the next note is D4)"
        """
        _, unmatched = resolve_ties(phrase.events)
        for note in unmatched:
            end = note.start + note.duration
            # tie가 끝나는 시각에 무엇이 있는지 보고 도움말의 이유를 고름
            following = [event for event in phrase.events if event.start == end]
            notes = [event for event in following if isinstance(event, NoteEvent)]
            if notes:
                reason = f"the next note is {pitch_name(notes[0].pitch)}"
            elif following:
                reason = "the next event is a rest"
            else:
                reason = "there is no next note"
            message = f"tie from {pitch_name(note.pitch)} has no matching note"
            self._error(Code.E304, note.span, message, reason)
