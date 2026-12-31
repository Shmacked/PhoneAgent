"""Latest phone frame, read from the receiver's memory buffer.

The receiver decodes the AirPlay stream and writes BGR pixels into that buffer.
Window capture stays only when frame_source is set to window.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import threading
import time
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from .membuf import read_frame
from .paths import DATA, load_config
from .screen import crop_phone, find_mirror, grab

RTP_FRESH = 2.0
RING = 8


@dataclass
class Frame:
    image: np.ndarray
    number: int
    time: float
    source: str


class FrameSource:
    def __init__(self, title: str | None = None):
        cfg = load_config()
        self.title = title or cfg.get("mirror_title")
        self.port = int(cfg.get("frame_port") or 5004)
        self.prefer = str(cfg.get("frame_source") or "memory").strip().lower()
        raw = str(cfg.get("frame_buffer") or "").strip()
        self.buffer = Path(raw) if raw else (DATA / "frames.bin")
        self._lock = threading.Lock()
        self._latest: Frame | None = None
        self._ring: list[Frame] = []
        self._number = 0
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._proc: subprocess.Popen | None = None
        self._rtp_at = 0.0

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        if self.prefer == "rtp":
            self._start_decoder()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        proc = self._proc
        self._proc = None
        if proc and proc.poll() is None:
            proc.terminate()

    def latest(self) -> Frame | None:
        with self._lock:
            return self._latest

    def previous(self) -> Frame | None:
        with self._lock:
            if len(self._ring) < 2:
                return None
            return self._ring[-2]

    def grab(self) -> np.ndarray:
        frame = self.latest()
        if frame is None and self.prefer == "window":
            frame = self._capture_window()
            if frame is None:
                raise LookupError("No mirror frame yet. Start Screen Mirroring, then try again.")
        elif frame is None:
            raise LookupError("No phone frame in memory yet. Start Screen Mirroring to this app, then try again.")
            self._publish(frame.image, frame.source)
            frame = self.latest()
        assert frame is not None
        return frame.image

    def wait_settled(self, timeout: float = 2.5, still: float = 0.35) -> np.ndarray:
        """Return a frame after the picture has stopped changing, or when timeout ends."""
        deadline = time.monotonic() + timeout
        last = self.grab()
        stable_since = time.monotonic()
        while time.monotonic() < deadline:
            time.sleep(0.05)
            cur = self.grab()
            if _changed(last, cur):
                last = cur
                stable_since = time.monotonic()
            elif time.monotonic() - stable_since >= still:
                return cur
            last = cur
        return last

    def _loop(self) -> None:
        last_number = 0
        while not self._stop.is_set():
            if self.prefer == "memory":
                try:
                    got = read_frame(self.buffer)
                except (OSError, ValueError):
                    got = None
                if got is not None and got[1] != last_number:
                    last_number = got[1]
                    self._publish(crop_phone(got[0]), "memory")
                time.sleep(0.008)
                continue
            if self._rtp_fresh():
                time.sleep(0.03)
                continue
            if self.prefer == "window":
                frame = self._capture_window()
                if frame is not None:
                    self._publish(frame.image, "window")
            time.sleep(0.05)

    def _rtp_fresh(self) -> bool:
        return (time.monotonic() - self._rtp_at) < RTP_FRESH

    def _publish(self, image: np.ndarray, source: str) -> None:
        with self._lock:
            self._number += 1
            frame = Frame(image, self._number, time.monotonic(), source)
            self._latest = frame
            self._ring.append(frame)
            if len(self._ring) > RING:
                self._ring = self._ring[-RING:]

    def _capture_window(self) -> Frame | None:
        try:
            image = grab(find_mirror(self.title), phone=True)
        except LookupError:
            return None
        return Frame(image, 0, time.monotonic(), "window")

    def _start_decoder(self) -> None:
        gst = _gst_launch()
        if not gst:
            return
        env = os.environ.copy()
        bindir = str(Path(gst).parent)
        env["PATH"] = bindir + os.pathsep + env.get("PATH", "")
        plugin = Path(gst).resolve().parents[1] / "lib" / "gstreamer-1.0"
        if plugin.is_dir():
            env["GST_PLUGIN_PATH"] = str(plugin)
        caps = "application/x-rtp,media=video,clock-rate=90000,encoding-name=H264,payload=96"
        cmd = [
            gst, "-q",
            "udpsrc", f"port={self.port}", f"caps={caps}",
            "!", "rtph264depay", "!", "h264parse", "!", "avdec_h264",
            "!", "videoconvert", "!", "video/x-raw,format=BGR",
            "!", "jpegenc", "!", "fdsink", "fd=1", "sync=false",
        ]
        try:
            self._proc = subprocess.Popen(
                cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env,
            )
        except OSError:
            self._proc = None
            return
        threading.Thread(target=self._read_jpegs, daemon=True).start()

    def _read_jpegs(self) -> None:
        proc = self._proc
        if proc is None or proc.stdout is None:
            return
        buf = b""
        while not self._stop.is_set():
            chunk = proc.stdout.read(4096)
            if not chunk:
                break
            buf += chunk
            while True:
                start = buf.find(b"\xff\xd8")
                end = buf.find(b"\xff\xd9", start + 2) if start >= 0 else -1
                if start < 0 or end < 0:
                    if start > 0:
                        buf = buf[start:]
                    elif len(buf) > 2_000_000:
                        buf = buf[-4:]
                    break
                jpg = buf[start : end + 2]
                buf = buf[end + 2 :]
                image = cv2.imdecode(np.frombuffer(jpg, dtype=np.uint8), cv2.IMREAD_COLOR)
                if image is None:
                    continue
                self._rtp_at = time.monotonic()
                self._publish(crop_phone(image), "rtp")


_SOURCE: FrameSource | None = None


def start_frames(title: str | None = None) -> FrameSource:
    global _SOURCE
    if _SOURCE is None:
        _SOURCE = FrameSource(title)
        _SOURCE.start()
    return _SOURCE


def current() -> FrameSource | None:
    return _SOURCE


def latest_phone() -> np.ndarray | None:
    if _SOURCE is None:
        return None
    frame = _SOURCE.latest()
    return None if frame is None else frame.image


def _changed(a: np.ndarray, b: np.ndarray) -> bool:
    if a.shape != b.shape:
        return True
    diff = cv2.absdiff(a, b)
    return float(diff.mean()) > 1.5


def _gst_launch() -> str | None:
    cfg = load_config()
    candidates = []
    exe = str(cfg.get("uxplay_exe") or "").strip()
    if exe:
        candidates.append(str(Path(exe).with_name("gst-launch-1.0.exe")))
        candidates.append(str(Path(exe).with_name("gst-launch-1.0")))
    candidates.append(r"C:\msys64\ucrt64\bin\gst-launch-1.0.exe")
    found = shutil.which("gst-launch-1.0")
    if found:
        candidates.append(found)
    for path in candidates:
        if path and Path(path).is_file():
            return path
    return None
