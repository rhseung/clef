from fractions import Fraction

import pytest

from clef.check.checker import Checker, CheckResult, did_you_mean, edit_distance
from clef.common.span import SourceFile
from clef.diagnostics import Code, DiagnosticBag
from clef.lexer.lexer import lex
from clef.music.pitch import Accidental, Key, Letter, Mode
from clef.parser.parser import parse_program

UP = "def up(p: Phrase, i: Interval): Phrase = p + i\n"
PLUS_HINT = "(expected (Note + Interval) or (Phrase + Interval))"
STAR_HINT = "(expected (Note * Int) or (Phrase * Int))"
AMP_HINT = "(expected Note or Phrase on both sides)"


def analyze(text: str) -> tuple[CheckResult, list[str]]:
    bag = DiagnosticBag()
    program = parse_program(lex(SourceFile("t.clef", text), bag), bag)
    assert program is not None, [str(d) for d in bag]
    result = Checker(program, bag).check()
    return result, [f"t.clef:{d}" for d in bag]


def check(text: str) -> tuple[list[str], list[str]]:
    result, diagnostics = analyze(text)
    return result.bindings, diagnostics


def errors(text: str) -> list[str]:
    return check(text)[1]


def track_type(expr: str, before: str = "") -> str:
    # 오류 없이 검사된 트랙 식의 타입
    bindings, diagnostics = check(f"{before}track piano = {expr}")
    assert [d for d in diagnostics if "error" in d] == []
    return bindings[-1].removeprefix("track piano : ")


def track_errors(expr: str, before: str = "") -> list[str]:
    # 트랙 줄에서 나온 진단. "t.clef:줄:" 뒤만 남긴다. 앞 줄의 W601은 뺀다.
    place = f"t.clef:{before.count(chr(10)) + 1}:"
    found = errors(f"{before}track piano = {expr}")
    return [d.removeprefix(place) for d in found if d.startswith(place)]


def test_spec_program_p() -> None:
    source = "time 4/4\nkey C\n\nm1 = C4 E4 G4 E4\ntrack piano = m1 m1+2d\n"
    assert check(source) == (["m1 : Phrase", "track piano : Phrase"], [])


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        (
            "m1 = C4:4\ntrack piano = m2",
            [
                "t.clef:1:1: warning[W601]: 'm1' is defined but never used",
                "t.clef:2:15: error[E101]: undefined name 'm2' (did you mean 'm1'?)",
            ],
        ),
        (
            "time 4/4\ntime 3/4\ntrack piano = C4:4",
            ["t.clef:2:1: error[E102]: duplicate header 'time'"],
        ),
        (
            "m1 = C4:4\nm1 = D4:4\ntrack piano = m1",
            ["t.clef:2:1: error[E103]: 'm1' is already defined at line 1"],
        ),
        (
            "track pino = C4:4",
            ["t.clef:1:7: error[E104]: unknown instrument 'pino' (did you mean 'piano'?)"],
        ),
        (
            "track piano = C4 + C4",
            [
                "t.clef:1:18: error[E201]: operator '+' is not defined for (Note, Note) "
                "(expected (Note + Interval) or (Phrase + Interval))"
            ],
        ),
        (
            "track piano = C4 2d",
            ["t.clef:1:18: error[E201]: sequence items must be Note or Phrase, found Interval"],
        ),
        (
            "def up(p: Phrase, i: Interval): Phrase = p + i\ntrack piano = up(C4)",
            ["t.clef:2:15: error[E203]: 'up' expects 2 arguments, found 1"],
        ),
        (
            "def f(p: Phrase): Interval = p\ntrack piano = C4:4",
            [
                "t.clef:1:5: warning[W601]: 'f' is defined but never used",
                "t.clef:1:30: error[E204]: function 'f' returns Interval, "
                "but its body has type Phrase",
            ],
        ),
        (
            "def f(p: Phrase): Phrase = f(p) p\ntrack piano = f(C4:4)",
            ["t.clef:1:28: error[E401]: function 'f' is recursive (f -> f)"],
        ),
    ],
)
def test_spec_diagnostics(source: str, expected: list[str]) -> None:
    assert errors(source) == expected


