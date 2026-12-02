import pytest

from clef import ast
from clef.check.checker import Checker
from clef.common.span import SourceFile
from clef.diagnostics import DiagnosticBag
from clef.driver import Phase, build_pipeline, evaluate_hir, optimize_ast, optimize_hir
from clef.lexer.lexer import lex
from clef.opt.fold import fold
from clef.parser.parser import parse_program

M1 = "m1 = C4 E4 G4 E4\n"
M1_AST = "Assign(m1, Sequence[Note(C4), Note(E4), Note(G4), Note(E4)])"


def run_stage(
    text: str, stage: str | Phase, diagnostics: DiagnosticBag, *, optimize: bool = True
) -> str | None:
    source = SourceFile("t.clef", text)
    pipeline = build_pipeline(optimize=optimize)
    if isinstance(stage, Phase):
        return pipeline.run_until(source, stage, diagnostics)
    if pipeline.run_until(source, Phase.SEMANTIC_ANALYSIS, diagnostics) is None:
        return None

    silent = DiagnosticBag()
    program = parse_program(lex(source, silent), silent)
    assert program is not None
    checked = Checker(program, silent).check()
    optimized = optimize_ast(program, optimize=optimize)
    if stage == "ast-opt":
        return f"{optimized.describe()}\n"
    hir = evaluate_hir(checked, optimized)
    if stage == "hir-opt":
        hir = optimize_hir(hir, optimize=optimize)
    return f"{hir}\n"


def ast_opt(text: str) -> list[str]:
    bag = DiagnosticBag()
    output = run_stage(text, "ast-opt", bag, optimize=True)
    assert output is not None, [str(d) for d in bag]
    return output.splitlines()


def expr(text: str) -> ast.Expression:
    bag = DiagnosticBag()
    program = parse_program(lex(SourceFile("t.clef", f"x = {text}"), bag), bag)
    assert program is not None
    statement = program.statements[0]
    assert isinstance(statement, ast.Assign)
    return statement.expression


# SPEC 최적화 예시: 이조 접기
@pytest.mark.parametrize(
    ("track", "expected"),
    [
        ("m1 + 2d + 3d", "Track(piano, Transpose(Variable(m1), +5d))"),
        ("m1 + 3st - 3st", "Track(piano, Variable(m1))"),
        ("m1 + 2d + 3st", "Track(piano, Transpose(Transpose(Variable(m1), +2d), +3st))"),
    ],
)
def test_spec_folding(track: str, expected: str) -> None:
    assert ast_opt(f"{M1}track piano = {track}") == [M1_AST, expected]


# SPEC 적용 순서: 인라이닝 뒤에야 연속한 이조가 드러난다.
def test_spec_inlining_then_folding() -> None:
    source = f"def up(p: Phrase): Phrase = p + 2d\n{M1}track piano = up(m1) + 3d"
    assert ast_opt(source) == [M1_AST, "Track(piano, Transpose(Variable(m1), +5d))"]


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("m + 2d + 3d", "m + 5d"),
        ("m - 2d - 3d", "m - 5d"),
        ("m + 2d - 5d", "m - 3d"),
        ("m - 2st + 5st", "m + 3st"),
        ("m + 1d + 2d + 3d", "m + 6d"),
        ("m + 2d - 2d", "m"),
        ("m + 1st + 2st - 3st", "m"),
        ("m + 2d + 3st", "m + 2d + 3st"),
        ("m + 1d + 2d + 1st + 2st", "m + 3d + 3st"),
        ("m + 2d", "m + 2d"),
        ("m + 1d + i", "m + 1d + i"),
        ("m + i + 1d", "m + i + 1d"),
    ],
)
def test_fold(source: str, expected: str) -> None:
    assert str(fold(expr(source))) == expected


def test_fold_reaches_nested_expressions() -> None:
    assert str(fold(expr("(a + 1d + 1d) & [b - 1st - 1st]:2"))) == "a + 2d & [b - 2st]:2"
    assert str(fold(expr("f(a + 1d + 1d)*2"))) == "f(a + 2d) * 2"


def test_folded_transpose_keeps_positions() -> None:
    before = expr("m + 2d + 3d")
    after = fold(before)
    assert isinstance(before, ast.Transpose)
    assert isinstance(before.operand, ast.Transpose)
    assert isinstance(after, ast.Transpose)
    assert after.span == before.span
    assert after.operator_span == before.operand.operator_span
    assert isinstance(after.amount, ast.IntervalLiteral)
    assert (after.sign, after.amount.size_) == (1, 5)
    assert after.amount.span == before.amount.span


def test_function_bodies_are_folded_when_the_definition_stays() -> None:
    source = "def m(p: Phrase): Phrase = | p + 1d + 2d |\ntrack piano = m(C4:4)"
    assert ast_opt(source)[0] == (
        "Definition(m, [p: Phrase], Phrase, Sequence[Bar, Transpose(Variable(p), +3d), Bar])"
    )
