import re
import subprocess
from pathlib import Path

import pytest

from clef.diagnostics import Code, Severity

ROOT = Path(__file__).parents[2]
DOC = (ROOT / "docs" / "errors.md").read_text(encoding="utf-8")
ROW = re.compile(r"^\| ([EW]\d{3}) +\| (\w+) +\| (.*?) +\| (.*?) *\|$", re.M)
ROWS = ROW.findall(DOC)
EXAMPLES = [(code, link) for code, _, _, link in ROWS if link]


def test_document_lists_every_code_with_its_meaning() -> None:
    listed = [(code, severity, meaning) for code, severity, meaning, _ in ROWS]
    assert listed == [(code.name, str(code.severity), code.value) for code in Code]


def test_every_example_file_is_linked() -> None:
    files = {path.stem for path in (ROOT / "tests" / "golden" / "errors").glob("*.clef")}
    assert files == {code for code, _ in EXAMPLES}


@pytest.mark.parametrize(("code", "link"), EXAMPLES)
def test_example_produces_its_code(code: str, link: str) -> None:
    target = re.search(r"\((.*?)\)", link)
    assert target is not None
    example = (ROOT / "docs" / target.group(1)).resolve()
    result = subprocess.run(
        [ROOT / "run.sh", "--phase", "ir", example],
        capture_output=True,
        text=True,
        cwd=ROOT,
        check=False,
    )
    severity = Code[code].severity
    assert (result.returncode, result.stdout == "") == (
        (2, True) if severity is Severity.ERROR else (0, False)
    ), result.stderr
    assert re.findall(r": (\w+)\[(\w+)\]", result.stderr) == [(str(severity), code)]
