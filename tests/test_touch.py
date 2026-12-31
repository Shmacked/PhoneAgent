"""Finger-contact commands. No phone required."""
import ast
from pathlib import Path

import phone_remote.mouse as M

BT_MOUSE = Path(__file__).resolve().parents[1] / "mouse" / "bt_mouse.py"


def _hid_descriptor() -> str:
    tree = ast.parse(BT_MOUSE.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == "HID_DESCRIPTOR":
                    return ast.literal_eval(node.value)
    raise AssertionError("HID_DESCRIPTOR missing")


def _encode_touch(contacts):
    report = bytearray(13)
    for i, (cid, x, y, tip) in enumerate(contacts[:2]):
        o = i * 6
        report[o] = 1 if tip else 0
        report[o + 1] = cid
        report[o + 2] = x & 0xFF
        report[o + 3] = (x >> 8) & 0xFF
        report[o + 4] = y & 0xFF
        report[o + 5] = (y >> 8) & 0xFF
    report[12] = len(contacts[:2])
    return bytes(report)


def test_descriptor_keeps_keyboard_mouse_and_adds_touch_screen():
    raw = bytes.fromhex(_hid_descriptor())
    assert raw.startswith(bytes.fromhex("05010906a1018501"))
    assert bytes.fromhex("05010902a1018502") in raw
    assert bytes.fromhex("050d0904a1018503") in raw


def test_touch_report_keeps_last_position_on_lift():
    report = _encode_touch([(0, 1600, 4270, False)])
    assert report[0] == 0
    assert report[1] == 0
    assert report[2] | (report[3] << 8) == 1600
    assert report[4] | (report[5] << 8) == 4270
    assert report[12] == 1
    empty = _encode_touch([])
    assert empty[12] == 0


def _touch_mouse(tmp_path, monkeypatch):
    monkeypatch.setattr(M, "POINTER_FILE", tmp_path / "pointer.json")
    m = M.PhoneMouse()
    sent = []

    def fake(line, timeout=30, forget_on_drop=False):
        sent.append(line)
        if line == "caps":
            return "touch"
        if line == "status":
            return "connected"
        return "ok"

    m.cmd = fake
    m.sent = sent
    return m


def test_touch_tap_does_not_need_pointer_calibration(tmp_path, monkeypatch):
    m = _touch_mouse(tmp_path, monkeypatch)
    m.cal = M.Calibration()
    m.tap(0.16, 0.427, hold=0.01)
    assert m.problem() is None
    assert "touch 1600 4270 1" in m.sent
    assert "lift" in m.sent
    assert "down" not in m.sent
    assert "home" not in m.sent


def test_touch_hold_keeps_resending_the_contact(tmp_path, monkeypatch):
    m = _touch_mouse(tmp_path, monkeypatch)
    m.tap(0.16, 0.427, hold=0.2)
    downs = [line for line in m.sent if line == "touch 1600 4270 1"]
    assert len(downs) >= 2
    assert m.sent[-1] == "lift"


def test_touch_drag_moves_the_contact_and_lifts(tmp_path, monkeypatch):
    m = _touch_mouse(tmp_path, monkeypatch)
    m.drag(0.16, 0.427, 0.42, 0.427, secs=0.12)
    downs = [line for line in m.sent if line.startswith("touch ") and line.endswith(" 1")]
    assert downs[0] == "touch 1600 4270 1"
    assert downs[-1] == "touch 4200 4270 1"
    assert m.sent[-1] == "lift"
    assert m.last == (0.42, 0.427)


def test_touch_scroll_does_nothing(tmp_path, monkeypatch):
    m = _touch_mouse(tmp_path, monkeypatch)
    m.cal = M.Calibration(ax=0.002, bx=0.04, ay=0.001, by=0.02)
    m.mouse_at = (0.20, 0.20)
    m.aim_mark(0.20, 0.20)
    before = list(m.sent)
    m.scroll(-1, 0.40, 0.60)
    m.wheel(-3, 0.40, 0.60)
    assert m.sent == before
    assert m.mark == (0.20, 0.20)
    assert m.mouse_at == (0.20, 0.20)


def test_touch_hover_moves_the_ring_and_leaves_the_mouse_hidden(tmp_path, monkeypatch):
    m = _touch_mouse(tmp_path, monkeypatch)
    m.cal = M.Calibration(ax=0.002, bx=0.04, ay=0.001, by=0.02)
    m.mouse_at = (0.20, 0.20)
    m.aim_mark(0.40, 0.50)
    assert not any(line.startswith("move ") or line == "home" for line in m.sent)
    assert m.mouse_at == (0.20, 0.20)
    assert m.mark == (0.40, 0.50)


def test_long_pointer_move_walks_in_short_steps(tmp_path, monkeypatch):
    m = _touch_mouse(tmp_path, monkeypatch)
    m.cal = M.Calibration(ax=0.002, bx=0.04, ay=0.001, by=0.02)
    m.mouse_at = (0.10, 0.10)
    m.point_pointer(0.50, 0.50)
    moves = [line for line in m.sent if line.startswith("move ")]
    assert len(moves) > 1
    assert m.mouse_at == (0.50, 0.50)


def test_pause_does_not_shake_the_mouse_off_the_crosshair(tmp_path, monkeypatch):
    m = _touch_mouse(tmp_path, monkeypatch)
    m.cal = M.Calibration(ax=0.002, bx=0.04, ay=0.001, by=0.02)
    m.mouse_at = (0.40, 0.50)
    m.follow_crosshair(0.40, 0.50)
    sent = list(m.sent)

    def boom(*_args, **_kwargs):
        raise AssertionError("pause should not search for the pointer")

    m.look_pointer = boom
    m.settle_crosshair(0.40, 0.50)
    assert m.sent == sent
    assert m.mouse_at == (0.40, 0.50)
    assert m.mark == (0.40, 0.50)


