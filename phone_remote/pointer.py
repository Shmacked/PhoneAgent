"""Find the AssistiveTouch pointer in a pair of mirror frames.

The pointer is a see-through dark disc: where it arrives the picture gets darker,
where it left the picture gets lighter.
"""
from __future__ import annotations

import math
import time
from typing import Callable

import cv2
import numpy as np

LOOK = 0.3


def locate_by_shaking(grab: Callable[[], np.ndarray], move: Callable[[int, int], None],
                      nudge: tuple[int, int], direction: tuple[float, float], cycles: int = 3,
                      wait: float = LOOK, near: tuple[float, float] | None = None,
                      radius: float = 0.25, expect: float | None = None) -> tuple[float, float] | None:
    """Find the pointer even on a busy, animated screen: move it back and forth between
    A and B a few times, taking a picture at each, and keep only the change that happens
    every time. Animations don't follow that rhythm, so they drop out. Returns where the
    pointer is at A (where it ends up)."""
    at_a, at_b = [], []
    time.sleep(wait)
    for _ in range(cycles):
        at_a.append(grab().astype(np.int16))
        move(*nudge)
        time.sleep(wait)
        at_b.append(grab().astype(np.int16))
        move(-nudge[0], -nudge[1])
        time.sleep(wait)
    a = np.median(np.stack(at_a), axis=0).astype(np.uint8)
    b = np.median(np.stack(at_b), axis=0).astype(np.uint8)
    return find_pointer(a, b, direction, near=near, radius=radius, expect=expect)


def pointer_moves(before: np.ndarray, after: np.ndarray, direction,
                  near: tuple[float, float] | None = None, radius: float = 0.25,
                  expect: float | None = None):
    """Where the pointer was in `before` and where it is in `after`, as ((x, y), (x, y))
    in screen fractions, or None.

    The pointer is a see-through dark disc: where it arrives the picture gets darker, where
    it left it gets lighter, by about the same area, one move apart in the direction it was
    sent. Flashing or moving things on screen don't make that matched pair, so they're
    ignored. Works when the two spots overlap too (a dark and a light crescent).
    `expect`: how far it should have moved (fraction of the width), if known: a pair that
    moved a quite different distance isn't the pointer."""
    if before is None or after is None or before.shape != after.shape:
        return None
    if isinstance(direction, (int, float)):
        ux, uy = (1.0 if direction > 0 else -1.0), 0.0
    else:
        n = math.hypot(*direction) or 1.0
        ux, uy = direction[0] / n, direction[1] / n
    H, W = before.shape[:2]
    g0 = cv2.cvtColor(before, cv2.COLOR_BGR2GRAY).astype(np.int16)
    g1 = cv2.cvtColor(after, cv2.COLOR_BGR2GRAY).astype(np.int16)
    d = g1 - g0
    # A faint pointer on a dark screen can change brightness by less than the old
    # cutoff of 12. Color change catches the same disc when gray barely moves.
    mag = np.maximum(np.abs(d), cv2.absdiff(before, after).max(axis=2).astype(np.int16))
    lo, hi = 0.00002 * H * W, 0.012 * H * W
    kern = np.ones((3, 3), np.uint8)
    k = max(5, int(0.012 * W)) | 1
    fill = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k))

    def blobs(mask):
        # Over black letter strokes the pointer can't make anything darker, which splits
        # its spot into pieces: close those gaps first.
        mask = cv2.morphologyEx(mask.astype(np.uint8), cv2.MORPH_OPEN, kern)
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, fill)
        n, lab, st, cen = cv2.connectedComponentsWithStats(mask)
        out = []
        for i in range(1, n):
            x, y, w, h, a = (int(v) for v in st[i])
            if not (lo <= a <= hi) or max(w, h) > 0.15 * W:
                continue
            cx, cy = float(cen[i][0]), float(cen[i][1])
            if near is not None and math.hypot(cx - near[0] * W, cy - near[1] * H) > radius * W:
                continue
            ys, xs = np.nonzero(lab[y:y + h, x:x + w] == i)
            along = (xs + x) * ux + (ys + y) * uy
            across = -(xs + x) * uy + (ys + y) * ux
            out.append((cx, cy, a, float(along.max() - along.min()), float(across.max() - across.min())))
        return out

    darker, lighter = blobs((mag >= 6) & (d < 0)), blobs((mag >= 6) & (d > 0))
    # Normally the arriving spot gets darker; over a very dark background the pointer can
    # look lighter instead, so try it both ways round.
    pairs = [(a, b, 0.0) for a in darker for b in lighter] + [(b, a, 0.01) for a in darker for b in lighter]
    best, best_score = None, 1e9
    for (dx_, dy_, da, dspan, dthick), (lx, ly, la, lspan, lthick), penalty in pairs:
        vx, vy = dx_ - lx, dy_ - ly
        along = vx * ux + vy * uy
        across = abs(vx * uy - vy * ux)
        if along <= 0.003 * W or along > 0.45 * W or across > 0.25 * along + 0.01 * W:
            continue
        size = abs(math.log((da + 1) / (la + 1)))
        if size > 0.9 or abs(math.log((dthick + 1) / (lthick + 1))) > 0.6:
            continue
        diameter = max(dthick, lthick)
        # Apart: the blobs are the two spots. Overlapping: two crescents whose length
        # along the move equals the move.
        move = along if along >= diameter else (dspan + lspan) / 2
        if expect is not None and not (0.45 * expect * W <= move <= 2.2 * expect * W):
            continue
        score = across / W + 0.05 * size + penalty
        if expect is not None:
            score += 0.5 * abs(move / W - expect)
        if score < best_score:
            mx, my = (dx_ + lx) / 2, (dy_ + ly) / 2
            best = ((mx - ux * move / 2) / W, (my - uy * move / 2) / H), \
                   ((mx + ux * move / 2) / W, (my + uy * move / 2) / H)
            best_score = score
    return best


