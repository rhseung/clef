from fractions import Fraction

from clef.common.span import Span
from clef.eval.hir import Event, NoteEvent, RestEvent
from clef.eval.ties import resolve_ties

Q = Fraction(1, 4)


def note(start: int, pitch: int, *, tie: bool = False, length: int = 1, col: int = 1) -> NoteEvent:
    return NoteEvent(start * Q, length * Q, pitch, tie, Span(1, col, col + 2))


def rest(start: int, length: int = 1) -> RestEvent:
    return RestEvent(start * Q, length * Q, Span(1, 1, 2))


def lines(events: list[Event]) -> list[str]:
    return [str(e) for e in events]


# SPEC 붙임줄 병합 예시
def test_tied_note_absorbs_the_next_note_of_the_same_pitch() -> None:
    events = [note(0, 60, tie=True), note(1, 60), note(2, 64, length=2)]
    merged, unmatched = resolve_ties(events)
    assert lines(merged) == ["note 0 1/2 60", "note 1/2 1/2 64"]
    assert not unmatched


def test_chain_is_followed_to_the_end() -> None:
    events = [note(0, 60, tie=True), note(1, 60, tie=True), note(2, 60, tie=True), note(3, 60)]
    merged, unmatched = resolve_ties(events)
    assert lines(merged) == ["note 0 1 60"]
    assert not unmatched


def test_events_without_ties_are_unchanged() -> None:
    events = [note(0, 60), rest(1), note(2, 60), note(3, 64)]
    merged, unmatched = resolve_ties(events)
    assert merged == events
    assert not unmatched


def test_different_pitch_does_not_match() -> None:
    events = [note(0, 60, tie=True), note(1, 62)]
    merged, unmatched = resolve_ties(events)
    assert lines(merged) == ["note 0 1/4 60 tie", "note 1/4 1/4 62"]
    assert lines(list(unmatched)) == ["note 0 1/4 60 tie"]


def test_same_pitch_at_another_time_does_not_match() -> None:
    events = [note(0, 60, tie=True), rest(1), note(2, 60)]
    assert len(resolve_ties(events)[1]) == 1
    assert len(resolve_ties([note(0, 60, tie=True)])[1]) == 1


def test_unmatched_chain_points_at_the_last_tied_note() -> None:
    events = [note(0, 60, tie=True, col=1), note(1, 60, tie=True, col=5), note(2, 62, col=9)]
    merged, unmatched = resolve_ties(events)
    assert lines(merged) == ["note 0 1/2 60 tie", "note 1/2 1/4 62"]
    assert [n.span.col for n in unmatched] == [5]


def test_one_note_among_parallel_notes_is_enough() -> None:
    events = [note(0, 60, tie=True), note(1, 64), note(1, 60), note(1, 67)]
    merged, unmatched = resolve_ties(events)
    assert lines(merged) == ["note 0 1/2 60", "note 1/4 1/4 64", "note 1/4 1/4 67"]
    assert not unmatched


def test_two_waiting_notes_share_one_next_note() -> None:
    events = [note(0, 60, tie=True), note(0, 60, tie=True), note(1, 60)]
    merged, unmatched = resolve_ties(events)
    assert lines(merged) == ["note 0 1/2 60", "note 0 1/2 60"]
    assert not unmatched


def test_input_is_ordered_by_start_first() -> None:
    events = [note(1, 60), rest(2), note(0, 60, tie=True)]
    merged, unmatched = resolve_ties(events)
    assert lines(merged) == ["note 0 1/2 60", "rest 1/2 1/4"]
    assert not unmatched
