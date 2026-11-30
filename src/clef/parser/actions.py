"""production마다 AST를 만드는 semantic action. 이 module을 import하면 PRODUCTIONS가 채워진다."""

from fractions import Fraction

from clef import ast
from clef.diagnostics import Code
from clef.lexer.token import (
    IdentToken,
    IntervalToken,
    IntToken,
    KwMinor,
    NoteToken,
    PitchClassToken,
    Token,
)
from clef.music.pitch import Mode
from clef.parser.rules import NT, ParseContext, T, rule

type Line = ast.HeaderDeclaration | ast.Statement | None


@rule(t"{NT.Program} -> {NT.Lines}")
def program(lines: list[Line]) -> ast.Program:
    """Program -> Lines. header와 statement를 나눔"""
    headers: list[ast.HeaderDeclaration] = []
    statements: list[ast.Statement] = []
    for line in lines:
        match line:
            case ast.TimeHeader() | ast.KeyHeader() | ast.TempoHeader() | ast.UnitHeader():
                headers.append(line)
            case ast.Assign() | ast.Definition() | ast.TrackStatement():
                statements.append(line)
            case None:
                pass
    return ast.Program(tuple(headers), tuple(statements))


@rule(t"{NT.Lines} -> {NT.Lines} {NT.Line}")
def lines_more(lines: list[Line], line: Line) -> list[Line]:
    """Lines -> Lines Line"""
    lines.append(line)
    return lines


@rule(t"{NT.Lines} ->")
def lines_empty() -> list[Line]:
    """Lines -> ε"""
    return []


@rule(t"{NT.Line} -> {NT.Header} {T.Newline}")
def header_line(context: ParseContext, header: ast.HeaderDeclaration, _newline: Token) -> Line:
    """Line -> Header NEWLINE. statement 뒤의 header는 E010

    Example:
        m1 = C4 다음 줄의 time 3/4
    """
    if context.seen_statement:
        keyword = header.keyword.spelling
        context.diagnostics.report(
            Code.E010,
            header.span,
            f"unexpected '{keyword}', headers must come before statements",
        )
        return None
    return header


@rule(t"{NT.Line} -> {NT.Statement} {T.Newline}")
def statement_line(context: ParseContext, statement: ast.Statement, _newline: Token) -> Line:
    """Line -> Statement NEWLINE"""
    context.seen_statement = True
    return statement


@rule(t"{NT.Line} -> {T.Error} {T.Newline}")
def error_line(_error: object, _newline: Token) -> Line:
    """Line -> ERROR NEWLINE. error recovery로 버린 줄"""
    return None


@rule(t"{NT.Header} -> time {T.Integer} / {T.Integer}")
def time_header(
    keyword: Token, numerator: IntToken, _slash: Token, denominator: IntToken
) -> ast.TimeHeader:
    """Header -> time INT / INT"""
    return ast.TimeHeader(
        span=keyword.span, numerator=numerator.value, denominator=denominator.value
    )


@rule(t"{NT.Header} -> unit {T.Integer} / {T.Integer}")
def unit_header(
    keyword: Token, numerator: IntToken, _slash: Token, denominator: IntToken
) -> ast.UnitHeader:
    """Header -> unit INT / INT"""
    return ast.UnitHeader(
        span=keyword.span, numerator=numerator.value, denominator=denominator.value
    )


@rule(t"{NT.Header} -> tempo {T.Integer}")
def tempo_header(keyword: Token, bpm: IntToken) -> ast.TempoHeader:
    """Header -> tempo INT"""
    return ast.TempoHeader(span=keyword.span, bpm=bpm.value)


@rule(t"{NT.Header} -> key {T.PitchClass} major?")
@rule(t"{NT.Header} -> key {T.PitchClass} minor")
def key_header(keyword: Token, tonic: PitchClassToken, mode: Token | None) -> ast.KeyHeader:
    """Header -> key PITCHCLASS [major | minor]. 생략하면 major"""
    return ast.KeyHeader(
        span=keyword.span,
        letter=tonic.letter,
        accidental=tonic.accidental,
        mode=Mode.MINOR if isinstance(mode, KwMinor) else Mode.MAJOR,
    )


