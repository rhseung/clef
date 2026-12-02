import subprocess
import sys
from pathlib import Path

import pytest

from clef.__main__ import ExitCode, main, report_crash

ROOT = Path(__file__).parents[2]
P = str(ROOT / "examples/program-p.clef")
EXAMPLES = ["examples/program-p.clef", "examples/canon.clef"]
PHASES = ["lex", "parse", "sema", "ir"]
CRASH = """
import runpy, sys
import clef.driver

def broken(*, optimize):
    raise ZeroDivisionError("division by zero")

clef.driver.build_pipeline = broken
sys.argv = ["clef", "--phase", "lex", "examples/canon.clef"]
runpy.run_module("clef", run_name="__main__")
"""


def run(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [ROOT / "run.sh", *args], capture_output=True, text=True, cwd=ROOT, check=False
    )


def write(tmp_path: Path, text: str) -> str:
    path = tmp_path / "t.clef"
    path.write_text(text, encoding="utf-8")
    return str(path)


def test_usage_and_unreadable_file_exit_with_2() -> None:
    for args in [
        ["examples/canon.clef"],
        ["--phase", "lex", "nofile"],
        ["--phase", "ast", "examples/canon.clef"],
        ["--phase", "lex", "--emit", "ast", "examples/canon.clef"],
        ["--pha", "lex", "examples/canon.clef"],
        ["--phase", "ir", "-O2", "examples/canon.clef"],
    ]:
        result = run(*args)
        assert result.returncode == 2, args
        assert result.stdout == "", args
        assert "Traceback" not in result.stderr, args


def test_run_sh_prints_the_result_and_nothing_else() -> None:
    result = run("--phase", "ir", "examples/program-p.clef")
    assert result.returncode == 0
    assert result.stderr == ""
    assert result.stdout.startswith("ppq 480 tempo 120 time 4/4 key C major\n")
    assert result.stdout.endswith("3360 0 67 480\n")


@pytest.mark.parametrize("optimization", [[], ["-O0"], ["-O1"]])
@pytest.mark.parametrize("phase", PHASES)
@pytest.mark.parametrize("example", EXAMPLES)
def test_every_phase_prints_the_examples(
    example: str,
    phase: str,
    optimization: list[str],
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main(["--phase", phase, *optimization, str(ROOT / example)]) is ExitCode.OK
    captured = capsys.readouterr()
    assert captured.out.strip()
    assert captured.out.endswith("\n")
    assert not captured.out.endswith("\n\n")
    assert captured.err == ""


def test_o_is_not_an_option(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exit_info:
        main(["--phase", "ir", "-o", "out.mid", P])
    assert exit_info.value.code == 2
    assert capsys.readouterr().out == ""


def test_errors_go_to_stderr_with_exit_code_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    name = write(tmp_path, "track pino = C4:4\ntrack piano = C4 + C4\n")
    assert main(["--phase", "ir", name]) is ExitCode.ERROR
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.splitlines() == [
        f"{name}:1:7: error[E104]: unknown instrument 'pino' (did you mean 'piano'?)",
        f"{name}:2:18: error[E201]: operator '+' is not defined for (Note, Note) "
        "(expected (Note + Interval) or (Phrase + Interval))",
    ]


def test_empty_file_and_arbitrary_bytes_are_errors_not_crashes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    empty = write(tmp_path, "")
    assert main(["--phase", "ir", empty]) is ExitCode.ERROR
    assert capsys.readouterr().err == (
        f"{empty}:1:1: error[E005]: this is not a valid program: the file is empty\n"
    )
    raw = tmp_path / "raw.clef"
    raw.write_bytes(b"track piano = C4:4 \xff\xfe\x00")
    assert main(["--phase", "ir", str(raw)]) is ExitCode.ERROR
    assert "error[E001]" in capsys.readouterr().err


def test_deep_nesting_is_an_error_not_a_crash(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    name = write(tmp_path, "track piano = " + "(" * 5000 + "C4:4" + ")" * 5000 + "\n")
    assert main(["--phase", "ir", name]) is ExitCode.ERROR
    assert "error[E013]" in capsys.readouterr().err


def test_warnings_go_to_stderr_and_do_not_stop_compilation(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    name = write(tmp_path, "m1 = C4:4\ntrack piano = E4:4\n")
    assert main(["--phase", "ir", name]) is ExitCode.OK
    captured = capsys.readouterr()
    assert captured.err == f"{name}:1:1: warning[W601]: 'm1' is defined but never used\n"
    assert captured.out.splitlines()[-1] == "0 0 64 1920"


def test_more_than_50_diagnostics_are_cut_with_too_many_errors(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    name = write(tmp_path, "m = ?\n" * 51)
    assert main(["--phase", "lex", name]) is ExitCode.ERROR
    lines = capsys.readouterr().err.splitlines()
    assert len(lines) == 51
    assert lines[49] == f"{name}:50:5: error[E001]: unexpected character '?'"
    assert lines[50] == "too many errors"


def test_exactly_50_diagnostics_are_all_printed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    name = write(tmp_path, "m = ?\n" * 50)
    assert main(["--phase", "lex", name]) is ExitCode.ERROR
    lines = capsys.readouterr().err.splitlines()
    assert len(lines) == 50
    assert "too many errors" not in lines


def test_o0_and_o1_print_the_same_ir(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    name = write(
        tmp_path,
        "def up(p: Phrase, i: Interval): Phrase = p + i\n"
        "m1 = C4 E4 G4 E4\n"
        "track piano = m1 up(up(m1, 2d), 3d) _ _ C4~ C4\n",
    )
    outputs: list[str] = []
    for level in ["-O0", "-O1"]:
        assert main(["--phase", "ir", level, name]) is ExitCode.OK
        captured = capsys.readouterr()
        assert captured.err == ""
        outputs.append(captured.out)
    assert outputs[0] == outputs[1]


def test_report_crash_prints_one_line(capsys: pytest.CaptureFixture[str]) -> None:
    error = ZeroDivisionError("division by zero")
    report_crash(ZeroDivisionError, error, None)
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == "clef: internal compiler error: division by zero\n"


def test_crash_prints_one_line_and_exits_with_1() -> None:
    result = subprocess.run(
        [sys.executable, "-c", CRASH], capture_output=True, text=True, cwd=ROOT, check=False
    )
    assert result.returncode == 1
    assert result.stdout == ""
    assert result.stderr == "clef: internal compiler error: division by zero\n"