@pytest.mark.parametrize(
    ("expr", "expected"),
    [
        ("C4", "Note"),
        ("C4 + 2d", "Note"),
        ("C4 - 3st", "Note"),
        ("C4 E4", "Phrase"),
        ("m1 + 2d", "Phrase"),
        ("m1 - 2d", "Phrase"),
        ("m1 * 2", "Phrase"),
        ("C4 * 2", "Phrase"),
        ("_", "Phrase"),
        ("C4 | E4 |", "Phrase"),
        ("[C4 E4]:1", "Phrase"),
        ("[C4]:1", "Phrase"),
        ("C4 & E4", "Phrase"),
        ("m1 & C4", "Phrase"),
        ("(C4)", "Note"),
        ("up(m1, 2d)", "Phrase"),
        ("up(C4, 2d)", "Phrase"),  # Note 인수를 Phrase 매개변수에. 결과는 선언한 반환 타입
        ("up(C4, 2d) * 2 + 1st & m1", "Phrase"),
    ],
)
def test_expression_types(expr: str, expected: str) -> None:
    assert track_type(expr, f"{UP}m1 = C4 E4\n") == expected


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("a = 3", "a : Int"),
        ("a = 2d", "a : Interval"),
        ("a = 3st", "a : Interval"),
        ("a = C4:2", "a : Note"),
        ("a = _", "a : Phrase"),
    ],
)
def test_variable_binding_types(source: str, expected: str) -> None:
    assert check(source)[0] == [expected]


def test_bindings_are_listed_in_statement_order() -> None:
    source = "m1 = C4\ndef none(): Note = C4\ntrack flute = m1 none()\n" + UP + "i = 2d"
    assert check(source)[0] == [
        "m1 : Note",
        "none : () -> Note",
        "track flute : Phrase",
        "up : (Phrase, Interval) -> Phrase",
        "i : Interval",
    ]


@pytest.mark.parametrize(
    ("expr", "expected"),
    [
        ("C4 + C4", [f"18: error[E201]: operator '+' is not defined for (Note, Note) {PLUS_HINT}"]),
        ("C4 - C4", [f"18: error[E201]: operator '-' is not defined for (Note, Note) {PLUS_HINT}"]),
        (
            "2d + 2d",
            [f"18: error[E201]: operator '+' is not defined for (Interval, Interval) {PLUS_HINT}"],
        ),
        ("C4 + 2", [f"18: error[E201]: operator '+' is not defined for (Note, Int) {PLUS_HINT}"]),
        (
            "m1 * 2d",
            [f"18: error[E201]: operator '*' is not defined for (Phrase, Interval) {STAR_HINT}"],
        ),
        ("2 * 2", [f"17: error[E201]: operator '*' is not defined for (Int, Int) {STAR_HINT}"]),
        (
            "2d & C4",
            [f"18: error[E201]: operator '&' is not defined for (Interval, Note) {AMP_HINT}"],
        ),
        ("C4 & 3", [f"18: error[E201]: operator '&' is not defined for (Note, Int) {AMP_HINT}"]),
        ("C4 2d", ["18: error[E201]: sequence items must be Note or Phrase, found Interval"]),
        (
            "3 C4 2d",
            [
                "15: error[E201]: sequence items must be Note or Phrase, found Int",
                "20: error[E201]: sequence items must be Note or Phrase, found Interval",
            ],
        ),
        ("[2d]:1", ["16: error[E201]: group body must be Note or Phrase, found Interval"]),
        ("3", ["15: error[E201]: track must be Note or Phrase, found Int"]),
        ("2d", ["15: error[E201]: track must be Note or Phrase, found Interval"]),
        ("up(m1)", ["15: error[E203]: 'up' expects 2 arguments, found 1"]),
        ("up(m1, 2d, 3)", ["15: error[E203]: 'up' expects 2 arguments, found 3"]),
        ("up(m1, 3)", ["22: error[E203]: argument 2 of 'up' must be Interval, found Int"]),
        (
            "up(2d, C4)",
            [
                "18: error[E203]: argument 1 of 'up' must be Phrase, found Interval",
                "22: error[E203]: argument 2 of 'up' must be Interval, found Note",
            ],
        ),
        ("up", ["15: error[E203]: 'up' is a function and must be called"]),
    ],
)
def test_type_errors(expr: str, expected: list[str]) -> None:
    assert track_errors(expr, f"{UP}m1 = C4 E4\n") == expected


def test_argument_count_message_uses_singular_for_one_parameter() -> None:
    source = "def f(p: Phrase): Phrase = p\ntrack piano = f()"
    assert errors(source) == ["t.clef:2:15: error[E203]: 'f' expects 1 argument, found 0"]
    source = "def f(): Phrase = C4\ntrack piano = f(C4)"
    assert errors(source) == ["t.clef:2:15: error[E203]: 'f' expects 0 arguments, found 1"]