@rule(t"{NT.Statement} -> {T.Identifier} = {NT.Expression}")
def assign(name: IdentToken, _equals: Token, expression: ast.Expression) -> ast.Assign:
    """Statement -> IDENT = Expression"""
    return ast.Assign(span=name.span, name=name.lexeme, expression=expression)


@rule(t"{NT.Statement} -> track {T.Identifier} = {NT.Expression}")
def track(
    keyword: Token, name: IdentToken, _equals: Token, expression: ast.Expression
) -> ast.TrackStatement:
    """Statement -> track IDENT = Expression"""
    return ast.TrackStatement(
        span=keyword.span, instrument=name.lexeme, instrument_span=name.span, expression=expression
    )


@rule(
    t"{NT.Statement} -> def {T.Identifier} {NT.LeftParen} {NT.Parameters} )"
    t" : {NT.Type} = {NT.Expression}"
)
def define(
    keyword: Token,
    name: IdentToken,
    _left_paren: Token,
    parameters: list[ast.Parameter],
    _right_paren: Token,
    _colon: Token,
    return_type: ast.Type,
    _equals: Token,
    body: ast.Expression,
) -> ast.Definition:
    """Statement -> def IDENT ( Parameters ) : Type = Expression"""
    return ast.Definition(
        span=keyword.span,
        name=name.lexeme,
        name_span=name.span,
        parameters=tuple(parameters),
        return_type=return_type,
        body=body,
    )


@rule(t"{NT.LeftParen} -> (")
@rule(t"{NT.LeftParen} -> {T.CallLeftParen}")
def open_paren(paren: Token) -> Token:
    """LeftParen -> ( | CALL_LEFT_PAREN"""
    return paren


@rule(t"{NT.Parameters} ->")
def no_parameters() -> list[ast.Parameter]:
    """Parameters -> ε"""
    return []


@rule(t"{NT.Parameters} -> {NT.ParameterList}")
def some_parameters(parameters: list[ast.Parameter]) -> list[ast.Parameter]:
    """Parameters -> ParameterList"""
    return parameters


@rule(t"{NT.ParameterList} -> {NT.Parameter}")
def first_parameter(parameter: ast.Parameter) -> list[ast.Parameter]:
    """ParameterList -> Parameter"""
    return [parameter]


@rule(t"{NT.ParameterList} -> {NT.ParameterList} , {NT.Parameter}")
def next_parameter(
    parameters: list[ast.Parameter], _comma: Token, parameter: ast.Parameter
) -> list[ast.Parameter]:
    """ParameterList -> ParameterList , Parameter"""
    parameters.append(parameter)
    return parameters


@rule(t"{NT.Parameter} -> {T.Identifier} : {NT.Type}")
def parameter(name: IdentToken, _colon: Token, type_: ast.Type) -> ast.Parameter:
    """Parameter -> IDENT : Type"""
    return ast.Parameter(span=name.span, name=name.lexeme, type_=type_)


@rule(t"{NT.Type} -> Note")
@rule(t"{NT.Type} -> Interval")
@rule(t"{NT.Type} -> Phrase")
@rule(t"{NT.Type} -> Int")
def type_name(keyword: Token) -> ast.Type:
    """Type -> Note | Interval | Phrase | Int"""
    return ast.Type(keyword.lexeme)


def _collapse(items: list[ast.Expression]) -> ast.Expression:
    """item이 하나면 그 item, 여럿이면 Sequence"""
    return items[0] if len(items) == 1 else ast.Sequence(span=items[0].span, items=tuple(items))


@rule(t"{NT.Expression} -> {NT.Parallel}")
def expression(expression: ast.Expression) -> ast.Expression:
    """Expression -> Parallel"""
    return expression


