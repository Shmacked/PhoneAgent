"""Pointer finding and calibration math. No phone required."""
import math

import cv2
import numpy as np

from phone_remote.mouse import Calibration, PhoneMouse
from phone_remote.pointer import find_pointer, follow_pointer, mark_pointer, pointer_mark, pointer_moves, ring_color


def _pointer(img, x, y):
    """Like the iOS AssistiveTouch pointer: a see-through dark disc."""
    out = img.copy()
    mask = np.zeros(img.shape[:2], np.uint8)
    cv2.circle(mask, (x, y), 15, 1, -1)
    out[mask > 0] = (out[mask > 0] * 0.6).astype(np.uint8)
    return out


def test_finds_pointer_on_busy_and_plain_backgrounds():
    rng = np.random.default_rng(1)
    busy = cv2.GaussianBlur((rng.random((1406, 648, 3)) * 255).astype(np.uint8), (31, 31), 0)
    felt = np.full((1406, 648, 3), (60, 140, 60), np.uint8)
    for bg in (busy, felt):
        for x, y, d in ((100, 200, 40), (500, 1200, -30), (320, 700, 90), (320, 700, -90)):
            got = find_pointer(_pointer(bg, x, y), _pointer(bg, x + d, y), 1 if d > 0 else -1)
            assert got is not None
            assert abs(got[0] - x / 648) < 0.01 and abs(got[1] - y / 1406) < 0.01, got


def test_finds_a_faint_pointer_on_a_dark_screen():
    bg = np.full((800, 400, 3), 36, np.uint8)
    faint = bg.copy()
    mask = np.zeros(bg.shape[:2], np.uint8)
    cv2.circle(mask, (120, 500), 16, 1, -1)
    faint[mask > 0] = (faint[mask > 0] * 0.82).astype(np.uint8)
    moved = bg.copy()
    mask2 = np.zeros(bg.shape[:2], np.uint8)
    cv2.circle(mask2, (156, 500), 16, 1, -1)
    moved[mask2 > 0] = (moved[mask2 > 0] * 0.82).astype(np.uint8)
    got = find_pointer(faint, moved, 1)
    assert got is not None
    assert abs(got[0] - 120 / 400) < 0.02 and abs(got[1] - 500 / 800) < 0.02, got


def test_follow_pointer_reports_where_the_disc_arrived():
    bg = np.full((800, 400, 3), 80, np.uint8)
    before = _pointer(bg, 120, 500)
    after = _pointer(bg, 168, 524)
    got = follow_pointer(before, after, near=(120 / 400, 500 / 800), radius=0.3)
    assert got is not None
    assert abs(got[0] - 168 / 400) < 0.03 and abs(got[1] - 524 / 800) < 0.03, got
    sideways = follow_pointer(before, _pointer(bg, 168, 500), near=(120 / 400, 500 / 800), radius=0.3)
    assert sideways is not None
    assert abs(sideways[0] - 168 / 400) < 0.03 and abs(sideways[1] - 500 / 800) < 0.03, sideways
    # The last mark can sit closer to the destination than to the start. The ring
    # still has to land on the new spot, not stay on the old one.
    drifted = follow_pointer(before, after, near=(132 / 400, 506 / 800), radius=0.45)
    assert drifted is not None
    assert abs(drifted[0] - 168 / 400) < 0.03 and abs(drifted[1] - 524 / 800) < 0.03, drifted
    assert follow_pointer(before, before.copy(), near=(0.3, 0.6)) is None
    # A sighting far from the tracked pointer is some other change, not the pointer.
    lost = follow_pointer(before, after, near=(0.05, 0.05), radius=0.2)
    assert lost is None


def _arrow(img, x, y):
    """A small pointer arrow, tip at (x, y)."""
    out = img.copy()
    pts = np.array([[x, y], [x, y + 16], [x + 5, y + 12], [x + 11, y + 18],
                    [x + 14, y + 15], [x + 8, y + 9], [x + 13, y + 9]], np.int32)
    cv2.fillConvexPoly(out, pts, (30, 30, 30))
    return out


def test_follow_pointer_lands_on_an_arrow_over_an_icon():
    bg = np.full((800, 400, 3), 90, np.uint8)
    cv2.rectangle(bg, (40, 160), (150, 270), (40, 40, 200), -1)
    cv2.rectangle(bg, (200, 160), (310, 270), (200, 120, 40), -1)
    before = _arrow(bg, 70, 190)
    after = bg.copy()
    cv2.rectangle(after, (200, 160), (310, 270), (230, 160, 70), -1)
    after = _arrow(after, 230, 190)
    got = follow_pointer(before, after, near=(80 / 400, 200 / 800), radius=0.5)
    assert got is not None
    assert abs(got[0] - 236 / 400) < 0.04 and abs(got[1] - 200 / 800) < 0.04, got


