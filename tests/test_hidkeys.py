"""US keyboard strokes. No Bluetooth."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "mouse"))
from hidkeys import named_stroke, strokes_for


def test_letters_and_shift():
    assert strokes_for("aA") == [(0, 0x04), (0x02, 0x04)]


def test_unknown_character_is_rejected():
    try:
        strokes_for("é")
    except ValueError as e:
        assert "é" in str(e)
    else:
        raise AssertionError("unknown character was accepted")


def test_named_enter():
    assert named_stroke("enter") == (0, 0x28)


def test_command_h_is_the_home_screen_chord():
    assert named_stroke("command-h") == (0x08, 0x0B)
    assert named_stroke("cmd+h") == (0x08, 0x0B)
    assert named_stroke("home") == (0x08, 0x0B)
    assert named_stroke("leave") == (0x08, 0x0B)


def test_shortcuts_and_modifier_chords():
    assert named_stroke("spotlight") == (0x08, 0x2C)
    assert named_stroke("command-space") == (0x08, 0x2C)
    assert named_stroke("copy") == (0x08, 0x06)
    assert named_stroke("paste") == (0x08, 0x19)
    assert named_stroke("redo") == (0x08 | 0x02, 0x1D)
    assert named_stroke("command-shift-z") == (0x08 | 0x02, 0x1D)
    assert named_stroke("screenshot") == (0x08 | 0x02, 0x20)
    assert named_stroke("option-left") == (0x04, 0x50)
    assert named_stroke("minus") == (0, 0x2D)
    assert named_stroke("plus") == (0x02, 0x2E)
    assert named_stroke("option-command-minus") == (0x04 | 0x08, 0x2D)
    assert named_stroke("option-command-plus") == (0x04 | 0x08 | 0x02, 0x2E)