@rule(t"{NT.Parallel} -> {NT.Parallel} & {NT.Sequence}")
def parallel(
    context: ParseContext, left: ast.Expression, ampersand: Token, items: list[ast.Expression]
) -> ast.Expression:
    """Parallel -> Parallel & Sequence"""
    node = ast.Parallel(
        span=left.span, left=left, right=_collapse(items), operator_span=ampersand.span
    )
    context.check_depth(node.depth, node.span)
    return node


@rule(t"{NT.Parallel} -> {NT.Sequence}")
def sequence_end(context: ParseContext, items: list[ast.Expression]) -> ast.Expression:
    """Parallel -> Sequence"""
    node = _collapse(items)
    context.check_depth(node.depth, node.span)
    return node


@rule(t"{NT.Sequence} -> {NT.Sequence} {NT.Item}")
def sequence_more(items: list[ast.Expression], item: ast.Expression) -> list[ast.Expression]:
    """Sequence -> Sequence Item"""
    items.append(item)
    return items


@rule(t"{NT.Sequence} -> {NT.Item}")
def sequence_first(item: ast.Expression) -> list[ast.Expression]:
    """Sequence -> Item"""
    return [item]


@rule(t"{NT.Item} -> |")
def bar(token: Token) -> ast.Expression:
    """Item -> |"""
    return ast.BarMark(span=token.span)


@rule(t"{NT.Item} -> {NT.Postfix}")
def item(expression: ast.Expression) -> ast.Expression:
    """Item -> Postfix"""
    return expression


def _transpose(
    context: ParseContext,
    operand: ast.Expression,
    operator: Token,
    sign: int,
    amount: ast.Expression,
) -> ast.Expression:
    """Transpose 만들고 depth 검사"""
    node = ast.Transpose(
        span=operand.span, operand=operand, sign=sign, amount=amount, operator_span=operator.span
    )
    context.check_depth(node.depth, node.span)
    return node


@rule(t"{NT.Postfix} -> {NT.Postfix} + {NT.Atom}")
def transpose_up(
    context: ParseContext, left: ast.Expression, operator: Token, right: ast.Expression
) -> ast.Expression:
    """Postfix -> Postfix + Atom"""
    return _transpose(context, left, operator, +1, right)


@rule(t"{NT.Postfix} -> {NT.Postfix} - {NT.Atom}")
def transpose_down(
    context: ParseContext, left: ast.Expression, operator: Token, right: ast.Expression
) -> ast.Expression:
    """Postfix -> Postfix - Atom"""
    return _transpose(context, left, operator, -1, right)


@rule(t"{NT.Postfix} -> {NT.Postfix} * {NT.Atom}")
def repeat(
    context: ParseContext, left: ast.Expression, operator: Token, right: ast.Expression
) -> ast.Expression:
    """Postfix -> Postfix * Atom"""
    node = ast.Repeat(span=left.span, operand=left, count=right, operator_span=operator.span)
    context.check_depth(node.depth, node.span)
    return node


@rule(t"{NT.Postfix} -> {NT.Atom}")
def post(atom: ast.Expression) -> ast.Expression:
    """Postfix -> Atom"""
    return atom


@rule(t"{NT.Atom} -> {T.Note} {NT.Length}? ~?")
def note(token: NoteToken, length: Fraction | None, tie: Token | None) -> ast.Expression:
    """Atom -> NOTE [Length] [~]"""
    return ast.NoteLiteral(
        span=token.span,
        letter=token.letter,
        accidental=token.accidental,
        octave=token.octave,
        length=Fraction(1) if length is None else length,
        tie=tie is not None,
    )


@rule(t"{NT.Atom} -> _ {NT.Length}?")
def rest(token: Token, length: Fraction | None) -> ast.Expression:
    """Atom -> _ [Length]"""
    return ast.RestLiteral(span=token.span, length=Fraction(1) if length is None else length)


@rule(t"{NT.Atom} -> {T.Identifier}")
def variable(name: IdentToken) -> ast.Expression:
    """Atom -> IDENT"""
    return ast.Variable(span=name.span, name=name.lexeme)