def test_follow_pointer_ignores_an_icon_lighting_up():
    bg = np.full((800, 400, 3), 70, np.uint8)
    cv2.putText(bg, "InTouch", (170, 310), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (240, 240, 240), 1)
    before = _pointer(bg, 90, 220)
    after = _pointer(bg, 150, 260)
    # The icon under the old pointer changes as a big block. The ring still has
    # to land on the small pointer that moved.
    cv2.rectangle(after, (50, 170), (130, 250), (20, 180, 40), -1)
    after = _pointer(after, 150, 260)
    got = follow_pointer(before, after, near=(90 / 400, 220 / 800), radius=0.45)
    assert got is not None
    assert abs(got[0] - 150 / 400) < 0.04 and abs(got[1] - 260 / 800) < 0.04, got
    # A clock tick must not steal the ring from the pointer.
    ticked = after.copy()
    cv2.rectangle(ticked, (20, 8), (48, 28), (240, 240, 240), -1)
    stayed = follow_pointer(after, ticked, near=(150 / 400, 260 / 800), radius=0.45)
    assert stayed is None


def test_pointer_mark_prefers_the_live_ring():
    class Mouse:
        mark = (0.2, 0.8)
        seen = (0.5, 0.5)

    assert pointer_mark(Mouse()) == (0.2, 0.8)

    class Confirmed:
        seen = (0.4, 0.6)

    assert pointer_mark(Confirmed()) == (0.4, 0.6)
    assert pointer_mark(object()) is None


def test_mark_pointer_rings_a_copy_only():
    img = np.full((80, 40, 3), 30, np.uint8)
    marked = mark_pointer(img, (0.5, 0.5))
    assert img.sum() == 30 * 80 * 40 * 3
    assert marked.sum() != img.sum()
    assert mark_pointer(img, None).sum() == img.sum()


def _ring_pixels(img, marked, seen=(0.5, 0.5)):
    height, width = img.shape[:2]
    cx = int(round(seen[0] * width))
    cy = int(round(seen[1] * height))
    radius = max(14, int(round(0.038 * width)))
    mask = np.zeros(img.shape[:2], np.uint8)
    cv2.circle(mask, (cx, cy), radius, 255, 2, lineType=cv2.LINE_8)
    return marked[mask > 0], img[mask > 0], (cx, cy, radius)


def test_ring_color_is_the_inverse_of_the_pixels_under_it():
    dark = np.full((80, 40, 3), 30, np.uint8)
    assert ring_color(dark, 20, 40, 14) == (225, 225, 225)
    magenta = np.full((80, 40, 3), (255, 0, 255), np.uint8)
    assert ring_color(magenta, 20, 40, 14) == (0, 255, 0)
    blue = np.full((80, 40, 3), (255, 120, 40), np.uint8)
    assert ring_color(blue, 20, 40, 14) == (0, 135, 215)
    gray = np.full((80, 40, 3), 128, np.uint8)
    color = ring_color(gray, 20, 40, 14)
    assert color in ((0, 0, 0), (255, 255, 255))
    marked = mark_pointer(magenta, (0.5, 0.5))
    drawn, under, _ = _ring_pixels(magenta, marked)
    assert drawn.mean(axis=0)[1] > under.mean(axis=0)[1] + 80


def test_no_pointer_means_none():
    img = np.full((800, 400, 3), 90, np.uint8)
    assert find_pointer(img, img.copy()) is None


def test_counts_for_undoes_travel_with_speed_up():
    m = PhoneMouse()
    m.cal = Calibration(ax=0.002, bx=0.01, ay=0.001, by=0.02, version=6, pace=16, ref=16, alpha=0.6)
    for fx, fy in ((0.5, 0.5), (0.3, -0.1), (0.01, 0.0), (-0.004, 0.006), (0.0, 0.7)):
        tx, ty = m.travel(*m.counts_for(fx, fy))
        assert abs(tx - fx) < 0.003 and abs(ty - fy) < 0.003, (fx, fy, tx, ty)


def test_pointer_ignores_flashes_when_the_move_size_is_known():
    rng = np.random.default_rng(3)
    bg = cv2.GaussianBlur((rng.random((1400, 650, 3)) * 160 + 60).astype(np.uint8), (41, 41), 0)
    a = _pointer(bg, 300, 700)
    b = _pointer(bg, 340, 700)
    cv2.circle(b, (330, 640), 14, (20, 20, 20), -1)
    cv2.circle(a, (290, 640), 14, (250, 250, 250), -1)
    left, arrived = pointer_moves(a, b, (1, 0), near=(0.48, 0.48), radius=0.15, expect=40 / 650)
    assert math.hypot(left[0] - 300 / 650, left[1] - 0.5) < 0.01, left
    assert math.hypot(arrived[0] - 340 / 650, arrived[1] - 0.5) < 0.01, arrived
