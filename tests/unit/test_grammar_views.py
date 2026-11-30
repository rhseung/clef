import subprocess
from pathlib import Path

import pytest

from clef.grammar.reader import parse_grammar

ROOT = Path(__file__).parents[2]
GRAMMARS = ROOT / "examples" / "grammars"


def run(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [ROOT / "run.sh", *args], capture_output=True, text=True, cwd=ROOT, check=False
    )


def test_parse_grammar_numbers_productions_and_allows_epsilon() -> None:
    grammar = parse_grammar("S -> A b\n\nA -> a\nA ->\nA -> ε")
    printed = [str(p) for p in grammar.productions]
    assert printed == ["S' -> S", "S -> A b", "A -> a", "A -> ε", "A -> ε"]


@pytest.mark.parametrize("text", ["", "E E", "E F -> a", "-> a"])
def test_parse_grammar_rejects_bad_input(text: str) -> None:
    with pytest.raises(ValueError, match=r"line 1|no production"):
        parse_grammar(text)


@pytest.mark.parametrize(
    ("emit", "expected"),
    [("states", "state 0"), ("table", "ACTION"), ("automaton", "flowchart LR")],
)
def test_emit_shows_the_grammar_file(emit: str, expected: str) -> None:
    result = run("--emit", emit, str(GRAMMARS / "expr.txt"))
    assert result.returncode == 0, result.stderr
    assert expected in result.stdout


@pytest.mark.parametrize(
    ("name", "conflicts"), [("expr", 0), ("ambiguous", 4), ("else", 1), ("reduce", 1)]
)
def test_example_grammars_have_the_expected_conflicts(name: str, conflicts: int) -> None:
    result = run("--emit", "table", str(GRAMMARS / f"{name}.txt"))
    lines = result.stdout.splitlines()
    found = [line for line in lines if line.startswith("state ") and ": " in line]
    assert len(found) == conflicts


def test_bad_grammar_file_exits_with_2_and_one_line() -> None:
    result = run("--emit", "table", "examples/canon.clef")
    assert result.returncode == 2
    assert result.stdout == ""
    assert len(result.stderr.splitlines()) == 1
