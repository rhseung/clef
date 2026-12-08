import subprocess
import sys
from pathlib import Path

import mido

ROOT = Path(__file__).parents[2]


def save(source: Path, output: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, ROOT / "tools" / "play.py", source, "-o", output],
        capture_output=True,
        text=True,
        cwd=ROOT,
        check=False,
    )


def test_midi_follows_the_spec_mapping(tmp_path: Path) -> None:
    source = tmp_path / "a.clef"
    source.write_text("tempo 90\ntime 3/4\ntrack flute = C5 C5 D5\n", encoding="utf-8")
    output = tmp_path / "a.mid"

    result = save(source, output)
    assert result.returncode == 0, result.stderr

    midi = mido.MidiFile(output)
    assert midi.ticks_per_beat == 480
    meta, track = midi.tracks
    assert (meta[0].type, meta[0].tempo) == ("set_tempo", 666667)
    assert (meta[1].numerator, meta[1].denominator) == (3, 4)
    assert (track[0].type, track[0].program, track[0].channel) == ("program_change", 73, 0)
    # 같은 tick에서는 앞 음의 Note Off가 다음 음의 Note On보다 먼저
    assert [(m.type, m.note, m.velocity, m.time) for m in track[1:] if not m.is_meta] == [
        ("note_on", 72, 80, 0),
        ("note_off", 72, 80, 480),
        ("note_on", 72, 80, 0),
        ("note_off", 72, 80, 480),
        ("note_on", 74, 80, 0),
        ("note_off", 74, 80, 480),
    ]


def test_every_example_becomes_a_midi_file(tmp_path: Path) -> None:
    for source in sorted((ROOT / "examples").glob("*.clef")):
        output = tmp_path / f"{source.stem}.mid"
        result = save(source, output)
        assert result.returncode == 0, result.stderr
        assert mido.MidiFile(output).length > 0


def test_a_program_with_errors_exits_with_2(tmp_path: Path) -> None:
    result = save(ROOT / "examples" / "demo" / "ir" / "error.clef", tmp_path / "e.mid")
    assert result.returncode == 2
    assert "error" in result.stderr
    assert not (tmp_path / "e.mid").exists()
