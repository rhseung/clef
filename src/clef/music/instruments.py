from enum import Enum


class Instrument(Enum):
    """악기표

    Example:
        Instrument.PIANO -> program 0, 음역 21~108
    """

    # general midi 프로그램 번호, 연주 가능한 midi 음 범위(닫힌 구간)
    PIANO = (0, 21, 108)
    GUITAR = (24, 40, 88)
    BASS = (32, 28, 67)
    CELLO = (42, 36, 84)
    VIOLIN = (40, 55, 100)
    FLUTE = (73, 60, 96)

    def __init__(self, program: int, low: int, high: int) -> None:
        """GM 번호와 음역"""
        self.program = program
        self.low = low
        self.high = high

    @classmethod
    def find(cls, name: str) -> Instrument | None:
        """이름으로 찾고 없으면 None

        >>> Instrument.find("flute") is Instrument.FLUTE
        True
        """
        return next((i for i in cls if i.name.lower() == name), None)

    def __contains__(self, midi: int) -> bool:
        """음역 안인지

        >>> 60 in Instrument.FLUTE
        True
        """
        return self.low <= midi <= self.high


def channel_for(track_index: int) -> int | None:
    """채널 9는 타악기라 건너뜀, 15개를 넘으면 None

    >>> channel_for(9)
    10
    """
    channel = track_index if track_index < 9 else track_index + 1
    return channel if channel <= 15 else None
