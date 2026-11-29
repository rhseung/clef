from clef.common.span import Span
from clef.diagnostics import MAX_DIAGNOSTICS, Code, DiagnosticBag, Severity


def test_one_line_format() -> None:
    bag = DiagnosticBag()
    bag.report(Code.E307, Span(1, 21, 22), "message", "use +2st instead")
    assert [str(d) for d in bag] == ["1:21: error[E307]: message (use +2st instead)"]


def test_severity_comes_from_the_code() -> None:
    assert Code.W601.severity is Severity.WARNING
    assert Code.E101.severity is Severity.ERROR
    bag = DiagnosticBag()
    bag.report(Code.W602, Span(1, 1, 1), "no track is defined")
    assert not bag.has_errors


def test_sorted_without_duplicates_and_capped() -> None:
    bag = DiagnosticBag()
    for line in [2, 1, 1]:
        bag.report(Code.E101, Span(line, 1, 2), "x")
    assert [d.span.line for d in bag] == [1, 2]
    for line in range(3, 60):
        bag.report(Code.E101, Span(line, 1, 2), "x")
    shown, hidden = bag.capped()
    assert (len(shown), hidden) == (MAX_DIAGNOSTICS, 59 - MAX_DIAGNOSTICS)


# SPEC의 정렬 기준은 (줄, 열, 코드)이다. end_col이 짧다고 앞에 오면 안 된다.
def test_same_position_is_ordered_by_code() -> None:
    bag = DiagnosticBag()
    bag.report(Code.W602, Span(1, 1, 1), "no track is defined")
    bag.report(Code.W601, Span(1, 1, 3), "'m1' is defined but never used")
    assert [d.code for d in bag] == [Code.W601, Code.W602]
