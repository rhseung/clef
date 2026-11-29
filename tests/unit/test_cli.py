import subprocess
from pathlib import Path

ROOT = Path(__file__).parents[2]


def run(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [ROOT / "run.sh", *args], capture_output=True, text=True, cwd=ROOT, check=False
    )


def test_usage_and_unreadable_file_exit_with_2() -> None:
    for args in [
        ["examples/canon.clef"],
        ["--phase", "lex", "nofile"],
        ["--phase", "ast", "examples/canon.clef"],
        ["--phase", "lex", "--emit", "ast", "examples/canon.clef"],
    ]:
        assert run(*args).returncode == 2, args


def test_crash_prints_one_line_and_exits_with_1() -> None:
    result = run("--phase", "parse", "examples/canon.clef")
    assert result.returncode == 1
    assert result.stdout == ""
    assert result.stderr.startswith("clef: internal compiler error:")
    assert len(result.stderr.splitlines()) == 1