@rule(t"{NT.Atom} -> {T.Identifier} {T.CallLeftParen} {NT.Arguments} )")
def call(
    context: ParseContext,
    name: IdentToken,
    _left_paren: Token,
    arguments: list[ast.Expression],
    _right_paren: Token,
) -> ast.Expression:
    """Atom -> IDENT CALL_LEFT_PAREN Arguments )"""
    node = ast.Call(span=name.span, name=name.lexeme, arguments=tuple(arguments))
    context.check_depth(node.depth, node.span)
    return node


@rule(t"{NT.Atom} -> {T.Integer}")
def integer(token: IntToken) -> ast.Expression:
    """Atom -> INT"""
    return ast.IntLiteral(span=token.span, value=token.value)


@rule(t"{NT.Atom} -> {T.Interval}")
def interval(token: IntervalToken) -> ast.Expression:
    """Atom -> INTERVAL"""
    return ast.IntervalLiteral(span=token.span, size_=token.size, unit=token.unit)


@rule(t"{NT.Atom} -> ( {NT.Expression} )")
def parenthesized(
    _left_paren: Token, expression: ast.Expression, _right_paren: Token
) -> ast.Expression:
    """Atom -> ( Expression ). 괄호는 AST에 남지 않음"""
    return expression


@rule(t"{NT.Atom} -> [ {NT.Expression} ] {NT.Length}")
def group(
    context: ParseContext,
    left_bracket: Token,
    body: ast.Expression,
    _right_bracket: Token,
    length: Fraction,
) -> ast.Expression:
    """Atom -> [ Expression ] Length"""
    node = ast.Group(span=left_bracket.span, body=body, length=length)
    context.check_depth(node.depth, node.span)
    return node


def _length(context: ParseContext, colon: Token, numerator: int, denominator: int) -> Fraction:
    """길이 Fraction. 0이 있으면 E012"""
    # 0으로 나누면 종료 코드 1이 되므로 Fraction을 만들기 전에 막는다.
    if numerator == 0 or denominator == 0:
        context.diagnostics.report(
            Code.E012, colon.span, "length numerator and denominator must be at least 1"
        )
        return Fraction(1)
    return Fraction(numerator, denominator)


@rule(t"{NT.Length} -> : {T.Integer}")
def length_times(context: ParseContext, colon: Token, numerator: IntToken) -> Fraction:
    """Length -> : INT"""
    return _length(context, colon, numerator.value, 1)


@rule(t"{NT.Length} -> : / {T.Integer}")
def length_divide(
    context: ParseContext, colon: Token, _slash: Token, denominator: IntToken
) -> Fraction:
    """Length -> : / INT"""
    return _length(context, colon, 1, denominator.value)


@rule(t"{NT.Length} -> : {T.Integer} / {T.Integer}")
def length_ratio(
    context: ParseContext, colon: Token, numerator: IntToken, _slash: Token, denominator: IntToken
) -> Fraction:
    """Length -> : INT / INT"""
    return _length(context, colon, numerator.value, denominator.value)


@rule(t"{NT.Arguments} ->")
def no_arguments() -> list[ast.Expression]:
    """Arguments -> ε"""
    return []


@rule(t"{NT.Arguments} -> {NT.ArgumentList}")
def some_arguments(arguments: list[ast.Expression]) -> list[ast.Expression]:
    """Arguments -> ArgumentList"""
    return arguments


@rule(t"{NT.ArgumentList} -> {NT.Expression}")
def first_argument(argument: ast.Expression) -> list[ast.Expression]:
    """ArgumentList -> Expression"""
    return [argument]


@rule(t"{NT.ArgumentList} -> {NT.ArgumentList} , {NT.Expression}")
def next_argument(
    arguments: list[ast.Expression], _comma: Token, argument: ast.Expression
) -> list[ast.Expression]:
    """ArgumentList -> ArgumentList , Expression"""
    arguments.append(argument)
    return arguments
