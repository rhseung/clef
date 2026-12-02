import argparse
import sys
from enum import IntEnum
from pathlib import Path
from types import TracebackType

from clef.common.span import SourceFile
from clef.diagnostics import DiagnosticBag
from clef.driver import Phase, build_pipeline


class ExitCode(IntEnum):
    """SPEC의 종료 코드

    Example:
        sys.exit(ExitCode.ERROR)
    """

    OK = 0
    # 잡히지 않은 예외를 report_crash가 출력한 뒤 Python이 1로 끝냄
    CRASH = 1
    # 잘못된 사용이나 읽을 수 없는 파일은 argparse가 직접 2로 끝냄
    ERROR = 2


def read_source(name: str) -> SourceFile:
    """파일 읽기. 못 읽으면 종료 코드 2

    Example:
        "examples/canon.clef" -> SourceFile
        "nofile" -> 종료 코드 2
    """
    try:
        return SourceFile(name, Path(name).read_text(encoding="utf-8", errors="replace"))
    except OSError as error:
        raise argparse.ArgumentTypeError(str(error)) from error


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """명령줄 인수 해석

    Example:
        ["--phase", "lex", "a.clef"] -> phase=Phase.LEXING, source=SourceFile
    """
    parser = argparse.ArgumentParser(prog="clef", allow_abbrev=False, color=False)
    parser.add_argument("--phase", type=Phase, choices=list(Phase), required=True)
    parser.add_argument("-O", dest="opt", choices=["0", "1"], default="1")
    parser.add_argument("source", type=read_source)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> ExitCode:
    """컴파일 실행 후 종료 코드 반환"""
    args = parse_args(argv)
    # 깊이 500의 AST를 재귀로 훑는 단계들이 기본 한도 1000에 걸리지 않게 한다
    sys.setrecursionlimit(10_000)
    pipeline = build_pipeline(optimize=args.opt == "1")
    diagnostics = DiagnosticBag()
    output = pipeline.run_until(args.source, args.phase, diagnostics)

    shown, hidden = diagnostics.capped()
    for diagnostic in shown:
        print(f"{args.source.name}:{diagnostic}", file=sys.stderr)

    if hidden:
        print("too many errors", file=sys.stderr)
    if output is None:
        return ExitCode.ERROR
    print(output, end="")
    return ExitCode.OK


def report_crash(
    kind: type[BaseException], error: BaseException, _trace: TracebackType | None
) -> None:
    """traceback 대신 한 줄만 출력

    Example:
        clef: internal compiler error: division by zero
    """
    print(f"clef: internal compiler error: {error}", file=sys.stderr)


if __name__ == "__main__":
    sys.excepthook = report_crash
    sys.exit(main())
