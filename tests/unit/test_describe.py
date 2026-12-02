import pytest

from clef import ast
from clef.common.span import SourceFile
from clef.diagnostics import DiagnosticBag
from clef.lexer.lexer import lex
from clef.parser.parser import parse_program


def parse(text: str) -> ast.Program:
    bag = DiagnosticBag()
    program = parse_program(lex(SourceFile("t.clef", text), bag), bag)
    assert program is not None
    assert not list(bag), [str(d) for d in bag]
    return program


def describe(text: str) -> str:
    return parse(text).describe()


# SPEC 3단계 예시
@pytest.mark.parametrize(
    ("source", "expected"),
    [
        (
            "track piano = m1 m1+2d",
            "Track(piano, Sequence[Variable(m1), Transpose(Variable(m1), +2d)])",
        ),
        ("m1 = | C4 E4 |", "Assign(m1, Sequence[Bar, Note(C4), Note(E4), Bar])"),
        ("m1 = [C4 D4 E4]:1", "Assign(m1, Group(Sequence[Note(C4), Note(D4), Note(E4)], 1))"),
        ("m1 = C4:/2 C4:3/2", "Assign(m1, Sequence[Note(C4, 1/2), Note(C4, 3/2)])"),
        ("m1 = a+2d*2", "Assign(m1, Repeat(Transpose(Variable(a), +2d), 2))"),
        (
            "m1 = a b & c d",
            "Assign(m1, Parallel(Sequence[Variable(a), Variable(b)], "
            "Sequence[Variable(c), Variable(d)]))",
        ),
    ],
)
def test_spec_ast_output(source: str, expected: str) -> None:
    assert describe(source) == expected


# 괄호와 중간 규칙 노드는 AST에 없다.
def test_no_parentheses_or_chain_nodes() -> None:
    assert describe("m1 = ((C4))") == "Assign(m1, Note(C4))"
    assert describe("m1 = (a + 2d)") == describe("m1 = a + 2d")


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("C4", "Note(C4)"),
        ("C#4:2", "Note(C#4, 2)"),
        ("Bb3~", "Note(Bb3, tie)"),
        ("C4:3/2~", "Note(C4, 3/2, tie)"),
        ("C4:2/2", "Note(C4)"),
        ("_", "Rest"),
        ("_:2", "Rest(2)"),
        ("_:/4", "Rest(1/4)"),
        ("3", "3"),
        ("2d", "2d"),
        ("3st", "3st"),
        ("a - 3st", "Transpose(Variable(a), -3st)"),
        ("a + b", "Transpose(Variable(a), +Variable(b))"),
        ("a * n", "Repeat(Variable(a), Variable(n))"),
        ("f()", "Call(f, [])"),
        ("f(a, 2, 1d)", "Call(f, [Variable(a), 2, 1d])"),
        ("[C4]:/2", "Group(Note(C4), 1/2)"),
        ("[C4]:4/2", "Group(Note(C4), 2)"),
        ("a & b & c", "Parallel(Parallel(Variable(a), Variable(b)), Variable(c))"),
    ],
)
def test_expression_describe(source: str, expected: str) -> None:
    (statement,) = parse(f"m = {source}").statements
    assert isinstance(statement, ast.Assign)
    assert statement.expression.describe() == expected


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("m1 = C4", "Assign(m1, Note(C4))"),
        ("track violin = m1", "Track(violin, Variable(m1))"),
        ("def g(): Note = C4", "Definition(g, [], Note, Note(C4))"),
        (
            "def f(p: Phrase, n: Int): Phrase = p*n",
            "Definition(f, [p: Phrase, n: Int], Phrase, Repeat(Variable(p), Variable(n)))",
        ),
        (
            "def up(x: Note, i: Interval): Note = x + i",
            "Definition(up, [x: Note, i: Interval], Note, Transpose(Variable(x), +Variable(i)))",
        ),
    ],
)
def test_statement_describe(source: str, expected: str) -> None:
    (statement,) = parse(source).statements
    assert statement.describe() == expected


# 문장마다 한 줄이고 헤더는 나오지 않는다.
def test_one_line_per_statement_without_headers() -> None:
    source = "time 4/4\nkey C\n\nm1 = C4 E4 G4 E4\ntrack piano = m1 m1+2d\n"
    assert describe(source).splitlines() == [
        "Assign(m1, Sequence[Note(C4), Note(E4), Note(G4), Note(E4)])",
        "Track(piano, Sequence[Variable(m1), Transpose(Variable(m1), +2d)])",
    ]
    assert describe("time 3/4\ntempo 90") == ""


# 형식이 달라도 같은 AST면 출력이 같다.
def test_output_does_not_depend_on_spacing() -> None:
    assert describe("m1=a+2d*2&b") == describe("m1 = a + 2d * 2 & b")
    assert describe("m1 = (C4\n  D4)") == describe("m1 = (C4 D4)")