def test_note_parameter_does_not_accept_a_phrase() -> None:
    source = "def f(n: Note): Note = n\ntrack piano = f(C4) f(C4 E4)"
    assert errors(source) == [
        "t.clef:2:23: error[E203]: argument 1 of 'f' must be Note, found Phrase"
    ]


def test_call_returns_the_declared_type() -> None:
    assert track_type("C4 * count()", "def count(): Int = 3\n") == "Phrase"
    assert track_type("C4 + by()", "def by(): Interval = 2d\n") == "Note"


@pytest.mark.parametrize(
    ("expr", "expected"),
    [
        (
            "(C4 + C4) + 2d",
            [f"19: error[E201]: operator '+' is not defined for (Note, Note) {PLUS_HINT}"],
        ),
        (
            "(C4 + C4) & 2d",
            [f"19: error[E201]: operator '+' is not defined for (Note, Note) {PLUS_HINT}"],
        ),
        (
            "(C4 + C4) * 2d",
            [f"19: error[E201]: operator '+' is not defined for (Note, Note) {PLUS_HINT}"],
        ),
        ("qqqqq + 2d * 3 & C4", ["15: error[E101]: undefined name 'qqqqq'"]),
        (
            "qqqqq E4 [qqqqq]:1",
            [
                "15: error[E101]: undefined name 'qqqqq'",
                "25: error[E101]: undefined name 'qqqqq'",
            ],
        ),
        (
            "up(qqqqq, qqqqq)",
            [
                "18: error[E101]: undefined name 'qqqqq'",
                "25: error[E101]: undefined name 'qqqqq'",
            ],
        ),
        (
            "qqqqq(C4 + C4) + 2d",
            [
                "15: error[E101]: undefined name 'qqqqq'",
                f"24: error[E201]: operator '+' is not defined for (Note, Note) {PLUS_HINT}",
            ],
        ),
    ],
)
def test_error_type_does_not_cascade(expr: str, expected: list[str]) -> None:
    assert track_errors(expr, UP) == expected


def test_failed_definition_is_registered_with_the_error_type() -> None:
    bindings, diagnostics = check("m1 = C4 + C4\nm2 = m1 + C4\ntrack piano = m1 m2")
    assert bindings == ["m1 : <error>", "m2 : <error>", "track piano : Phrase"]
    assert diagnostics == [
        f"t.clef:1:9: error[E201]: operator '+' is not defined for (Note, Note) {PLUS_HINT}"
    ]


def test_wrong_argument_count_still_gives_the_return_type() -> None:
    assert errors(UP + "track piano = up(C4) + 2d") == [
        "t.clef:2:15: error[E203]: 'up' expects 2 arguments, found 1"
    ]


def test_body_with_an_error_is_not_reported_again_as_e204() -> None:
    source = "def f(p: Phrase): Interval = nothing\ntrack piano = C4 + f(C4)"
    assert errors(source) == ["t.clef:1:30: error[E101]: undefined name 'nothing'"]


def test_variable_is_visible_only_after_its_line() -> None:
    assert errors("track piano = m1\nm1 = C4") == [
        "t.clef:1:15: error[E101]: undefined name 'm1'",
        "t.clef:2:1: warning[W601]: 'm1' is defined but never used",
    ]
    assert errors("m1 = m1\ntrack piano = C4") == [
        "t.clef:1:1: warning[W601]: 'm1' is defined but never used",
        "t.clef:1:6: error[E101]: undefined name 'm1'",
    ]


def test_functions_can_be_called_before_their_definition() -> None:
    source = "track piano = f(C4)\ndef f(p: Phrase): Phrase = g(p)\ndef g(p: Phrase): Phrase = p"
    assert check(source) == (
        ["track piano : Phrase", "f : (Phrase) -> Phrase", "g : (Phrase) -> Phrase"],
        [],
    )


def test_function_body_sees_only_globals_defined_above_it() -> None:
    source = (
        "above = C4\ndef f(p: Phrase): Phrase = p above below\nbelow = E4\n"
        "track piano = f(C4) below"
    )
    assert errors(source) == ["t.clef:2:36: error[E101]: undefined name 'below'"]


def test_parameter_shadows_a_global_variable() -> None:
    source = "m1 = C4\ndef f(m1: Int): Phrase = C4 * m1\ntrack piano = f(2)"
    assert errors(source) == ["t.clef:1:1: warning[W601]: 'm1' is defined but never used"]


