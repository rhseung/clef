import pytest

from clef.music.instruments import Instrument, channel_for
from clef.music.pitch import Accidental, Key, Letter, Mode, midi_of, pitch_class, pitch_name

C_MAJOR = Key(Letter.C, Accidental.NATURAL, Mode.MAJOR)
G_MAJOR = Key(Letter.G, Accidental.NATURAL, Mode.MAJOR)
A_MINOR = Key(Letter.A, Accidental.NATURAL, Mode.MINOR)


def test_pitch_class_wraps_into_one_octave() -> None:
    assert pitch_class(Letter.C) == 0
    assert pitch_class(Letter.F, Accidental.SHARP) == 6
    assert pitch_class(Letter.C, Accidental.FLAT) == 11
    assert pitch_class(Letter.B, Accidental.SHARP) == 0


def test_midi_and_name() -> None:
    assert midi_of(Letter.C, Accidental.NATURAL, 4) == 60
    assert midi_of(Letter.C, Accidental.SHARP, 4) == 61
    assert midi_of(Letter.A, Accidental.NATURAL, 0) == 21
    assert midi_of(Letter.C, Accidental.FLAT, 4) == 59
    assert [pitch_name(n) for n in (60, 61, 21, 108)] == ["C4", "C#4", "A0", "C8"]


@pytest.mark.parametrize(
    ("key", "pitch", "steps", "expected"),
    [
        (C_MAJOR, 60, 2, 64),
        (C_MAJOR, 62, 2, 65),
        (A_MINOR, 69, 2, 72),
        (G_MAJOR, 71, 2, 74),
        (C_MAJOR, 60, -1, 59),
        (C_MAJOR, 60, 7, 72),
        (C_MAJOR, 60, -7, 48),
        (C_MAJOR, 61, 2, None),
    ],
)
def test_diatonic_shift(key: Key, pitch: int, steps: int, expected: int | None) -> None:
    assert key.shift(pitch, steps) == expected


def test_key_name() -> None:
    assert str(C_MAJOR) == "C major"
    assert str(Key(Letter.F, Accidental.SHARP, Mode.MINOR)) == "F# minor"


def test_instruments() -> None:
    assert Instrument.find("piano") is Instrument.PIANO
    assert Instrument.find("pino") is None
    assert 60 in Instrument.FLUTE
    assert 59 not in Instrument.FLUTE
    assert [channel_for(i) for i in (0, 8, 9, 14, 15)] == [0, 8, 10, 15, None]
