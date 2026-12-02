import pytest

from clef import ast
from clef.check.recursion import Visit, report_recursion
from clef.common.span import SourceFile
from clef.diagnostics import DiagnosticBag
from clef.lexer.lexer import lex
from clef.parser.parser import parse_program


def recursion(text: str) -> tuple[bool, list[str]]:
    bag = DiagnosticBag()
    program = parse_program(lex(SourceFile("t.clef", text), bag), bag)
    assert program is not None, [str(d) for d in bag]
    functions = {s.name: s for s in program.statements if isinstance(s, ast.Definition)}
    found = report_recursion(functions, bag)
    return found, [f"t.clef:{d}" for d in bag]


def e401(place: str, name: str, path: str) -> str:
    return f"t.clef:{place}: error[E401]: function '{name}' is recursive ({path})"


def test_visit_has_three_states() -> None:
    assert [state.name for state in Visit] == ["NEW", "ACTIVE", "DONE"]


@pytest.mark.parametrize(
    "source",
    [
        "track piano = C4",
        "def f(p: Phrase): Phrase = p\ntrack piano = f(C4)",
        "def f(p: Phrase): Phrase = g(p)\ndef g(p: Phrase): Phrase = p",
        "def g(p: Phrase): Phrase = p\ndef f(p: Phrase): Phrase = g(g(p)) g(p)",
        # 마름모꼴: d에 두 길로 닿지만 순환은 아니다.
        "def a(p: Phrase): Phrase = b(p) c(p)\ndef b(p: Phrase): Phrase = d(p)\n"
        "def c(p: Phrase): Phrase = d(p)\ndef d(p: Phrase): Phrase = p",
        # 다른 뿌리에서 이미 끝난 함수로 가는 호출
        "def a(p: Phrase): Phrase = b(p)\ndef b(p: Phrase): Phrase = p\n"
        "def c(p: Phrase): Phrase = a(p) b(p)",
    ],
)
def test_no_recursion(source: str) -> None:
    assert recursion(source) == (False, [])


# SPEC 4단계 예시
def test_self_recursion() -> None:
    source = "def f(p: Phrase): Phrase = f(p) p\ntrack piano = f(C4:4)"
    assert recursion(source) == (True, [e401("1:28", "f", "f -> f")])


def test_mutual_recursion_is_reported_at_the_call_that_closes_the_cycle() -> None:
    source = "def f(p: Phrase): Phrase = g(p)\ndef g(p: Phrase): Phrase = f(p)"
    assert recursion(source) == (True, [e401("2:28", "f", "f -> g -> f")])


def test_three_cycle() -> None:
    source = (
        "def f(p: Phrase): Phrase = g(p)\ndef g(p: Phrase): Phrase = h(p)\n"
        "def h(p: Phrase): Phrase = p f(p)"
    )
    assert recursion(source) == (True, [e401("3:30", "f", "f -> g -> h -> f")])


def test_path_starts_at_the_function_the_cycle_returns_to() -> None:
    # a는 순환으로 들어가는 길일 뿐이므로 경로에 나오지 않는다.
    source = (
        "def a(p: Phrase): Phrase = b(p)\ndef b(p: Phrase): Phrase = c(p)\n"
        "def c(p: Phrase): Phrase = b(p)"
    )
    assert recursion(source) == (True, [e401("3:28", "b", "b -> c -> b")])


def test_recursive_call_inside_an_argument() -> None:
    source = "def f(p: Phrase): Phrase = g(f(p))\ndef g(p: Phrase): Phrase = p"
    assert recursion(source) == (True, [e401("1:30", "f", "f -> f")])


def test_every_closing_call_is_reported() -> None:
    source = "def f(p: Phrase): Phrase = f(p) g(p)\ndef g(p: Phrase): Phrase = g(p) f(p)"
    assert recursion(source) == (
        True,
        [
            e401("1:28", "f", "f -> f"),
            e401("2:28", "g", "g -> g"),
            e401("2:33", "f", "f -> g -> f"),
        ],
    )


def test_two_separate_cycles() -> None:
    source = (
        "def a(p: Phrase): Phrase = b(p)\ndef b(p: Phrase): Phrase = a(p)\n"
        "def c(p: Phrase): Phrase = c(p)"
    )
    assert recursion(source) == (
        True,
        [e401("2:28", "a", "a -> b -> a"), e401("3:28", "c", "c -> c")],
    )


def test_cycle_is_found_whatever_the_declaration_order() -> None:
    source = "def g(p: Phrase): Phrase = f(p)\ndef f(p: Phrase): Phrase = g(p)"
    assert recursion(source) == (True, [e401("2:28", "g", "g -> f -> g")])


def test_call_to_an_undefined_name_is_skipped() -> None:
    assert recursion("def f(p: Phrase): Phrase = nope(p)") == (False, [])
    source = "def f(p: Phrase): Phrase = nope(p) f(p)"
    assert recursion(source) == (True, [e401("1:36", "f", "f -> f")])


def test_calling_a_parameter_name_is_not_a_cycle() -> None:
    # g는 정의된 함수가 아니다. E101은 검사기가 낸다.
    assert recursion("def f(g: Phrase): Phrase = g(g)") == (False, [])


def test_a_long_chain_of_functions_does_not_crash() -> None:
    lines = [f"def f{i}(p: Phrase): Phrase = f{i + 1}(p)" for i in range(4999)]
    lines.append("def f4999(p: Phrase): Phrase = p")
    assert recursion("\n".join(lines)) == (False, [])
    assert recursion("\n".join(reversed(lines))) == (False, [])


def test_a_cycle_through_thousands_of_functions_is_found() -> None:
    count = 3000
    lines = [f"def f{i}(p: Phrase): Phrase = f{(i + 1) % count}(p)" for i in range(count)]
    found, errors = recursion("\n".join(lines))
    path = " -> ".join([*(f"f{i}" for i in range(count)), "f0"])
    assert found
    assert errors == [e401("3000:32", "f0", path)]