def test_parameter_is_not_visible_outside_the_body() -> None:
    source = "def f(inner: Phrase): Phrase = inner\ntrack piano = f(C4) inner"
    assert errors(source) == ["t.clef:2:21: error[E101]: undefined name 'inner'"]


def test_parameter_cannot_be_called() -> None:
    source = "def f(p: Phrase): Phrase = p(C4)\ntrack piano = f(C4)"
    assert errors(source) == ["t.clef:1:28: error[E101]: undefined name 'p' (did you mean 'f'?)"]


def test_calling_a_variable_is_e101() -> None:
    source = "m1 = C4\ntrack piano = m1(C4) m1"
    assert errors(source) == ["t.clef:2:15: error[E101]: undefined name 'm1'"]


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        (
            "m1 = C4\ndef m1(p: Phrase): Phrase = p\ntrack piano = m1",
            ["t.clef:2:5: error[E103]: 'm1' is already defined at line 1"],
        ),
        (
            "def m1(p: Phrase): Phrase = p\nm1 = C4\ntrack piano = m1(C4)",
            ["t.clef:2:1: error[E103]: 'm1' is already defined at line 1"],
        ),
        (
            "def f(): Phrase = C4\n\ndef f(): Phrase = E4\ntrack piano = f()",
            ["t.clef:3:5: error[E103]: 'f' is already defined at line 1"],
        ),
        (
            "m1 = C4\nm1 = D4\nm1 = E4\ntrack piano = m1",
            [
                "t.clef:2:1: error[E103]: 'm1' is already defined at line 1",
                "t.clef:3:1: error[E103]: 'm1' is already defined at line 1",
            ],
        ),
        (
            "def f(p: Phrase, q: Int, p: Phrase): Phrase = p\ntrack piano = f(C4, 1, C4)",
            ["t.clef:1:26: error[E103]: 'p' is already defined at line 1"],
        ),
    ],
)
def test_duplicate_definitions(source: str, expected: list[str]) -> None:
    assert errors(source) == expected


def test_first_definition_wins() -> None:
    bindings, _ = check("m1 = 3\nm1 = C4\nn = m1")
    assert bindings == ["m1 : Int", "n : Int"]


def test_identical_redefinition_keeps_the_first_definition() -> None:
    source = "m1 = C4\nm1 = C4\ntrack piano = m1"
    assert errors(source) == ["t.clef:2:1: error[E103]: 'm1' is already defined at line 1"]


@pytest.mark.parametrize(
    ("a", "b", "expected"),
    [
        ("", "", 0),
        ("", "abc", 3),
        ("abc", "", 3),
        ("m1", "m1", 0),
        ("m2", "m1", 1),
        ("pino", "piano", 1),
        ("piano", "pino", 1),
        ("ab", "ba", 2),
        ("kitten", "sitting", 3),
        ("flute", "piano", 5),
    ],
)
def test_edit_distance(a: str, b: str, expected: int) -> None:
    assert edit_distance(a, b) == expected


@pytest.mark.parametrize(
    ("name", "candidates", "expected"),
    [
        ("pino", ["flute", "piano"], "did you mean 'piano'?"),
        ("abx", ["abc", "abd"], "did you mean 'abc'?"),  # 거리가 같으면 먼저 나온 것
        ("abc", ["abxy", "abd"], "did you mean 'abd'?"),  # 더 가까운 것
        ("ab", ["abcd"], "did you mean 'abcd'?"),  # 거리 2까지
        ("ab", ["abcde"], None),  # 거리 3
        ("abcdef", ["abc"], None),
        ("m1", [], None),
    ],
)
def test_did_you_mean(name: str, candidates: list[str], expected: str | None) -> None:
    assert did_you_mean(name, candidates) == expected


def test_variable_suggestions_include_parameters() -> None:
    source = "def f(melody: Phrase): Phrase = melodi\ntrack piano = f(C4)"
    assert errors(source) == [
        "t.clef:1:33: error[E101]: undefined name 'melodi' (did you mean 'melody'?)"
    ]


def test_call_suggestions_are_functions_only() -> None:
    source = "def twice(p: Phrase): Phrase = p p\ntwico = C4\ntrack piano = twicx(twico) twice(C4)"
    assert errors(source) == [
        "t.clef:3:15: error[E101]: undefined name 'twicx' (did you mean 'twice'?)"
    ]