def find_pointer(before: np.ndarray, after: np.ndarray, direction=1,
                 near: tuple[float, float] | None = None, radius: float = 0.25,
                 expect: float | None = None) -> tuple[float, float] | None:
    """Where the pointer was in `before`, given that it moved a little in `after`
    (`direction`: +1 right / -1 left, or a (dx, dy) direction in screen pixels; `expect`:
    how far it should have moved, as a fraction of the width, if known)."""
    r = pointer_moves(before, after, direction, near, radius, expect)
    return None if r is None else r[0]


def follow_pointer(before: np.ndarray, after: np.ndarray,
                   near: tuple[float, float] | None = None,
                   radius: float = 0.35) -> tuple[float, float] | None:
    """Where the pointer is in `after`.

    The pointer is a small arrow or disc. An icon lighting up is a much larger
    shape, so the ring follows the compact pointer that appeared in the new
    picture."""
    if before is None or after is None or before.shape != after.shape:
        return None
    return _follow_once(before, after, near, radius)


def _follow_once(before: np.ndarray, after: np.ndarray,
                 near: tuple[float, float] | None, radius: float):
    mag = cv2.absdiff(before, after).max(axis=2)
    if int(mag.max()) < 8:
        return None
    found = _new_edge_pointer(before, after, mag, near, radius)
    if found is None:
        found = _compact_arrival(before, after, mag, near, radius)
    if found is None:
        found = _pointer_shape(before, after, near, radius)
    return found


def _allowed(cx: float, cy: float, width: int, height: int,
             near: tuple[float, float] | None, radius: float) -> bool:
    fx, fy = cx / width, cy / height
    if fy < 0.05 and (near is None or near[1] > 0.05):
        return False
    if near is not None and math.hypot(fx - near[0], fy - near[1]) > radius:
        return False
    return True


def _choose_arrival(cands: list[tuple[float, float, float]],
                    near: tuple[float, float] | None,
                    before: np.ndarray, after: np.ndarray):
    """Choose the arrival. `cands` are (cx, cy, score) in pixels."""
    if not cands:
        return None
    height, width = before.shape[:2]
    if near is not None and len(cands) > 1:
        nx, ny = near[0] * width, near[1] * height
        rad = max(12, int(0.03 * width))
        x0, x1 = max(0, int(nx - rad)), min(width, int(nx + rad) + 1)
        y0, y1 = max(0, int(ny - rad)), min(height, int(ny + rad) + 1)
        left = float(cv2.absdiff(before[y0:y1, x0:x1], after[y0:y1, x0:x1]).mean()) > 2.0
        if left:
            moved = [c for c in cands if math.hypot(c[0] - nx, c[1] - ny) > 0.02 * width]
            if moved:
                cands = moved
    best = max(cands, key=lambda c: c[2])
    return (best[0] / width, best[1] / height)


