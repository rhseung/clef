import pytest

from clef import ast
from clef.check.calls import (
    MAX_CALL_CHAIN,
    Expansion,
    _dependency_order,
    calls_in,
    check_expansion,
)
from clef.common.span import SourceFile
from clef.diagnostics import DiagnosticBag
from clef.lexer.lexer import lex
from clef.parser.parser import parse_program
from clef.parser.rules import MAX_DEPTH

E403 = "error[E403]: expansion limit exceeded (calls are more than 64 deep)"
E013 = "error[E013]: nesting is too deep (more than 500 after expanding calls)"


def parse(text: str) -> ast.Program:
    bag = DiagnosticBag()
    program = parse_program(lex(SourceFile("t.clef", text), bag), bag)
    assert program is not None, [str(d) for d in bag]
    return program


def functions_of(program: ast.Program) -> dict[str, ast.Definition]:
    return {s.name: s for s in program.statements if isinstance(s, ast.Definition)}


def roots_of(program: ast.Program) -> list[ast.Expression]:
    return [s.expression for s in program.statements if not isinstance(s, ast.Definition)]


def expand(text: str) -> list[str]:
    program = parse(text)
    bag = DiagnosticBag()
    check_expansion(functions_of(program), roots_of(program), bag)
    return [f"t.clef:{d}" for d in bag]


def measure(text: str) -> tuple[int, int]:
    # 마지막 문장의 식을 잰 (펼친 깊이, 호출 단계 수)
    program = parse(text)
    functions = functions_of(program)
    expansion = Expansion(DiagnosticBag())
    for name in _dependency_order(functions):
        expansion.functions[name] = expansion.measure(functions[name].body, report=False)
    extent = expansion.measure(roots_of(program)[-1], report=False)
    return extent.depth, extent.chain


def chain(count: int, track: str = "f0(C4:4)") -> str:
    # f0 -> f1 -> ... -> f(count-1). 마지막 함수만 아무것도 부르지 않는다.
    lines = [f"def f{i}(p: Phrase): Phrase = f{i + 1}(p)" for i in range(count - 1)]
    lines.append(f"def f{count - 1}(p: Phrase): Phrase = p")
    return "\n".join([*lines, f"track piano = {track}"])


def transposed(base: str, count: int) -> str:
    # 이조를 count번 겹치면 AST 깊이가 count만큼 늘어난다.
    return base + " + 1d" * count


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("m = C4 E4", []),
        ("m = f(C4)", ["f(C4)"]),
        ("m = f(g(C4)) h(C4)", ["f(g(C4))", "g(C4)", "h(C4)"]),
        ("m = a(C4) & (b(C4) + 2d) c(C4) * 2", ["a(C4)", "b(C4)", "c(C4)"]),
        ("m = [f(C4) g(C4)]:2", ["f(C4)", "g(C4)"]),
        ("m = f(g(h(C4)), i(C4))", ["f(g(h(C4)), i(C4))", "g(h(C4))", "h(C4)", "i(C4)"]),
    ],
)
def test_calls_in_returns_calls_in_source_order(source: str, expected: list[str]) -> None:
    assert [str(call) for call in calls_in(roots_of(parse(source))[0])] == expected


def test_calls_in_handles_a_very_deep_expression() -> None:
    expr = roots_of(parse(f"m = {transposed('f(C4)', MAX_DEPTH - 10)}"))[0]
    assert [call.name for call in calls_in(expr)] == ["f"]


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("def f(p: Phrase): Phrase = p", ["f"]),
        (
            "def f(p: Phrase): Phrase = g(p)\ndef g(p: Phrase): Phrase = h(p)\n"
            "def h(p: Phrase): Phrase = p",
            ["h", "g", "f"],
        ),
        (
            "def h(p: Phrase): Phrase = p\ndef g(p: Phrase): Phrase = h(p)\n"
            "def f(p: Phrase): Phrase = g(p)",
            ["h", "g", "f"],
        ),
        # 정의되지 않은 이름은 순서에 넣지 않는다.
        ("def f(p: Phrase): Phrase = nope(p)", ["f"]),
    ],
)
def test_dependency_order_puts_callees_first(source: str, expected: list[str]) -> None:
    assert _dependency_order(functions_of(parse(source))) == expected


