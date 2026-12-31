"""Bluetooth phone-mouse client.

Talks to mouse/bt_mouse.py on 127.0.0.1:7777. Positions are fractions of the
mirrored phone picture: (0, 0) top-left, (1, 1) bottom-right.
"""
from __future__ import annotations

import json
import math
import socket
import threading
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Callable

import cv2
import numpy as np

from .paths import DATA, load_config, mouse_dir
from .pointer import find_pointer, locate_by_shaking, pointer_moves

CAL_FILE = DATA / "mouse.json"
POINTER_FILE = DATA / "pointer.json"
PACE = 16
ON_TARGET = 0.012
SETTLE = 0.6          # seconds for the mirror to show a pointer move (calibration: be patient)
TOUCH_AXIS = 10000    # digitizer coordinates covering the portrait phone screen


class MouseError(RuntimeError):
    pass


@dataclass
class Calibration:
    ax: float = 0.0
    bx: float = 0.0
    ay: float = 0.0
    by: float = 0.0
    error: float = 0.0
    version: int = 1
    pace: int = 0
    ref: float = 16.0
    alpha: float = 0.0

    @property
    def ok(self) -> bool:
        return self.ax > 0 and self.ay > 0

    def gain(self, m: float) -> float:
        return (max(m, 0.5) / self.ref) ** self.alpha


