import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[2]
DEMO = ROOT / "examples" / "demo"
PHASES = ["lex", "parse", "sema", "ir"]
EXPECTED_ERRORS = {
    "lex": ["E001", "E002", "E003"],
    "parse": ["E010", "E010", "E011"],
    "sema": ["E104", "E101", "E201", "E203"],
    "ir": ["E301", "E303", "E304"],
}


def run(phase: str, name: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [ROOT / "run.sh", "--phase", phase, DEMO / phase / f"{name}.clef"],
        capture_output=True,
        text=True,
        cwd=ROOT,
        check=False,
    )


def test_every_phase_has_three_demo_files() -> None:
    found = sorted(str(path.relative_to(DEMO)) for path in DEMO.rglob("*.clef"))
    assert found == sorted(
        f"{phase}/{name}.clef" for phase in PHASES for name in ("easy", "medium", "error")
    )


@pytest.mark.parametrize("name", ["easy", "medium"])
@pytest.mark.parametrize("phase", PHASES)
def test_valid_demo_prints_only_the_result(phase: str, name: str) -> None:
    result = run(phase, name)
    assert result.returncode == 0, result.stderr
    assert result.stderr == ""
    assert result.stdout.endswith("\n")


@pytest.mark.parametrize("phase", PHASES)
def test_error_demo_reports_every_error_and_exits_with_2(phase: str) -> None:
    result = run(phase, "error")
    assert result.returncode == 2
    assert result.stdout == ""
    assert re.findall(r"error\[(\w+)\]", result.stderr) == EXPECTED_ERRORS[phase]