def _new_edge_pointer(before: np.ndarray, after: np.ndarray, mag: np.ndarray,
                      near: tuple[float, float] | None, radius: float):
    """Find the arrow from edges that appeared in `after`."""
    height, width = before.shape[:2]
    g0 = cv2.cvtColor(before, cv2.COLOR_BGR2GRAY)
    g1 = cv2.cvtColor(after, cv2.COLOR_BGR2GRAY)
    old = cv2.dilate(cv2.Canny(g0, 40, 120), np.ones((3, 3), np.uint8))
    new = ((cv2.Canny(g1, 40, 120) > 0) & (old == 0)).astype(np.uint8)
    new = cv2.morphologyEx(new, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    n, _lab, st, cen = cv2.connectedComponentsWithStats(new)
    max_side = max(28, int(0.07 * width))
    changed = mag >= 8
    cands = []
    for i in range(1, n):
        x, y, ww, hh, area = (int(v) for v in st[i])
        if area < 16 or ww < 8 or hh < 8 or ww > max_side or hh > max_side:
            continue
        if max(ww, hh) > 2.6 * min(ww, hh):
            continue
        cx, cy = float(cen[i][0]), float(cen[i][1])
        if not _allowed(cx, cy, width, height, near, radius):
            continue
        if float(changed[y:y + hh, x:x + ww].mean()) < 0.15:
            continue
        cands.append((cx, cy, float(area)))
    return _choose_arrival(cands, near, before, after)


def _compact_arrival(before: np.ndarray, after: np.ndarray, mag: np.ndarray,
                     near: tuple[float, float] | None, radius: float):
    """Find a faint pointer from a compact patch that changed."""
    height, width = before.shape[:2]
    changed = mag >= 8
    n, lab, st, _cen = cv2.connectedComponentsWithStats(changed.astype(np.uint8))
    max_side = max(36, int(0.10 * width))
    g0 = cv2.cvtColor(before, cv2.COLOR_BGR2GRAY).astype(np.int16)
    g1 = cv2.cvtColor(after, cv2.COLOR_BGR2GRAY).astype(np.int16)
    cands = []
    for i in range(1, n):
        x, y, ww, hh, area = (int(v) for v in st[i])
        if area < 16 or ww > max_side or hh > max_side or area > max_side * max_side:
            continue
        arrived = _arrival_pixels(g0, g1, changed, lab == i)
        if arrived is None:
            continue
        cx, cy, count = arrived
        if not _allowed(cx, cy, width, height, near, radius):
            continue
        cands.append((cx, cy, float(count)))
    return _choose_arrival(cands, near, before, after)


def _arrival_pixels(g0: np.ndarray, g1: np.ndarray, changed: np.ndarray, blob: np.ndarray):
    """Centroid of blob pixels where `after` moved away from the local background."""
    height, width = g0.shape
    ys, xs = np.nonzero(blob)
    ax, ay = [], []
    rad = 8
    for y, x in zip(ys, xs):
        y0, y1 = max(0, y - rad), min(height, y + rad + 1)
        x0, x1 = max(0, x - rad), min(width, x + rad + 1)
        neigh = ~changed[y0:y1, x0:x1]
        if int(neigh.sum()) < 6:
            bg = int(np.median(g1[y0:y1, x0:x1]))
        else:
            bg = int(np.median(g1[y0:y1, x0:x1][neigh]))
        da = abs(int(g1[y, x]) - bg)
        db = abs(int(g0[y, x]) - bg)
        if da >= db + 6:
            ax.append(x)
            ay.append(y)
    if len(ax) < 12:
        return None
    return float(np.mean(ax)), float(np.mean(ay)), len(ax)


def _pointer_shape(before: np.ndarray, after: np.ndarray,
                   near: tuple[float, float] | None, radius: float):
    """Find the compact pointer in `after` at a place that changed."""
    height, width = before.shape[:2]
    diff = cv2.absdiff(before, after).max(axis=2)
    changed = diff >= 10
    gray = cv2.cvtColor(after, cv2.COLOR_BGR2GRAY)
    blur = cv2.GaussianBlur(gray, (15, 15), 0)
    delta = cv2.absdiff(gray, blur)
    mask = (delta >= 10).astype(np.uint8)
    n, _lab, st, cen = cv2.connectedComponentsWithStats(mask)
    min_side = max(10, int(0.02 * width))
    max_side = max(32, int(0.09 * width))
    best = None
    best_score = -1e9
    for i in range(1, n):
        x, y, ww, hh, area = (int(v) for v in st[i])
        if not (min_side <= ww <= max_side and min_side <= hh <= max_side):
            continue
        if area < 50 or area > max_side * max_side:
            continue
        if max(ww, hh) > 2.2 * min(ww, hh):
            continue
        cx, cy = float(cen[i][0]), float(cen[i][1])
        if cy / height < 0.05 and (near is None or near[1] > 0.05):
            continue
        roi = changed[y:y + hh, x:x + ww]
        if roi.size == 0 or float(roi.mean()) < 0.25:
            continue
        if float(diff[y:y + hh, x:x + ww].mean()) < 4:
            continue
        # Icon art can sit inside a highlight. The pointer is the shape that
        # was not already there before the move.
        if _shape_present(before, cx, cy, ww, hh):
            continue
        fx, fy = cx / width, cy / height
        if near is not None:
            dist = math.hypot(fx - near[0], fy - near[1])
            if dist > radius:
                continue
        else:
            dist = 0.0
        score = float(roi.mean()) * area - 40.0 * dist
        if score > best_score:
            best = (fx, fy)
            best_score = score
    return best


def _shape_present(image: np.ndarray, cx: float, cy: float, ww: int, hh: int) -> bool:
    """True when `image` already has a compact contrast shape at this spot."""
    height, width = image.shape[:2]
    rad = max(ww, hh)
    x0, x1 = max(0, int(cx) - rad), min(width, int(cx) + rad + 1)
    y0, y1 = max(0, int(cy) - rad), min(height, int(cy) + rad + 1)
    if x1 <= x0 or y1 <= y0:
        return False
    gray = cv2.cvtColor(image[y0:y1, x0:x1], cv2.COLOR_BGR2GRAY)
    blur = cv2.GaussianBlur(gray, (15, 15), 0)
    delta = cv2.absdiff(gray, blur)
    mask = (delta >= 10).astype(np.uint8)
    n, _lab, st, cen = cv2.connectedComponentsWithStats(mask)
    for i in range(1, n):
        if st[i][4] < 40:
            continue
        sx = float(cen[i][0]) + x0
        sy = float(cen[i][1]) + y0
        if math.hypot(sx - cx, sy - cy) <= 4:
            return True
    return False


def _compact_changes(before: np.ndarray, after: np.ndarray):
    """Pointer-sized changes between two frames, with the contrast gain at each."""
    H, W = before.shape[:2]
    diff = cv2.absdiff(before, after).max(axis=2)
    mask = (diff >= 10).astype(np.uint8)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
    n, _lab, st, cen = cv2.connectedComponentsWithStats(mask)
    max_side = max(36, int(0.08 * W))
    max_area = max(500, int(0.0025 * H * W))
    out = []
    for i in range(1, n):
        x, y, ww, hh, area = (int(v) for v in st[i])
        if area < 18 or area > max_area or ww > max_side or hh > max_side:
            continue
        cx, cy = float(cen[i][0]), float(cen[i][1])
        gain = _local_contrast(after, cx, cy) - _local_contrast(before, cx, cy)
        out.append((gain, cx, cy, ww, hh))
    return out


def _local_contrast(image: np.ndarray, cx: float, cy: float, rad: int = 12) -> float:
    H, W = image.shape[:2]
    x0, x1 = max(0, int(cx) - rad), min(W, int(cx) + rad + 1)
    y0, y1 = max(0, int(cy) - rad), min(H, int(cy) + rad + 1)
    if x1 <= x0 or y1 <= y0:
        return 0.0
    gray = cv2.cvtColor(image[y0:y1, x0:x1], cv2.COLOR_BGR2GRAY)
    blur = cv2.GaussianBlur(gray, (11, 11), 0)
    return float(cv2.absdiff(gray, blur).mean())


def _pick_arrival(blobs, near: tuple[float, float] | None, radius: float,
                  width: int, height: int, before: np.ndarray, after: np.ndarray):
    """Choose the compact spot where the pointer arrived."""
    min_gain = 0.45 if near is not None else 1.0
    arrivals = [blob for blob in blobs if blob[0] >= min_gain]
    departures = [blob for blob in blobs if blob[0] <= -0.45]
    left_home = near is not None and _spot_changed(before, after, near)
    best = None
    best_score = -1e9
    for arrival in arrivals:
        gain, cx, cy, ww, hh = arrival
        if near is not None:
            dist = math.hypot(cx / width - near[0], cy / height - near[1])
            if dist > radius:
                continue
        pair = None
        for departure in departures:
            _d_gain, dx, dy, dw, dh = departure
            step = math.hypot(cx - dx, cy - dy)
            if step < 4 or step > radius * width:
                continue
            if abs(ww - dw) > 12 or abs(hh - dh) > 12:
                continue
            if near is not None:
                left = math.hypot(dx / width - near[0], dy / height - near[1])
                if left > min(radius, 0.12):
                    continue
            pair = departure
            break
        # A lone blob is trusted next to the tracked pointer, or when that
        # spot changed and the leave was hidden by an icon highlight.
        if pair is None and near is None:
            continue
        if pair is None and near is not None:
            dist = math.hypot(cx / width - near[0], cy / height - near[1])
            if dist > 0.08 and not left_home:
                continue
        score = gain + (2.0 if pair is not None else 0.0)
        if score > best_score:
            best = arrival
            best_score = score
    return best


def _spot_changed(before: np.ndarray, after: np.ndarray, near: tuple[float, float]) -> bool:
    H, W = before.shape[:2]
    cx, cy = int(near[0] * W), int(near[1] * H)
    rad = max(12, int(0.03 * W))
    x0, x1 = max(0, cx - rad), min(W, cx + rad + 1)
    y0, y1 = max(0, cy - rad), min(H, cy + rad + 1)
    if x1 <= x0 or y1 <= y0:
        return False
    return float(cv2.absdiff(before[y0:y1, x0:x1], after[y0:y1, x0:x1]).mean()) > 2.0


def pointer_mark(mouse) -> tuple[float, float] | None:
    """Live ring position: the followed pointer, or the last confirmed sighting."""
    mark = getattr(mouse, "mark", None)
    if isinstance(mark, tuple) and len(mark) == 2:
        return (float(mark[0]), float(mark[1]))
    seen = getattr(mouse, "seen", None)
    if isinstance(seen, tuple) and len(seen) == 2:
        return (float(seen[0]), float(seen[1]))
    return None


def _luma(bgr) -> float:
    b, g, r = (float(v) for v in bgr)
    return 0.114 * b + 0.587 * g + 0.299 * r


def ring_color(image: np.ndarray, cx: int, cy: int, radius: int) -> tuple[int, int, int]:
    """BGR color that is the inverse of the average pixels the ring will cover."""
    mask = np.zeros(image.shape[:2], np.uint8)
    cv2.circle(mask, (cx, cy), radius + 2, 255, 4, lineType=cv2.LINE_8)
    pixels = image[mask > 0]
    avg = pixels.astype(np.float64).mean(axis=0) if pixels.size else np.array([128.0, 128.0, 128.0])
    inv = 255.0 - avg
    # Mid-gray inverts to nearly the same gray, so push to black or white.
    # Color distance keeps a saturated inverse, such as orange on blue.
    if float(np.linalg.norm(inv - avg)) < 48:
        inv = np.array([255.0, 255.0, 255.0] if _luma(avg) < 128 else [0.0, 0.0, 0.0])
    return tuple(int(np.clip(round(c), 0, 255)) for c in inv)


def mark_pointer(image: np.ndarray, seen: tuple[float, float] | None) -> np.ndarray:
    """Copy `image` and ring the last confirmed pointer. The source frame is unchanged."""
    out = image.copy()
    if seen is None:
        return out
    height, width = out.shape[:2]
    cx = int(round(seen[0] * width))
    cy = int(round(seen[1] * height))
    radius = max(14, int(round(0.038 * width)))
    color = ring_color(image, cx, cy, radius)
    halo = (0, 0, 0) if _luma(color) >= 128 else (255, 255, 255)
    cv2.circle(out, (cx, cy), radius + 2, halo, 4, lineType=cv2.LINE_AA)
    cv2.circle(out, (cx, cy), radius, color, 2, lineType=cv2.LINE_AA)
    return out


def pointer_note(seen: tuple[float, float] | None) -> str:
    if seen is None:
        return "The pointer position is not confirmed in this picture."
    return (
        f"The ring marks the pointer at x={seen[0]:.3f}, y={seen[1]:.3f}. "
        "Its color is the inverse of the pixels under it, so it stays visible on any background. "
        "That ring follows the pointer and is not a button."
    )