def reports(dx: int, dy: int, pace: int) -> tuple[int, int]:
    big = max(abs(dx), abs(dy))
    if big == 0:
        return 0, 1
    step = max(1, min(127, round(pace * big / math.hypot(dx, dy))))
    return max(1, -(-big // step)), step


def calibration_path(host: str | None, width: int | None, height: int | None) -> Path:
    if host and width and height:
        safe = "".join(ch for ch in host if ch.isalnum())
        if safe:
            return DATA / "cal" / f"{safe}_{int(width)}x{int(height)}.json"
    return CAL_FILE


def load_calibration(path: Path | None = None) -> Calibration:
    target = path or CAL_FILE
    try:
        return Calibration(**json.loads(target.read_text(encoding="utf-8")))
    except (OSError, ValueError, TypeError):
        if target != CAL_FILE:
            return load_calibration(CAL_FILE)
        return Calibration()


class PhoneMouse:
    PACE = PACE

    def __init__(self, host: str | None = None, port: int | None = None):
        cfg = load_config()
        self.addr = (host or cfg["mouse_host"], int(port or cfg["mouse_port"]))
        gx, gy = cfg.get("gain", [1.0, 1.0])
        self.gain_xy = (float(gx), float(gy))
        self.sock: socket.socket | None = None
        self.file = None
        self.cal = load_calibration()
        self.cal_host: str | None = None
        self.cal_size: tuple[int, int] | None = None
        self.last: tuple[float, float] | None = None
        self.mouse_at: tuple[float, float] | None = None
        self.seen: tuple[float, float] | None = None
        self.shown: tuple[float, float] | None = None
        self.since_home = 0
        self.log: Callable[[str], None] = lambda _msg: None
        self.lag = 0.35
        self._touch: bool | None = None
        self._wheel_parked = False
        self._follow_target: tuple[float, float] | None = None
        self._misses_saved = 0
        self._pos_lock = threading.Lock()
        self._cmd_lock = threading.Lock()
        self._follow_stop = threading.Event()
        self._follow: threading.Thread | None = None
        self._lock_pos: tuple[float, float] | None = None
        self._load_pos()
        self.shown = self.last
        self._lock_pos = self.last

    @property
    def mark(self) -> tuple[float, float] | None:
        """Where the pointer ring should sit: the live pointer, then the last sighting."""
        with self._pos_lock:
            if self.shown is not None:
                return self.shown
            return self.seen

    def _set_shown(self, pos: tuple[float, float] | None) -> None:
        with self._pos_lock:
            self.shown = pos

    def _set_lock(self, pos: tuple[float, float] | None) -> None:
        with self._pos_lock:
            self._lock_pos = pos
            if pos is not None:
                self.shown = pos

    def _note_seen(self, pos: tuple[float, float] | None) -> None:
        self.seen = pos
        if pos is not None:
            self._set_lock(pos)

    def start_follow(self, grab: Callable[[], np.ndarray]) -> None:
        """The ring follows commanded mouse motion. Vision confirms the pointer on a tap."""
        return

    def stop_follow(self) -> None:
        self._follow_stop.set()

    def _load_pos(self) -> None:
        try:
            data = json.loads(POINTER_FILE.read_text(encoding="utf-8"))
            self.last = (float(data["x"]), float(data["y"]))
        except (OSError, ValueError, TypeError, KeyError):
            self.last = None

    def _save_pos(self) -> None:
        if self.last is None:
            self._clear_pos()
            return
        try:
            POINTER_FILE.parent.mkdir(parents=True, exist_ok=True)
            POINTER_FILE.write_text(
                json.dumps({"x": self.last[0], "y": self.last[1]}),
                encoding="utf-8",
            )
        except OSError:
            pass

    def _clear_pos(self) -> None:
        self.last = None
        try:
            POINTER_FILE.unlink()
        except OSError:
            pass

    def cmd(self, line: str, timeout: float = 30, forget_on_drop: bool = False) -> str:
        with self._cmd_lock:
            for attempt in (1, 2):
                try:
                    if self.sock is None:
                        self.sock = socket.create_connection(self.addr, timeout=2)
                        self.file = self.sock.makefile("rw", encoding="utf-8", newline="\n")
                    self.sock.settimeout(timeout)
                    self.file.write(line + "\n")
                    self.file.flush()
                    ans = self.file.readline().strip()
                    if not ans:
                        raise OSError("connection closed")
                    if ans.startswith("err"):
                        raise MouseError(ans[4:] or "error")
                    return ans
                except OSError:
                    self.close()
                    if forget_on_drop:
                        self._clear_pos()
                    if attempt == 2:
                        raise MouseError(
                            "Phone mouse is not running. Start it with "
                            f'"Start phone mouse.bat" in {mouse_dir()}.'
                        )
            return ""

    def close(self) -> None:
        try:
            if self.sock:
                self.sock.close()
        except OSError:
            pass
        self.sock = self.file = None

    def status(self) -> str:
        try:
            return self.cmd("status", timeout=3)
        except MouseError:
            return "not-running"

    def host(self) -> str | None:
        try:
            ans = self.cmd("host", timeout=3)
        except MouseError:
            return None
        return None if ans in ("", "none") else ans

    def use_saved_calibration(self, width: int, height: int) -> None:
        host = self.host()
        path = calibration_path(host, width, height)
        loaded = load_calibration(path)
        if loaded.ok:
            self.cal = loaded
            self.cal_host = host
            self.cal_size = (width, height)

    def touch_ready(self) -> bool:
        """True when Phone Mouse can send finger contacts instead of pointer clicks."""
        if self._touch is not None:
            return self._touch
        try:
            self._touch = self.cmd("caps", timeout=3) == "touch"
        except MouseError:
            self._touch = False
        return self._touch

    def _axis(self, fraction: float) -> int:
        return max(0, min(TOUCH_AXIS, round(float(fraction) * TOUCH_AXIS)))

    def _touch_at(self, fx: float, fy: float, tip: bool) -> None:
        self.cmd(f"touch {self._axis(fx)} {self._axis(fy)} {1 if tip else 0}")
        self.last = (fx, fy)
        self._set_lock((fx, fy))
        self._save_pos()

    def touch(self, fx: float, fy: float, tip: bool = True) -> None:
        if not self.touch_ready():
            raise MouseError("finger touch is not available")
        self._touch_at(fx, fy, tip)

    def lift(self) -> None:
        if self.touch_ready():
            self.cmd("lift")
            return
        self.cmd("up")

    def problem(self) -> str | None:
        st = self.status()
        if st == "not-running":
            return "phone mouse not running"
        if st != "connected":
            return f"iPhone not connected ({st})"
        if self.touch_ready():
            return None
        if not self.cal.ok:
            return "not calibrated (run Calibrate pointer.bat)"
        if self.cal.version < 6 or self.cal.pace != self.PACE:
            return "pointer speed changed: run Calibrate pointer.bat"
        return None

    def home(self) -> None:
        if self.touch_ready():
            self.last = (0.0, 0.0)
            self.seen = None
            self._set_lock(self.last)
            self.since_home = 0
            self._save_pos()
            return
        self.cmd("home", forget_on_drop=True)
        self.last = (self.cal.bx, self.cal.by)
        self.seen = None
        self._set_lock(self.last)
        self.since_home = 0
        self._save_pos()

    def move(self, dx: int, dy: int, pace: int | None = None) -> None:
        if dx or dy:
            dx, dy = int(dx), int(dy)
            _, step = reports(dx, dy, pace or PACE)
            self.cmd(f"move {dx} {dy} {step} 8", forget_on_drop=True)
            self._advance_shown(dx, dy, pace)

    def counts_for(self, fx: float, fy: float, pace: int | None = None) -> tuple[int, int]:
        if abs(fx) < 1e-9 and abs(fy) < 1e-9:
            return 0, 0
        cx, cy = fx / self.cal.ax, fy / self.cal.ay
        for _ in range(12):
            n, _ = reports(
                round(cx) or (1 if cx > 0 else -1 if cx < 0 else 0),
                round(cy) or (1 if cy > 0 else -1 if cy < 0 else 0),
                pace or PACE,
            )
            g = self.cal.gain(math.hypot(cx, cy) / max(1, n))
            nx, ny = fx / (self.cal.ax * g), fy / (self.cal.ay * g)
            cx, cy = (cx + nx) / 2, (cy + ny) / 2
        return round(cx), round(cy)

    def move_by(self, fx: float, fy: float, pace: int | None = None) -> None:
        self.move(*self.counts_for(fx, fy, pace), pace=pace)

    def _advance_shown(self, dx: int, dy: int, pace: int | None = None) -> None:
        """Slide the ring with a commanded move, before the next sighting."""
        if not self.cal.ok:
            return
        base = self.mark
        if base is None:
            return
        tx, ty = self.travel(dx, dy, pace)
        gx, gy = self.gain_xy
        nxt = (
            min(1.0, max(0.0, base[0] + tx * gx)),
            min(1.0, max(0.0, base[1] + ty * gy)),
        )
        self._set_lock(nxt)

    def _grab_phone(self) -> np.ndarray:
        from .frames import latest_phone
        from .screen import find_mirror, grab

        image = latest_phone()
        if image is None:
            image = grab(find_mirror(load_config().get("mirror_title")), phone=True)
        if self.cal_size != (image.shape[1], image.shape[0]):
            self.use_saved_calibration(image.shape[1], image.shape[0])
        return image

    def _goto_open(self, fx: float, fy: float, from_corner: bool = False) -> None:
        """Move to a fraction. Uses the last known spot, or the corner when that spot is unknown."""
        gx, gy = self.gain_xy
        if from_corner or self.last is None:
            self.home()
            time.sleep(0.12)
            self.move_by((fx - self.cal.bx) / gx, (fy - self.cal.by) / gy)
        else:
            lx, ly = self.last
            self.move_by((fx - lx) / gx, (fy - ly) / gy)
        self.last = (fx, fy)
        self.since_home += 1
        self._save_pos()

    def _correct_to(self, fx: float, fy: float) -> None:
        """Look at the mirror and finish the move so the pointer is actually on (fx, fy)."""
        grab = self._grab_phone
        recovered = False
        for attempt in range(5):
            radius = 0.18 if attempt == 0 else 0.4
            sign = 0.06 if fx < 0.5 else -0.06
            seen = self._see((fx, fy), self.counts_for(sign, 0.0), grab, radius=radius)
            if seen is None:
                self._note_seen(None)
                if recovered:
                    raise MouseError(
                        "Could not see the pointer. Turn AssistiveTouch on, keep the pointer "
                        "visible, and hold the phone still."
                    )
                print("pointer not seen near the target; one trip from the corner", flush=True)
                self._goto_open(fx, fy, from_corner=True)
                recovered = True
                continue
            self._note_seen(seen)
            ex, ey = fx - seen[0], fy - seen[1]
            if self._on_target(fx, fy, seen):
                self.last = seen
                self._save_pos()
                self.log(f"pointer on target ({seen[0]:.3f},{seen[1]:.3f})")
                return
            gx, gy = self.gain_xy
            self.log(f"pointer at ({seen[0]:.3f},{seen[1]:.3f}), correcting ({ex:+.3f},{ey:+.3f})")
            print(f"pointer off by ({ex:+.3f},{ey:+.3f}), correcting", flush=True)
            self.move_by(ex / gx, ey / gy)
            self.seen = None
            self.last = (fx, fy)
            self._save_pos()
        landed = self._see((fx, fy), self.counts_for(0.06 if fx < 0.5 else -0.06, 0.0), grab, radius=0.4)
        self._note_seen(landed)
        if landed is None:
            raise MouseError(
                "Could not see the pointer. Turn AssistiveTouch on, keep the pointer "
                "visible, and hold the phone still."
            )
        self.last = landed
        self._save_pos()
        if not self._on_target(fx, fy, landed):
            raise MouseError(
                f"The pointer stopped at ({landed[0]:.3f},{landed[1]:.3f}), "
                f"not on ({fx:.3f},{fy:.3f}). The click was not sent."
            )

    def _on_target(self, fx: float, fy: float, seen: tuple[float, float] | None = None) -> bool:
        point = self.seen if seen is None else seen
        if point is None:
            return False
        return abs(point[0] - fx) < ON_TARGET and abs(point[1] - fy) < ON_TARGET

    def _require_on_target(self, fx: float, fy: float) -> None:
        if not self._on_target(fx, fy):
            seen = self.seen
            where = "unknown" if seen is None else f"({seen[0]:.3f},{seen[1]:.3f})"
            raise MouseError(
                f"The pointer is at {where}, not on ({fx:.3f},{fy:.3f}). The click was not sent."
            )

    def goto(self, fx: float, fy: float, from_corner: bool = False, check: bool = True) -> None:
        if self.touch_ready():
            self.last = (fx, fy)
            self.seen = (fx, fy)
            self._set_lock((fx, fy))
            self._save_pos()
            return
        if not self.cal.ok:
            raise MouseError("not calibrated")
        self._goto_open(fx, fy, from_corner=from_corner)
        if check:
            self._correct_to(fx, fy)

    def tap(self, fx: float, fy: float, hold: float = 0.08, settle: float = 0.2) -> None:
        if self.touch_ready():
            self.goto(fx, fy)
            self._touch_at(fx, fy, True)
            deadline = time.monotonic() + max(hold, 0.05)
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    break
                time.sleep(min(0.08, remaining))
                if time.monotonic() < deadline:
                    self._touch_at(fx, fy, True)
            self.cmd("lift")
            return
        self.goto(fx, fy)
        self._require_on_target(fx, fy)
        time.sleep(settle)
        self.cmd("down")
        time.sleep(hold)
        self.cmd("up")

    def drag(self, x0: float, y0: float, x1: float, y1: float, secs: float = 0.5) -> None:
        if self.touch_ready():
            secs = max(0.12, float(secs))
            steps = max(2, int(secs / 0.016))
            self.goto(x0, y0)
            self._touch_at(x0, y0, True)
            for i in range(1, steps + 1):
                t = i / steps
                self._touch_at(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, True)
                time.sleep(secs / steps)
            self.cmd("lift")
            self.last = (x1, y1)
            self.seen = (x1, y1)
            self._set_lock((x1, y1))
            self._save_pos()
            return
        self.goto(x0, y0)
        self._require_on_target(x0, y0)
        time.sleep(0.15)
        self.cmd("down")
        time.sleep(0.2)
        steps = max(1, int(secs / 0.05))
        gx, gy = self.gain_xy
        for _ in range(steps):
            self.move_by((x1 - x0) / steps / gx, (y1 - y0) / steps / gy)
            time.sleep(0.05)
        time.sleep(0.15)
        self.cmd("up")
        self.last = (x1, y1)
        self.seen = None
        self._set_shown((x1, y1))
        self._save_pos()
        landed = self._see((x1, y1), self.counts_for(0.06 if x1 < 0.5 else -0.06, 0.0), self._grab_phone, radius=0.4)
        self._note_seen(landed)
        if landed is not None:
            self.last = landed
            self._save_pos()

    def aim_mark(self, fx: float, fy: float) -> None:
        """Put the pointer ring on the preview crosshair. The phone mouse stays put."""
        fx = min(1.0, max(0.0, float(fx)))
        fy = min(1.0, max(0.0, float(fy)))
        self.last = (fx, fy)
        self._set_lock((fx, fy))
        self._save_pos()

    def follow_crosshair(self, fx: float, fy: float) -> None:
        """Move the phone mouse to the preview crosshair. The ring stays on that spot."""
        fx = min(1.0, max(0.0, float(fx)))
        fy = min(1.0, max(0.0, float(fy)))
        self.aim_mark(fx, fy)
        self.point_pointer(fx, fy)
        self._follow_target = (fx, fy)
        self._set_lock((fx, fy))
        self._wheel_parked = True

    def home_pointer(self) -> None:
        """Park the HID pointer in the corner so later moves start from a known spot."""
        if not self.cal.ok:
            return
        self.cmd("up")
        self.cmd("home", forget_on_drop=True)
        # iOS drops the first moves if they arrive while the home shove is still settling.
        time.sleep(1.5)
        self.mouse_at = (self.cal.bx, self.cal.by)

    def point_pointer(self, fx: float, fy: float) -> None:
        """Move the AssistiveTouch pointer, even when taps are sent as finger contacts."""
        fx = min(1.0, max(0.0, float(fx)))
        fy = min(1.0, max(0.0, float(fy)))
        self.cmd("up")
        if not self.cal.ok:
            self.last = (fx, fy)
            self.seen = (fx, fy)
            self._set_lock((fx, fy))
            self._save_pos()
            return
        # Finger taps rewrite last without moving the mouse, so keep a separate pointer spot.
        if self.mouse_at is None:
            self.home_pointer()
        ox, oy = self.mouse_at
        if abs(fx - ox) < 0.004 and abs(fy - oy) < 0.004:
            self.mouse_at = (fx, fy)
            self.last = (fx, fy)
            self._set_lock((fx, fy))
            return
        gx, gy = self.gain_xy
        # A long jump undershoots, especially just after homing. Walk it in short steps.
        dist = math.hypot(fx - ox, fy - oy)
        steps = max(1, int(math.ceil(dist / 0.08)))
        for i in range(1, steps + 1):
            tx = ox + (fx - ox) * i / steps
            ty = oy + (fy - oy) * i / steps
            px = ox + (fx - ox) * (i - 1) / steps
            py = oy + (fy - oy) * (i - 1) / steps
            self.move_by((tx - px) / gx, (ty - py) / gy)
            if steps > 1 and i < steps:
                time.sleep(0.02)
        self.mouse_at = (fx, fy)
        self.last = (fx, fy)
        self._set_lock((fx, fy))
        self._save_pos()

    def look_pointer(self, near: tuple[float, float] | None = None) -> tuple[float, float] | None:
        """Find the real pointer near a point. The ring stays on the commanded spot."""
        near = near or self.mouse_at or self.mark or self.last or (0.5, 0.5)
        try:
            sign = 0.06 if near[0] < 0.5 else -0.06
            seen = self._see(near, self.counts_for(sign, 0.0), self._grab_phone, radius=0.12)
        except Exception:
            return None
        if seen is None:
            return None
        if abs(seen[0] - near[0]) > 0.12 or abs(seen[1] - near[1]) > 0.12:
            return None
        self.mouse_at = seen
        return seen

    def settle_pointer(self, fx: float, fy: float) -> None:
        """Nudge the mouse onto the commanded point so it matches the crosshairs."""
        gx, gy = self.gain_xy
        for _ in range(3):
            seen = self.look_pointer((fx, fy))
            if seen is None:
                self._set_lock((fx, fy))
                return
            self.mouse_at = seen
            if abs(seen[0] - fx) < ON_TARGET and abs(seen[1] - fy) < ON_TARGET:
                self._set_lock((fx, fy))
                return
            self.move_by((fx - seen[0]) / gx, (fy - seen[1]) / gy)
        seen = self.look_pointer((fx, fy))
        if seen is not None:
            self.mouse_at = seen
        self._set_lock((fx, fy))

    def settle_crosshair(self, fx: float | None = None, fy: float | None = None) -> None:
        """Keep the ring on the crosshair after hover pauses.

        Hover already walked the phone mouse to that spot. Looking for the
        pointer shakes it, and a wrong sighting then dragged it off the
        crosshair, so pause does not move the mouse again.
        """
        target = self._follow_target if fx is None or fy is None else (float(fx), float(fy))
        if target is None:
            return
        self.mouse_at = target
        self.aim_mark(target[0], target[1])

    def confirm_pointer(self, near: tuple[float, float] | None = None) -> tuple[float, float] | None:
        """Look at the picture and put the ring on the real pointer."""
        seen = self.look_pointer(near)
        if seen is None:
            return None
        self.last = seen
        self._note_seen(seen)
        self._save_pos()
        return seen

    def park_wheel_pointer(self, fx: float = 0.50, fy: float = 0.45) -> None:
        """Put the HID pointer on the page once so wheel ticks land, then it can hide."""
        if self._wheel_parked or not self.cal.ok:
            return
        self.point_pointer(fx, fy)
        self._wheel_parked = True

    def wheel(self, n: int, x: float | None = None, y: float | None = None) -> None:
        """Scrolling is off. Hover still moves only the drawn ring."""
        return

    def scroll(self, n: int, x: float | None = None, y: float | None = None) -> None:
        """Scrolling is off."""
        return

    def type_text(self, text: str) -> None:
        self.cmd("type " + text, timeout=max(30, len(text)))

    def key(self, name: str) -> None:
        self.cmd("key " + name)

    def leave(self) -> None:
        """Leave the current app and go to the iPhone Home Screen."""
        self.key("command-h")

    def shortcut(self, name: str) -> None:
        self.key(name)

    def open_app(self, name: str) -> None:
        """Open an app from Spotlight. The hardware keyboard layout has to be US."""
        title = (name or "").strip()
        if not title:
            raise MouseError("open needs an app name")
        self.key("spotlight")
        time.sleep(0.55)
        self.type_text(title)
        time.sleep(0.25)
        self.key("enter")

    def reacquire(self, grab: Callable[[], np.ndarray] | None = None) -> tuple[float, float] | None:
        """Confirm the pointer near the last known spot, or home it if that fails."""
        if self.touch_ready():
            seen = self.confirm_pointer(self.mark or self.mouse_at or self.last)
            if seen is not None:
                return seen
            pos = self.mark or self.last or (0.5, 0.5)
            self.last = pos
            self._set_lock(pos)
            self._save_pos()
            return pos
        grab = grab or self._grab_phone
        near = self.mark or self.last
        if near is not None:
            sign = 0.06 if near[0] < 0.5 else -0.06
            seen = self._see(near, self.counts_for(sign, 0.0), grab, radius=0.18)
            if seen is not None:
                self._note_seen(seen)
                self.last = seen
                self._save_pos()
                return seen
        self.home()
        time.sleep(0.2)
        home = (self.cal.bx, self.cal.by)
        seen = self._see(home, self.counts_for(0.08, 0.06), grab, radius=0.22)
        if seen is not None:
            self._note_seen(seen)
            self.last = seen
            self._save_pos()
            return seen
        self._set_lock(home)
        return home

    def travel(self, dx: int, dy: int, pace: int | None = None) -> tuple[float, float]:
        """How far (screen fractions) a move of (dx, dy) counts takes the pointer."""
        n, _ = reports(int(dx), int(dy), pace or self.PACE)
        if n == 0:
            return 0.0, 0.0
        g = self.cal.gain(math.hypot(dx, dy) / n)
        return dx * self.cal.ax * g, dy * self.cal.ay * g

    def _watch(self, grab: Callable[[], np.ndarray], near: tuple[float, float] | None,
               radius: float, settle: float, still: float = 0.2,
               timeout: float = 1.5) -> list[tuple[float, np.ndarray]]:
        """Keep taking mirror pictures until the area around `near` has changed and then
        stayed the same. Returns (seconds since start, picture)."""
        t0 = time.monotonic()
        frames = [(0.0, grab())]
        H, W = frames[0][1].shape[:2]
        if near is None:
            x0, x1, y0, y1 = 0, W, 0, H
        else:
            x0, x1 = max(0, int((near[0] - radius) * W)), min(W, int((near[0] + radius) * W))
            y0, y1 = max(0, int(near[1] * H - radius * W)), min(H, int(near[1] * H + radius * W))
        changed, still_since = False, 0.0
        while True:
            time.sleep(0.02)
            cur = grab()
            now = time.monotonic() - t0
            prev = frames[-1][1]
            frames.append((now, cur))
            if x1 > x0 and y1 > y0:
                d = cv2.absdiff(cur[y0:y1, x0:x1], prev[y0:y1, x0:x1]).max(axis=2)
                diff = int(cv2.blur(d, (5, 5)).max()) if d.size else 0
            else:
                diff = 0
            if diff > 8:
                changed, still_since = True, now
            elif changed and now >= settle and now - still_since >= still:
                return frames
            if now > timeout:
                return frames

    def _see(self, near: tuple[float, float], nudge: tuple[int, int],
             grab: Callable[[], np.ndarray], radius: float = 0.12) -> tuple[float, float] | None:
        """Where the pointer is now: flick it by `nudge` counts and back, and find the flick."""
        time.sleep(0.08)
        self.move(*nudge)
        t_out = time.monotonic()
        time.sleep(0.12)
        self.move(-nudge[0], -nudge[1])
        since = time.monotonic() - t_out
        frames = self._watch(grab, near, radius + 0.05, settle=max(0.0, self.lag + 0.1 - since),
                             still=0.15, timeout=max(1.2, 2.5 * self.lag))
        a = np.median(np.stack([f for _, f in frames[-3:]]), axis=0).astype(np.uint8) if len(frames) >= 3 else frames[-1][1]
        H, W = a.shape[:2]
        tx, ty = self.travel(*nudge)
        direction = (tx * W, ty * H)
        expect = math.hypot(tx, ty * H / W)

        def search(rad: float):
            x0, x1 = max(0, int((near[0] - rad) * W)), min(W, int((near[0] + rad) * W))
            y0, y1 = max(0, int(near[1] * H - rad * W)), min(H, int(near[1] * H + rad * W))

            def differs(f, other):
                if x1 <= x0 or y1 <= y0:
                    return 0
                delta = cv2.absdiff(f[y0:y1, x0:x1], other[y0:y1, x0:x1]).max(axis=2)
                return int(cv2.blur(delta, (5, 5)).max()) if delta.size else 0

            ranked, last = [], None
            for t, f in reversed(frames[:-1]):
                if last is not None and differs(f, last) < 6:
                    continue
                if differs(f, a) >= 6:
                    ranked.append((t, f))
                    last = f
            due = self.lag - since + 0.06
            ranked.sort(key=lambda tf: 0 if -0.12 <= tf[0] - due <= 0.25 else 1)
            window = [i for i, (t, _) in enumerate(frames[:-1]) if -0.12 <= t - due <= 0.25]
            for i in window[1:-1]:
                trio = np.median(np.stack([frames[j][1] for j in (i - 1, i, i + 1)]), axis=0).astype(np.uint8)
                ranked.insert(0, (frames[i][0], trio))
            for t, b in ranked[:12]:
                p = find_pointer(a, b, direction, near=near, radius=rad, expect=expect)
                if p is not None:
                    self.lag = min(1.2, max(0.05, 0.7 * self.lag + 0.3 * (t + since - 0.07)))
                    return p, ranked
            return None, ranked

        p, ranked = search(radius)
        if p is None:
            p, ranked = search(min(0.4, radius * 2.5))
        if p is not None:
            return p
        self._save_miss(a, ranked[0][1] if ranked else a)
        return locate_by_shaking(grab, self.move, nudge, direction, cycles=2, near=near,
                                 radius=radius, expect=expect, wait=self.lag + 0.15)

    def _save_miss(self, a: np.ndarray, b: np.ndarray) -> None:
        if self._misses_saved >= 2:
            return
        self._misses_saved += 1
        try:
            path = CAL_FILE.parent / f"look-miss-{self._misses_saved}.png"
            path.parent.mkdir(parents=True, exist_ok=True)
            cv2.imwrite(str(path), np.hstack([a, b]))
        except Exception:
            pass

    def calibrate(self, grab: Callable[[], np.ndarray], say: Callable[[str], None] = print) -> Calibration:
        """Learn how far the pointer moves per mouse count, and write data/mouse.json.

        Walks the pointer down and right in small steps, fits position against counts,
        then measures how much iOS speeds up faster moves. Keep the phone still.
        """
        st = self.status()
        if st != "connected":
            raise MouseError("The iPhone isn't connected to the phone mouse.")
        self.last = None
        say("Calibrating: keep the phone still and don't touch it (about 30 seconds).")

        self.home_pointer()
        time.sleep(SETTLE)
        H, W = grab().shape[:2]
        t0 = time.monotonic()
        self.move(self.PACE * 3, self.PACE * 6)
        frames = self._watch(grab, (0.08, 0.06), 0.15, settle=0.0, timeout=2.0)
        x1, y1 = int(0.23 * W), int(0.06 * H + 0.15 * W)

        def corner_change(f, g):
            d = cv2.absdiff(f[:y1, :x1], g[:y1, :x1]).max(axis=2)
            return int(cv2.blur(d, (5, 5)).max()) > 25

        moved = [corner_change(f, frames[0][1]) for _, f in frames]
        first = next((i for i in range(1, len(moved)) if all(moved[i:])), None)
        if first is not None and first < len(moved) - 1:
            self.lag = min(1.2, max(0.08, frames[first][0] - 0.02))
        self.log(f"calibration: the mirror shows moves after about {self.lag:.2f} s")
        self.home_pointer()
        time.sleep(max(SETTLE, self.lag + 0.3))
        prev = grab()
        step = self.PACE
        cum = (0, 0)
        pts: list[tuple[int, int, float, float]] = []
        here, per_step, lost, grown = None, None, 0, False
        for k in range(45):
            self.move(step, 2 * step)
            cum = (cum[0] + step, cum[1] + 2 * step)
            if here is not None and per_step is not None:
                watch_at, watch_r = (here[0] + per_step[0], here[1] + per_step[1]), 0.15
            else:
                watch_at, watch_r = None, 1.0
            cur = self._watch(grab, watch_at, watch_r, settle=max(self.lag, 0.3) + 0.1, still=0.15, timeout=2.0)
            cur = np.median(np.stack([f for _, f in cur[-3:]]), axis=0).astype(np.uint8) if len(cur) >= 3 else cur[-1][1]
            if here is not None and per_step is not None:
                near = (here[0] + per_step[0] / 2, here[1] + per_step[1] / 2)
                radius = 0.07 + math.hypot(per_step[0], per_step[1] * H / W)
                direction = (per_step[0] * W, per_step[1] * H)
            elif here is not None:
                near, radius, direction = here, 0.3, (1.0, 2.0)
            elif k == 0:
                near, radius, direction = (0.0, 0.0), 0.45, (1.0, 2.0)
            else:
                near, radius, direction = None, 1.0, (1.0, 2.0)
            exp = math.hypot(per_step[0], per_step[1] * H / W) if per_step is not None else None
            r = pointer_moves(prev, cur, direction, near=near, radius=radius, expect=exp)
            if r is not None:
                departed, arrived = r
                pts.append((cum[0], cum[1], arrived[0], arrived[1]))
                if len(pts) < 3:
                    per_step = (arrived[0] - departed[0], arrived[1] - departed[1])
                if len(pts) >= 3:
                    (c0, _, x0, y0), (c1, _, x1, y1) = pts[-3], pts[-1]
                    rate = ((x1 - x0) / max(1, c1 - c0), (y1 - y0) / max(1, c1 - c0))
                    if not grown and math.hypot(rate[0] * step, rate[1] * step * H / W) < 0.06:
                        step = max(step + 1, round(step * 0.06 / max(1e-6, math.hypot(rate[0], rate[1] * H / W) * step)))
                        grown = True
                    per_step = (rate[0] * step, rate[1] * step)
                here, lost = arrived, 0
            else:
                lost += 1
                if here is not None and per_step is not None:
                    here = (here[0] + per_step[0], here[1] + per_step[1])
                if lost > 6:
                    break
            prev = cur
            if here is not None and (here[0] > 0.85 or here[1] > 0.85):
                break
        self.log(f"calibration walk: {len(pts)} sightings: " +
                 " ".join(f"({x:.2f},{y:.2f})" for _, _, x, y in pts))
        good = [q for q in pts if q[2] > 0.04 and q[3] > 0.03]
        if len(good) < 5:
            try:
                path = CAL_FILE.parent / "calib-miss-walk.png"
                path.parent.mkdir(parents=True, exist_ok=True)
                cv2.imwrite(str(path), grab())
            except Exception:
                pass
            raise MouseError(
                f"Only saw the pointer {len(good)} times while walking it across the screen. "
                "Is AssistiveTouch on and the pointer visible (Settings > Accessibility > "
                "Pointer Control > turn off Automatically Hide Pointer)?"
            )
        arr = np.array(good, dtype=float)
        for _ in range(3):
            ax, bx = np.polyfit(arr[:, 0], arr[:, 2], 1)
            ay, by = np.polyfit(arr[:, 1], arr[:, 3], 1)
            res = np.hypot(arr[:, 0] * ax + bx - arr[:, 2], arr[:, 1] * ay + by - arr[:, 3])
            worst = int(np.argmax(res))
            if len(arr) > 6 and res[worst] > max(0.015, 3 * float(np.median(res))):
                arr = np.delete(arr, worst, axis=0)
            else:
                break
        n_walk, _ = reports(step, 2 * step, self.PACE)
        m_walk = math.hypot(step, 2 * step) / max(1, n_walk)
        cal = Calibration(float(ax), float(bx), float(ay), float(by), float(np.mean(res)), version=6,
                          pace=self.PACE, ref=float(m_walk), alpha=0.0)
        if not cal.ok:
            raise MouseError("Calibration came out backwards; try again.")
        self.cal = cal
        say(f"  walked {len(pts)} steps; per count: {ax:.5f} across, {ay:.5f} down")

        alphas = []
        walk_pace = max(1, round(m_walk))
        for tx, ty in ((0.3, 0.6), (0.7, 0.6)):
            self.home_pointer()
            self.move_by(tx - self.cal.bx, ty - self.cal.by, pace=walk_pace)
            sign = 1 if tx < 0.5 else -1
            nudge = self.counts_for(sign * 0.06, 0)
            q0 = self._see((tx, ty), nudge, grab, radius=0.2)
            if q0 is None:
                continue
            slow_pace = max(2, self.PACE // 4)
            c = round(0.25 / self.cal.ax)
            self.move(sign * c, 0, pace=slow_pace)
            guess = (q0[0] + sign * 0.25 * (slow_pace / m_walk) ** 0.5, q0[1])
            q1 = self._see(guess, (-nudge[0], 0), grab, radius=0.25)
            if q1 is None:
                continue
            self.move(-sign * c, 0)
            q2 = self._see(q0, nudge, grab, radius=0.25)
            if q2 is None:
                continue
            slow, fast = abs(q1[0] - q0[0]) / c, abs(q1[0] - q2[0]) / c
            m_slow = c / reports(c, 0, slow_pace)[0]
            m_fast = c / reports(c, 0, self.PACE)[0]
            if slow > 0 and fast > 0 and m_fast > m_slow:
                a = math.log(fast / slow) / math.log(m_fast / m_slow)
                alphas.append(a)
                self.log(f"calibration speed-up: slow {slow:.5f}/count at {m_slow:.1f}, fast {fast:.5f} at "
                         f"{m_fast:.1f} -> alpha {a:.2f}")
        self.cal.alpha = float(min(1.5, max(0.0, float(np.median(alphas))))) if alphas else 0.45
        say(f"  speed-up: {self.cal.alpha:.2f}" + ("" if alphas else " (couldn't measure; using a typical value)"))

        misses = []
        for tx, ty in ((0.3, 0.55), (0.7, 0.55), (0.3, 0.8), (0.7, 0.8)):
            self.home_pointer()
            self.move_by(tx - self.cal.bx, ty - self.cal.by)
            q = self._see((tx, ty), self.counts_for(0.06 if tx < 0.5 else -0.06, 0), grab, radius=0.18)
            if q is not None:
                misses.append(math.hypot(q[0] - tx, q[1] - ty))
                self.log(f"calibration check ({tx},{ty}): saw ({q[0]:.3f},{q[1]:.3f})")
            else:
                self.log(f"calibration check ({tx},{ty}): pointer not seen")
        miss = float(np.mean(misses)) if misses else cal.error
        self.cal.error = miss
        frame = grab()
        self.cal_size = (frame.shape[1], frame.shape[0])
        self.cal_host = self.host()
        self.save_cal()
        self.home_pointer()
        say(f"Calibrated. Average miss {miss * 100:.1f}% of the screen. Saved {CAL_FILE}")
        return self.cal

    def save_cal(self) -> None:
        payload = json.dumps(asdict(self.cal), indent=2)
        CAL_FILE.parent.mkdir(parents=True, exist_ok=True)
        CAL_FILE.write_text(payload, encoding="utf-8")
        if self.cal_host and self.cal_size:
            path = calibration_path(self.cal_host, self.cal_size[0], self.cal_size[1])
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(payload, encoding="utf-8")
