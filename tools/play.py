"""Clef program을 LIR까지 컴파일하고 Standard MIDI File로 써서 재생. 시연용"""

import argparse
import os
import sys
import tempfile
import time
from pathlib import Path

import mido

from clef.common.span import SourceFile
from clef.diagnostics import DiagnosticBag
from clef.driver import build_pipeline
from clef.eval.evaluator import TICKS_PER_QUARTER
from clef.lower import LirProgram, LirTrack
from clef.music.instruments import Instrument

VELOCITY = 80


def compile_lir(source: SourceFile) -> LirProgram:
    """--phase ir과 같은 pipeline을 끝까지 돌림. 오류가 있으면 첫 진단으로 ValueError

    Example:
        SourceFile("a.clef", "track piano = C4") -> event가 "0 0 60 480" 하나인 LirProgram
    """
    diagnostics = DiagnosticBag()
    current: object = source
    for step in build_pipeline(optimize=True).steps:
        current = step.run(current, diagnostics)
        if diagnostics.has_errors:
            raise ValueError(str(next(iter(diagnostics))))
    assert isinstance(current, LirProgram)
    return current


def _midi_track(track: LirTrack) -> mido.MidiTrack:
    """Program Change 하나와 event마다 Note On, Note Off"""
    instrument = Instrument.find(track.instrument)
    assert instrument is not None
    # 같은 tick에서는 Note Off가 먼저 오도록 (tick, on인지) 순으로 정렬
    changes = sorted(
        change
        for event in track.events
        for change in (
            (event.tick, True, event.pitch),
            (event.tick + event.duration, False, event.pitch),
        )
    )
    out = mido.MidiTrack()
    out.append(mido.Message("program_change", channel=track.channel, program=instrument.program))
    now = 0
    for tick, on, pitch in changes:
        kind = "note_on" if on else "note_off"
        out.append(
            mido.Message(
                kind, channel=track.channel, note=pitch, velocity=VELOCITY, time=tick - now
            )
        )
        now = tick
    return out


def to_midi(lir: LirProgram) -> mido.MidiFile:
    """SPEC의 "MIDI 대응" 표대로 LIR에서 SMF. 첫 track은 tempo와 박자표

    Example:
        tempo 120 -> Set Tempo 500000, "0 0 60 480" -> tick 0에 Note On, 480에 Note Off
    """
    header = lir.header
    meta = mido.MidiTrack()
    meta.append(mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(header.tempo)))
    meta.append(
        mido.MetaMessage(
            "time_signature",
            numerator=header.time_numerator,
            denominator=header.time_denominator,
        )
    )
    file = mido.MidiFile(ticks_per_beat=TICKS_PER_QUARTER)
    file.tracks.extend([meta, *map(_midi_track, lir.tracks)])
    return file


def play(path: Path, seconds: float) -> None:
    """seconds 동안 재생"""
    os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
    # 소리 장치가 없는 곳에서도 -o는 되도록 여기서 import
    import pygame

    pygame.mixer.init()
    pygame.mixer.music.load(path)
    pygame.mixer.music.play()
    # macOS의 synth는 곡이 끝나도 한참 busy라서 get_busy를 기다리지 않고 곡 길이만큼만 기다림.
    # 1초는 마지막 음의 여운
    time.sleep(seconds + 1)
    pygame.mixer.music.stop()


def main() -> int:
    """-o가 있으면 그 파일로 쓰기만 하고, 없으면 임시 파일로 써서 재생. 파일이 틀리면 2"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    parser.add_argument("-o", dest="output", type=Path, help="재생하지 않고 .mid 파일로 저장")
    args = parser.parse_args()

    try:
        source = SourceFile(str(args.file), args.file.read_text(encoding="utf-8"))
        midi = to_midi(compile_lir(source))
    except (OSError, ValueError) as error:
        print(f"{args.file}: error: {error}", file=sys.stderr)
        return 2

    output = args.output or Path(tempfile.gettempdir()) / f"{args.file.stem}.mid"
    midi.save(output)
    print(output)
    if args.output is None:
        play(output, midi.length)
    return 0


if __name__ == "__main__":
    sys.exit(main())
