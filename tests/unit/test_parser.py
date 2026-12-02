from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from clef import ast
from clef.common.span import SourceFile
from clef.diagnostics import DiagnosticBag
from clef.driver import Phase, build_pipeline
from clef.grammar.lalr import LALR
from clef.lexer.lexer import lex
from clef.parser.parser import grammar, parse_program

ROOT = Path(__file__).parents[2]


def parse(text: str) -> tuple[ast.Program | None, list[str]]:
    bag = DiagnosticBag()
    tokens = lex(SourceFile("t.clef", text), bag)
    program = None if bag.has_errors else parse_program(tokens, bag)
    return program, [f"t.clef:{d}" for d in bag]


def tree(text: str) -> str | None:
    return build_pipeline(optimize=True).run_until(
        SourceFile("t.clef", text), Phase.PARSING, DiagnosticBag()
    )


def program(text: str) -> ast.Program:
    result, errors = parse(text)
    assert errors == [], errors
    assert result is not None
    return result


def test_grammar_has_no_conflicts() -> None:
    assert LALR.of(grammar()).table.conflicts == []


def test_spec_parse_tree_example() -> None:
    assert tree("track piano = m1 m1+2d\n") == (
        "TrackStatement\n"
        "├─ IDENT piano\n"
        "└─ Parallel\n"
        "   └─ Sequence\n"
        "      ├─ Item -> Postfix -> Atom -> IDENT m1\n"
        "      └─ Item -> Postfix\n"
        "         ├─ Postfix -> Atom -> IDENT m1\n"
        "         ├─ +\n"
        "         └─ Atom -> INTERVAL 2d\n"
    )


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            "track a = m1 +\ntrack b = * 2\n",
            [
                "t.clef:1:15: error[E010]: expected expression after '+'",
                "t.clef:2:11: error[E010]: expected expression, found '*'",
            ],
        ),
        ("m1 = (C4 E4\n", ["t.clef:1:6: error[E011]: unclosed '('"]),
        (
            "m1 = C4 E\n",
            ["t.clef:1:9: error[E002]: note 'E' needs an octave (for example E4)"],
        ),
        (
            "m1 = C4\ntime 3/4\n",
            ["t.clef:2:1: error[E010]: unexpected 'time', headers must come before statements"],
        ),
    ],
)
def test_spec_error_examples(text: str, expected: list[str]) -> None:
    assert parse(text)[1] == expected


@pytest.mark.parametrize("name", ["canon.clef", "program-p.clef"])
def test_examples_parse(name: str) -> None:
    program((ROOT / "examples" / name).read_text(encoding="utf-8"))


@pytest.mark.parametrize(
    "text",
    [
        "time 3/4\nkey A minor\ntempo 90\nunit 1/8\n",
        "def f(p: Phrase, k: Int): Phrase = p * k\ntrack piano = f(C4, 2)\n",
        "def g(): Note = C4\nm = g()\n",
        "m = C4:2 D4:/8 E4:3/2 F4~ F4 _ _:2 |\n",
        "m = [C4 E4 G4]:1 & (D4 | E4) - 2st\n",
    ],
)
def test_every_construct_round_trips_through_str(text: str) -> None:
    first = program(text)
    assert program(str(first)) == first
    assert tree(text) is not None


def test_call_needs_the_paren_attached_to_the_name() -> None:
    (call,) = program("m = f(C4)\n").statements
    (sequence,) = program("m = f (C4)\n").statements
    assert isinstance(call, ast.Assign)
    assert isinstance(call.expression, ast.Call)
    assert isinstance(sequence, ast.Assign)
    assert isinstance(sequence.expression, ast.Sequence)


def test_precedence_of_par_sequence_and_postfix() -> None:
    (statement,) = program("m = a b + 2d & c\n").statements
    assert isinstance(statement, ast.Assign)
    assert isinstance(statement.expression, ast.Parallel)
    assert isinstance(statement.expression.left, ast.Sequence)
    assert isinstance(statement.expression.left.items[1], ast.Transpose)


def test_zero_length_is_e012() -> None:
    assert [e.split(": ")[1] for e in parse("m = C4:0\nm2 = D4:/0\n")[1]] == ["error[E012]"] * 2


@pytest.mark.parametrize(
    "text",
    [
        "m = " + "(" * 10_000 + "C4" + ")" * 10_000 + "\n",
        "m = C4" + " + 2d" * 2_000 + "\n",
        "m = a" + " & a" * 2_000 + "\n",
        "m = " + "f(" * 600 + "C4" + ")" * 600 + "\n",
    ],
)
def test_too_deep_input_is_e013_not_a_crash(text: str) -> None:
    errors = parse(text)[1]
    assert len(errors) == 1, errors[:3]
    assert "error[E013]" in errors[0]


def test_depth_limit_itself_is_accepted_and_formats() -> None:
    text = "m = C4" + " + 2d" * 499 + "\n"
    program(text)
    assert tree(text) is not None


def test_long_inputs_do_not_hit_the_recursion_limit() -> None:
    lines = "".join(f"m{i} = C4\n" for i in range(3_000))
    text = lines + "n = " + "C4 " * 3_000 + "\n"
    program(text)
    assert tree(text) is not None


WORDS = [
    "time", "key", "tempo", "unit", "track", "def", "Note", "Int", "major", "m1", "C4", "C",
    "2d", "3", "_", "=", "+", "-", "*", "&", ":", "/", "(", ")", "[", "]", ",", "|", "~", "\n",
]  # fmt: skip


@settings(max_examples=600, deadline=None)
@given(st.lists(st.sampled_from(WORDS), max_size=40), st.sampled_from([" ", ""]))
def test_any_token_sequence_parses_or_reports(words: list[str], gap: str) -> None:
    result, errors = parse(gap.join(words))
    assert result is not None or errors
