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

TICKS_PER_QUARTER = 480
TICKS_PER_WHOLE = TICKS_PER_QUARTER * 4
MAX_EVENTS = 100_000
MAX_CALLS = 100_000
MAX_TRACKS = 15

# None은 오류가 난 정의(poison)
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
            self._failed = False
            self._calls = 0
            match statement:
                case ast.Assign(name=name, expression=expression):
                    try:
                        value = self._evaluate(expression, {}, in_group=False)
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
                    track_index += 1
                case ast.Definition():
                    pass
                case _:
                    assert_never(statement)
        return HirProgram(self.header, tuple(tracks))

    def _error(self, code: Code, span: Span, message: str, help: str | None = None) -> None:
        """진단을 내고 지금 statement를 실패로 표시"""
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
        match expression:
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
                if found is None:
                    raise EvalAbortError
                return found
            case ast.Call():
                return self._call(expression, local, in_group=in_group)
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
        assert isinstance(value, Phrase)
        return value

    def _call(self, call: ast.Call, local: Environment, *, in_group: bool) -> Value:
        """argument를 먼저 평가하고 parameter에 묶어 본문을 평가(call by value)

        Example:
            def twice(p: Phrase): Phrase = p p, twice(C4) -> C4 C4
        """
        self._calls += 1
        # Interval만 주고받는 호출은 event 없이도 지수적으로 늘 수 있어 호출 수를 따로 센다
        if self._calls > MAX_CALLS:
            message = f"expansion limit exceeded (more than {MAX_CALLS} calls)"
            raise self._abort(Code.E403, call.span, message)
        arguments = [
            self._evaluate(argument, local, in_group=in_group) for argument in call.arguments
        ]
        definition = self.functions[call.name]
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
        offset = last_bar = Fraction(0)
        for item in sequence.items:
            if isinstance(item, ast.BarMark):
                length = offset - last_bar
                # 길이가 0이면 맨 앞의 마디선이거나 연달아 쓴 마디선이다
                if length and length != self.header.measure:
                    self._bar_error(item.span, length)
                last_bar = offset
                continue
            phrase = self._phrase(item, local, in_group=in_group)
            self._limit(len(events) + len(phrase.events), sequence.span)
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
        steps = node.sign * amount.size
        key = self.header.key

        def move(event: Event) -> Event:
            """event 하나를 옮김. 쉼표는 그대로"""
            match event:
                case RestEvent():
                    return event
                case NoteEvent(pitch=pitch):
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
        self._limit(len(phrase.events) * count, node.span)
        events: list[Event] = []
        # event가 없는 phrase를 아주 큰 count만큼 돌면 끝나지 않는다
        if phrase.events:
            for index in range(count):
                events.extend(_shifted(phrase.events, phrase.length * index))
        return Phrase(tuple(events), phrase.length * count)

    def _group(self, node: ast.Group, local: Environment, *, in_group: bool) -> Phrase:
        """본문을 전체 길이에 맞게 늘이거나 줄임. 안에 마디선이 있으면 E306

        Example:
            [C4 D4 E4]:1 (unit 1/4) -> 음 하나가 1/12
        """
        pending: list[ast.Expression] = [node.body]
        while pending:
            inner = pending.pop()
            if isinstance(inner, ast.BarMark):
                message = "bar lines are not allowed inside a group"
                raise self._abort(Code.E306, inner.span, message)
            pending.extend(reversed(inner.children()))

        phrase = self._phrase(node.body, local, in_group=True)
        target = node.length * self.header.unit
        if not phrase.length:
            return Phrase((), target)
        ratio = target / phrase.length
        events = tuple(
            replace(event, start=event.start * ratio, duration=event.duration * ratio)
            for event in phrase.events
        )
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
        channel = channel_for(index)
        if channel is None:
            message = f"too many tracks (at most {MAX_TRACKS})"
            self._error(Code.E305, track.instrument_span, message)
            return None
        instrument = Instrument.find(track.instrument)
        assert instrument is not None
        phrase = self._phrase(track.expression, {}, in_group=False)
        if self._failed:
            return None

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
