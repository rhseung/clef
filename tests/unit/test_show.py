import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[2]


def show(view: str, file: Path | str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, ROOT / "tools" / "show.py", view, file],
        capture_output=True,
        text=True,
        cwd=ROOT,
        check=False,
    )


@pytest.mark.parametrize(
    ("view", "expected"),
    [("states", "state 0"), ("table", "ACTION"), ("automaton", "flowchart LR")],
)
def test_show_prints_the_view(view: str, expected: str) -> None:
    result = show(view, "examples/grammars/expr.txt")
    assert result.returncode == 0, result.stderr
    assert expected in result.stdout


@pytest.mark.parametrize(
    ("name", "conflicts"), [("expr", 0), ("ambiguous", 4), ("else", 1), ("reduce", 1)]
)
def test_example_grammars_have_the_expected_conflicts(name: str, conflicts: int) -> None:
    lines = show("table", f"examples/grammars/{name}.txt").stdout.splitlines()
    found = [line for line in lines if line.startswith("state ") and ": " in line]
    assert len(found) == conflicts


def test_epsilon_can_be_written_empty_or_as_the_symbol(tmp_path: Path) -> None:
    file = tmp_path / "g.txt"
    file.write_text("S -> A b\n\nA ->\nA -> ε\n", encoding="utf-8")
    assert show("states", file).stdout.count("A -> ε") == 2


@pytest.mark.parametrize(
    ("text", "message"),
    [("", "no production"), ("E E", "line 1"), ("E F -> a", "line 1"), ("E -> a\nE E", "line 2")],
)
def test_bad_grammar_exits_with_2(tmp_path: Path, text: str, message: str) -> None:
    file = tmp_path / "g.txt"
    file.write_text(text, encoding="utf-8")
    result = show("table", file)
    assert result.returncode == 2
    assert result.stdout == ""
    assert message in result.stderr
    assert len(result.stderr.splitlines()) == 1


def test_missing_file_exits_with_2() -> None:
    assert show("table", "nofile").returncode == 2
