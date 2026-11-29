from dataclasses import dataclass
from enum import StrEnum


class Letter(StrEnum):
    """음이름"""

    C = "C"
    D = "D"
    E = "E"
    F = "F"
    G = "G"
    A = "A"
    B = "B"


class Accidental(StrEnum):
    """임시표

    Example:
        C, C#, Cb
    """

    NATURAL = ""
    SHARP = "#"
    FLAT = "b"


class Mode(StrEnum):
    """장조나 단조"""

    MAJOR = "major"
    MINOR = "minor"


# C에서 반음 몇 개 위인지. E-F, B-C 사이만 1
LETTER_SEMITONE = {
    Letter.C: 0,
    Letter.D: 2,
    Letter.E: 4,
    Letter.F: 5,
    Letter.G: 7,
    Letter.A: 9,
    Letter.B: 11,
}
ACCIDENTAL_SEMITONE = {Accidental.NATURAL: 0, Accidental.SHARP: 1, Accidental.FLAT: -1}
SHARP_NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")
# 으뜸음에서 반음 몇 개 위인지. 단조는 자연 단음계만
SCALES = {Mode.MAJOR: (0, 2, 4, 5, 7, 9, 11), Mode.MINOR: (0, 2, 3, 5, 7, 8, 10)}


def _semitone(letter: Letter, accidental: Accidental) -> int:
    """C에서 반음 몇 개 위인지

    Example:
        C# -> 1, Cb -> -1
    """
    return LETTER_SEMITONE[letter] + ACCIDENTAL_SEMITONE[accidental]


def pitch_class(letter: Letter, accidental: Accidental = Accidental.NATURAL) -> int:
    """0~11. 옥타브 무시한 건반 위치

    >>> pitch_class(Letter.C, Accidental.FLAT)
    11
    """
    return _semitone(letter, accidental) % 12


def midi_of(letter: Letter, accidental: Accidental, octave: int) -> int:
    """C4 = 60. Cb0, B#9는 0~127 밖이라 호출 쪽에서 검사

    >>> midi_of(Letter.C, Accidental.NATURAL, 4)
    60
    """
    return 12 * (octave + 1) + _semitone(letter, accidental)


def pitch_name(midi: int) -> str:
    """진단 메시지용이라 항상 #으로

    >>> pitch_name(61)
    'C#4'
    """
    return f"{SHARP_NAMES[midi % 12]}{midi // 12 - 1}"


@dataclass(frozen=True, slots=True)
class Key:
    """조성

    Example:
        `key A minor`
    """

    letter: Letter
    accidental: Accidental
    mode: Mode

    @property
    def tonic(self) -> int:
        """으뜸음의 pitch class

        Example:
            A minor -> 9
        """
        return pitch_class(self.letter, self.accidental)

    @property
    def scale(self) -> tuple[int, ...]:
        """으뜸음 기준 음계

        Example:
            major -> (0, 2, 4, 5, 7, 9, 11)
        """
        return SCALES[self.mode]

    def shift(self, pitch: int, steps: int) -> int | None:
        """음계 밖의 음이면 None(E307)

        >>> Key(Letter.C, Accidental.NATURAL, Mode.MAJOR).shift(60, 2)
        64
        """
        offset = (pitch - self.tonic) % 12
        if offset not in self.scale:
            return None
        octaves, degree = divmod(self.scale.index(offset) + steps, len(self.scale))
        return pitch - offset + 12 * octaves + self.scale[degree]

    def __str__(self) -> str:
        """E307 메시지용

        >>> str(Key(Letter.F, Accidental.SHARP, Mode.MINOR))
        'F# minor'
        """
        return f"{self.letter}{self.accidental} {self.mode}"
