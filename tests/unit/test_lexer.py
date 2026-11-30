import subprocess
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from clef.common.span import SourceFile
from clef.diagnostics import Code, DiagnosticBag
from clef.format.lex import format_tokens
from clef.lexer.lexer import MAX_INT, lex
from clef.lexer.token import Eof, Token

ROOT = Path(__file__).parents[2]
EMPTY = "t.clef:1:1: error[E005]: this is not a valid program: the file is empty"


def run_lexer(text: str) -> tuple[list[Token], list[str]]:
    bag = DiagnosticBag()
    tokens = lex(SourceFile("t.clef", text), bag)
    return tokens, [f"t.clef:{d}" for d in bag]


def kinds(text: str) -> list[str]:
    tokens, errors = run_lexer(text)
    assert not errors, errors
    return [t.kind for t in tokens]


# SPEC 1단계 예시
@pytest.mark.parametrize(
    ("source", "expected"),
    [
        (
            "m1 = C#4 c4 E4:2~ |",
            "1:1 IDENT m1|1:4 EQ =|1:6 NOTE C#4|1:10 IDENT c4|1:13 NOTE E4|1:15 COLON :|"
            "1:16 INT 2|1:17 TIE ~|1:19 BAR PIPE|1:20 NEWLINE \\n",
        ),
        ("time 4/4", "1:1 KW_TIME time|1:6 INT 4|1:7 SLASH /|1:8 INT 4|1:9 NEWLINE \\n"),
        ("m1+2d", "1:1 IDENT m1|1:3 PLUS +|1:4 INTERVAL 2d|1:6 NEWLINE \\n"),
        (
            "key C minor",
            "1:1 KW_KEY key|1:5 PITCHCLASS C|1:7 KW_MINOR minor|1:12 NEWLINE \\n",
        ),
    ],
)
def test_spec_token_output(source: str, expected: str) -> None:
    tokens, errors = run_lexer(source)
    assert not errors
    lines = expected.replace("BAR PIPE", "BAR |").split("|1:")
    assert format_tokens(tokens) == "\n1:".join(lines) + "\n"


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        (
            "m1 = C10",
            "t.clef:1:6: error[E002]: invalid note 'C10': the octave must be a single digit",
        ),
        (
            "m1 = 2x",
            "t.clef:1:6: error[E003]: invalid interval '2x': use d (scale steps) or st (semitones)",
        ),
        ("m1 = ?", "t.clef:1:6: error[E001]: unexpected character '?'"),
        ("m1 = \0", "t.clef:1:6: error[E001]: unexpected character 'U+0000'"),
        ("m1 = Hello", "t.clef:1:6: error[E001]: unexpected word 'Hello'"),
        ("", EMPTY),
        ("  // only\n\n", EMPTY),
    ],
)
def test_spec_errors(source: str, expected: str) -> None:
    assert run_lexer(source)[1] == [expected]


def test_lexing_continues_after_errors_without_e005() -> None:
    errors = run_lexer("?\n$")[1]
    assert [e.split(": ")[0] for e in errors] == ["t.clef:1:1", "t.clef:2:1"]


@pytest.mark.parametrize(
    "source",
    [str(MAX_INT + 1), "9" * 5000, "9" * 20 + "d", "9" * 5000 + "st", "tempo " + "1" * 100],
)
def test_integer_too_large_is_e004_not_a_crash(source: str) -> None:
    bag = DiagnosticBag()
    lex(SourceFile("t.clef", source), bag)
    assert [d.code for d in bag] == [Code.E004]
    assert all(len(str(d)) < 120 for d in bag)


@pytest.mark.parametrize("source", [str(MAX_INT), "0" * 5000 + "7", "0" * 40 + "2d"])
def test_integer_within_limit(source: str) -> None:
    assert not run_lexer(source)[1]


def test_newlines_are_merged_and_leading_ones_dropped() -> None:
    assert kinds("\n\n// c\nC4\n\n\nD4\n\n") == ["NOTE", "NEWLINE", "NOTE", "NEWLINE", "EOF"]


def test_no_newline_inside_brackets() -> None:
    assert kinds("(C4\nD4)\n[E4\n]:1") == [
        *["LPAREN", "NOTE", "NOTE", "RPAREN", "NEWLINE"],
        *["LBRACKET", "NOTE", "RBRACKET", "COLON", "INT", "NEWLINE", "EOF"],
    ]


# 짝 없는 닫는 괄호가 깊이를 음수로 만들면 뒤의 줄바꿈 처리가 틀어진다.
def test_stray_closing_bracket_keeps_depth_at_zero() -> None:
    assert kinds(")\n(\nC4") == ["RPAREN", "NEWLINE", "LPAREN", "NOTE", "NEWLINE", "EOF"]


def test_space_before() -> None:
    tokens, _ = run_lexer("f(a) g (b)//x\n(c)")
    assert [t.space_before for t in tokens if t.kind == "LPAREN"] == [False, True, False]


def test_cr_is_read_as_space() -> None:
    assert kinds("C4\r\nD4\r\n") == kinds("C4\nD4\n")


# SPEC 어휘 규칙 13: 맨 앞의 BOM은 버린다.
def test_leading_bom_is_ignored() -> None:
    assert kinds("\ufeffC4") == ["NOTE", "NEWLINE", "EOF"]


@given(st.text())
def test_never_raises_and_ends_with_eof(text: str) -> None:
    tokens, _ = run_lexer(text)
    assert isinstance(tokens[-1], Eof)


def run_cli(path: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [ROOT / "run.sh", "--phase", "lex", path], capture_output=True, text=True, check=False
    )


@pytest.mark.parametrize("name", ["canon.clef", "program-p.clef"])
def test_cli_examples(name: str) -> None:
    result = run_cli(ROOT / "examples" / name)
    assert (result.returncode, result.stderr) == (0, "")
    assert result.stdout.endswith("NEWLINE \\n\n")


@pytest.mark.parametrize("data", [b"", b"\xff\xfe\x00\x81garbage", b"9" * 6000])
def test_cli_bad_files_exit_with_2(tmp_path: Path, data: bytes) -> None:
    path = tmp_path / "bad.src"
    path.write_bytes(data)
    result = run_cli(path)
    assert result.returncode == 2
    assert result.stdout == ""
    assert "Traceback" not in result.stderr
    assert "internal compiler error" not in result.stderr


# 파일을 읽을 때 CRLF가 LF로 바뀌므로 위치까지 같아야 한다.
def test_cli_crlf_file_equals_lf_file(tmp_path: Path) -> None:
    lf, crlf = tmp_path / "lf.src", tmp_path / "crlf.src"
    lf.write_bytes(b"C4\nD4\n")
    crlf.write_bytes(b"C4\r\nD4\r\n")
    assert run_cli(lf).stdout == run_cli(crlf).stdout
