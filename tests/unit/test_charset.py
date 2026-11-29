import pytest

from clef.automata.charset import MAX, CharSet, partition

of = CharSet.of
between = CharSet.range


def test_sorts_and_merges_adjacent_intervals() -> None:
    assert str(of("c", "a", "b")) == "[a-c]"
    assert str(of("a", "a")) == "[a]"
    assert str(between("a", "c") | between("d", "f")) == "[a-f]"
    assert str(between("a", "m") | between("c", "z")) == "[a-z]"
    assert str(of("z", "a")) == "[az]"


def test_rejects_non_character_and_reversed_range() -> None:
    with pytest.raises(TypeError):
        of("ab")
    with pytest.raises(ValueError, match="empty range"):
        between("z", "a")


def test_complement() -> None:
    newline = of("\n")
    assert (~newline).intervals == ((0, 9), (11, MAX))
    assert "\n" not in ~newline
    assert "가" in ~newline
    assert (~~newline) == newline
    assert not ~CharSet.any()
    assert ~CharSet() == CharSet.any()


def test_partition_of_overlapping_ranges() -> None:
    rest, *classes = partition([between("a", "z"), between("a", "m")])
    assert [str(c) for c in classes] == ["[a-m]", "[n-z]"]
    assert rest == ~between("a", "z")


def test_partition_joins_separate_intervals_with_the_same_signature() -> None:
    classes = [str(c) for c in partition([between("a", "z"), between("m", "n")])]
    assert "[a-lo-z]" in classes
    assert "[m-n]" in classes


def test_every_character_belongs_to_exactly_one_class() -> None:
    classes = partition([between("a", "z"), between("0", "9"), of("_", "\n")])
    for ch in ["\0", "\n", "0", "_", "a", "z", "가", chr(MAX)]:
        assert sum(ch in c for c in classes) == 1