@pytest.mark.parametrize(
    ("name", "hint"),
    [
        ("flut", " (did you mean 'flute'?)"),
        ("violinn", " (did you mean 'violin'?)"),
        ("kazoo", ""),
    ],
)
def test_unknown_instrument(name: str, hint: str) -> None:
    expected = f"t.clef:1:7: error[E104]: unknown instrument '{name}'{hint}"
    assert errors(f"track {name} = C4") == [expected]


def test_track_with_unknown_instrument_is_still_type_checked() -> None:
    assert errors("track pino = 3") == [
        "t.clef:1:7: error[E104]: unknown instrument 'pino' (did you mean 'piano'?)",
        "t.clef:1:14: error[E201]: track must be Note or Phrase, found Int",
    ]


def test_headers_are_stored() -> None:
    result, diagnostics = analyze("time 3/8\nkey F# minor\ntempo 90\nunit 1/8\ntrack piano = C4")
    header = result.header
    assert diagnostics == []
    assert (header.time_numerator, header.time_denominator) == (3, 8)
    assert header.key == Key(Letter.F, Accidental.SHARP, Mode.MINOR)
    assert header.tempo == 90
    assert header.unit == Fraction(1, 8)
    assert header.measure == Fraction(3, 8)


def test_missing_headers_use_defaults() -> None:
    header = analyze("track piano = C4")[0].header
    assert (header.time_numerator, header.time_denominator, header.tempo) == (4, 4, 120)
    assert str(header.key) == "C major"
    assert header.unit == Fraction(1, 4)


@pytest.mark.parametrize(
    "header",
    ["time 1/1", "time 7/8", "time 4/64", "unit 1/3", "unit 3/2", "tempo 4", "tempo 1000"],
)
def test_valid_header_values(header: str) -> None:
    assert errors(f"{header}\ntrack piano = C4") == []


@pytest.mark.parametrize(
    ("header", "reason"),
    [
        ("time 4/3", "the denominator must be a power of two"),
        ("time 4/0", "the denominator must be a power of two"),
        ("time 4/6", "the denominator must be a power of two"),
        ("unit 0/4", "both numbers must be at least 1"),
        ("unit 1/0", "both numbers must be at least 1"),
        ("tempo 3", "the tempo must be from 4 to 1000"),
        ("tempo 0", "the tempo must be from 4 to 1000"),
        ("tempo 1001", "the tempo must be from 4 to 1000"),
    ],
)
def test_header_out_of_range(header: str, reason: str) -> None:
    result, diagnostics = analyze(f"{header}\ntrack piano = C4")
    assert diagnostics == [f"t.clef:1:1: error[E105]: invalid header '{header}': {reason}"]
    # 틀린 헤더는 기본값으로 둔다.
    assert (result.header.time_denominator, result.header.tempo) == (4, 120)
    assert result.header.unit == Fraction(1, 4)


def test_time_numerator_must_be_at_least_one() -> None:
    assert [d.split(": ")[1] for d in errors("time 0/4\ntrack piano = C4")] == ["error[E105]"]


@pytest.mark.parametrize(
    ("headers", "keyword"),
    [
        ("time 4/4\ntime 3/4", "time"),
        ("key C\nkey G minor", "key"),
        ("tempo 100\ntempo 100", "tempo"),
        ("unit 1/4\nunit 1/8", "unit"),
    ],
)
def test_duplicate_header(headers: str, keyword: str) -> None:
    result, diagnostics = analyze(f"{headers}\ntrack piano = C4")
    assert diagnostics == [f"t.clef:2:1: error[E102]: duplicate header '{keyword}'"]
    assert result.header.measure == 1  # 먼저 쓴 헤더가 남는다.


def test_duplicate_header_is_not_range_checked() -> None:
    assert errors("tempo 100\ntempo 0\ntrack piano = C4") == [
        "t.clef:2:1: error[E102]: duplicate header 'tempo'"
    ]


def test_mutual_recursion() -> None:
    source = "def f(p: Phrase): Phrase = g(p)\ndef g(p: Phrase): Phrase = f(p)\ntrack piano = f(C4)"
    assert errors(source) == ["t.clef:2:28: error[E401]: function 'f' is recursive (f -> g -> f)"]


def test_three_cycle() -> None:
    source = (
        "def f(p: Phrase): Phrase = g(p)\ndef g(p: Phrase): Phrase = h(p)\n"
        "def h(p: Phrase): Phrase = f(p)\ntrack piano = f(C4)"
    )
    assert errors(source) == [
        "t.clef:3:28: error[E401]: function 'f' is recursive (f -> g -> h -> f)"
    ]