def test_dependency_order_lists_every_function_once_after_its_callees() -> None:
    source = (
        "def a(p: Phrase): Phrase = b(p) c(p)\ndef b(p: Phrase): Phrase = d(p)\n"
        "def c(p: Phrase): Phrase = d(p) b(p)\ndef d(p: Phrase): Phrase = p"
    )
    functions = functions_of(parse(source))
    order = _dependency_order(functions)
    assert sorted(order) == ["a", "b", "c", "d"]
    for name, definition in functions.items():
        for call in calls_in(definition.body):
            assert order.index(call.name) < order.index(name)


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("m = C4", (1, 0)),
        ("m = C4 + 2d", (2, 0)),
        ("m = (C4 + 2d) * 2", (3, 0)),
        ("def f(p: Phrase): Phrase = p + 2d\nm = f(C4)", (3, 1)),
        # 인수가 본문보다 깊으면 인수 쪽에 한 층을 더한다.
        ("def f(p: Phrase): Phrase = p\nm = f(C4 + 1d + 1d + 1d)", (5, 1)),
        ("def f(p: Phrase): Phrase = p\nm = f(f(C4))", (3, 1)),
        ("def f(p: Phrase): Phrase = p\ndef g(p: Phrase): Phrase = f(p)\nm = g(C4)", (3, 2)),
        ("m = nope(C4)", (2, 1)),
    ],
)
def test_measure_depth_and_call_chain(source: str, expected: tuple[int, int]) -> None:
    assert measure(source) == expected


def test_call_chain_of_exactly_the_limit_is_allowed() -> None:
    assert measure(chain(MAX_CALL_CHAIN))[1] == MAX_CALL_CHAIN
    assert expand(chain(MAX_CALL_CHAIN)) == []


def test_call_chain_over_the_limit_is_e403_at_the_call() -> None:
    assert expand(chain(MAX_CALL_CHAIN + 1)) == [f"t.clef:66:15: {E403}"]


def test_e403_is_reported_in_assignments_too() -> None:
    source = chain(MAX_CALL_CHAIN + 1, "m").replace("track piano = m", "m = C4 f0(C4)")
    assert expand(source) == [f"t.clef:66:8: {E403}"]


def test_e403_is_reported_once_per_call_that_crosses_the_limit() -> None:
    # 바깥 f0은 인수가 이미 한도를 넘었으므로 다시 보고하지 않는다.
    errors = expand(chain(MAX_CALL_CHAIN + 1, "f0(f0(C4:4)) f0(C4:4)"))
    assert errors == [f"t.clef:66:18: {E403}", f"t.clef:66:28: {E403}"]


def test_function_bodies_are_not_reported_until_called() -> None:
    assert expand(chain(MAX_CALL_CHAIN + 1, "C4:4")) == []
    assert expand(chain(MAX_CALL_CHAIN + 1, "f1(C4:4)")) == []


def test_a_chain_of_thousands_of_functions_does_not_crash() -> None:
    assert expand(chain(5000)) == [f"t.clef:5001:15: {E403}"]


def test_expanded_depth_over_the_limit_is_e013_at_the_call() -> None:
    source = (
        f"def f(p: Phrase): Phrase = {transposed('p', 300)}\n"
        f"def g(p: Phrase): Phrase = {transposed('f(p)', 300)}\n"
    )
    assert measure(source + "m = g(C4:4)") == (603, 2)
    assert expand(source + "track piano = g(C4:4)") == [f"t.clef:3:15: {E013}"]
    assert expand(source + "track piano = f(C4:4)") == []
    assert expand(source + "track piano = C4:4") == []


def test_expanded_depth_of_exactly_the_limit_is_allowed() -> None:
    # 본문의 깊이가 499이면 호출을 펼친 깊이가 500이다.
    inside = f"def f(p: Phrase): Phrase = {transposed('p', MAX_DEPTH - 2)}\ntrack piano = f(C4)"
    assert measure(inside) == (MAX_DEPTH, 1)
    assert expand(inside) == []
    outside = f"def f(p: Phrase): Phrase = {transposed('p', MAX_DEPTH - 1)}\ntrack piano = f(C4)"
    assert expand(outside) == [f"t.clef:2:15: {E013}"]


def test_calls_to_undefined_names_are_ignored() -> None:
    assert expand("def f(p: Phrase): Phrase = nope(p)\ntrack piano = f(C4) nope(C4)") == []
