"""Read the latest phone frame from the receiver's memory-mapped buffer."""
from __future__ import annotations

import mmap
import struct
import time
from pathlib import Path

import numpy as np

MAGIC = b"PAFRM001"
HEADER = 64
FORMAT_BGR = 1


def read_frame(path: Path) -> tuple[np.ndarray, int] | None:
    """Return (BGR image, frame number) or None if no stable frame is present."""
    try:
        size = path.stat().st_size
    except OSError:
        return None
    if size < HEADER:
        return None
    try:
        handle = path.open("rb")
    except OSError:
        return None
    with handle:
        try:
            mapped = mmap.mmap(handle.fileno(), 0, access=mmap.ACCESS_READ)
        except (OSError, ValueError):
            return None
        with mapped:
            for _ in range(8):
                seq1 = struct.unpack_from("<I", mapped, 44)[0]
                if seq1 & 1:
                    time.sleep(0.001)
                    continue
                if mapped[:8] != MAGIC:
                    return None
                width, height, stride, fmt = struct.unpack_from("<IIII", mapped, 8)
                frame = struct.unpack_from("<Q", mapped, 24)[0]
                nbytes = struct.unpack_from("<I", mapped, 40)[0]
                if fmt != FORMAT_BGR or width <= 0 or height <= 0 or stride < width * 3:
                    return None
                if HEADER + nbytes > len(mapped) or nbytes < stride * height:
                    return None
                raw = mapped[HEADER : HEADER + stride * height]
                seq2 = struct.unpack_from("<I", mapped, 44)[0]
                if seq1 != seq2 or seq2 & 1:
                    continue
                image = np.frombuffer(raw, dtype=np.uint8).reshape(height, stride)[:, : width * 3]
                image = image.reshape(height, width, 3).copy()
                return image, int(frame)
    return None