def test_undefined_call_inside_a_recursive_function() -> None:
    source = "def f(p: Phrase): Phrase = nope(p) f(p)\ntrack piano = f(C4)"
    assert errors(source) == [
        "t.clef:1:28: error[E101]: undefined name 'nope'",
        "t.clef:1:36: error[E401]: function 'f' is recursive (f -> f)",
    ]


def chain(count: int) -> str:
    lines = [f"def f{i}(p: Phrase): Phrase = f{i + 1}(p)" for i in range(count - 1)]
    lines.append(f"def f{count - 1}(p: Phrase): Phrase = p")
    return "\n".join([*lines, "track piano = f0(C4:4)"])


def test_call_chain_limit() -> None:
    assert errors(chain(64)) == []
    assert errors(chain(65)) == [
        "t.clef:66:15: error[E403]: expansion limit exceeded (calls are more than 64 deep)"
    ]


def test_thousands_of_chained_functions_do_not_crash() -> None:
    bindings, diagnostics = check(chain(5000))
    assert len(bindings) == 5001
    assert diagnostics == [
        "t.clef:5001:15: error[E403]: expansion limit exceeded (calls are more than 64 deep)"
    ]


def test_expanded_nesting_limit() -> None:
    source = (
        f"def f(p: Phrase): Phrase = p{' + 1d' * 300}\n"
        f"def g(p: Phrase): Phrase = f(p){' + 1d' * 300}\ntrack piano = g(C4:4)"
    )
    assert errors(source) == [
        "t.clef:3:15: error[E013]: nesting is too deep (more than 500 after expanding calls)"
    ]


def test_expansion_is_not_measured_when_there_is_recursion() -> None:
    source = chain(65) + "\ndef r(p: Phrase): Phrase = r(p)"
    assert [d.split(": ")[1] for d in errors(source)] == ["error[E401]"]


def test_unused_variable_and_function() -> None:
    source = "m1 = C4\ndef f(p: Phrase): Phrase = p\ntrack piano = C4"
    assert errors(source) == [
        "t.clef:1:1: warning[W601]: 'm1' is defined but never used",
        "t.clef:2:5: warning[W601]: 'f' is defined but never used",
    ]


def test_use_inside_a_function_body_counts() -> None:
    source = (
        "m1 = C4\ndef f(p: Phrase): Phrase = p m1\ndef g(p: Phrase): Phrase = f(p)\n"
        "track piano = C4"
    )
    assert errors(source) == ["t.clef:3:5: warning[W601]: 'g' is defined but never used"]


def test_unused_parameter_is_not_reported() -> None:
    assert errors("def f(p: Phrase): Phrase = C4\ntrack piano = f(C4)") == []


def test_no_track_warning() -> None:
    assert errors("m1 = C4\nn = m1") == [
        "t.clef:1:1: warning[W602]: no track is defined",
        "t.clef:2:1: warning[W601]: 'n' is defined but never used",
    ]
    # 같은 위치이면 코드 순서
    assert errors("m1 = C4") == [
        "t.clef:1:1: warning[W601]: 'm1' is defined but never used",
        "t.clef:1:1: warning[W602]: no track is defined",
    ]


def test_warnings_alone_are_not_errors() -> None:
    bag = DiagnosticBag()
    program = parse_program(lex(SourceFile("t.clef", "m1 = C4"), bag), bag)
    assert program is not None
    Checker(program, bag).check()
    assert [d.code for d in bag] == [Code.W601, Code.W602]
    assert not bag.has_errors


def test_checker_raises_every_code_of_its_stage() -> None:
    sources = [
        "m1 = C4:4\ntrack piano = m2",
        "time 4/4\ntime 3/4\ntempo 0\ntrack pino = C4 + C4",
        UP + "track piano = up(C4)",
        "m1 = C4\nm1 = D4\ndef f(p: Phrase): Interval = p\ndef r(p: Phrase): Phrase = r(p)",
        chain(65),
        f"def f(p: Phrase): Phrase = p{' + 1d' * 300}\n"
        f"def g(p: Phrase): Phrase = f(p){' + 1d' * 300}\ntrack piano = g(C4:4)",
    ]
    seen: set[str] = set()
    for source in sources:
        seen.update(d.split("[")[1].split("]")[0] for d in errors(source))
    assert seen == {
        "E013", "E101", "E102", "E103", "E104", "E105", "E201", "E203", "E204",
        "E401", "E403", "W601", "W602",
    }  # fmt: skip
