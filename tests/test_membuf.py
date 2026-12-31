"""Memory frame buffer layout. No receiver and no phone."""
import struct

import numpy as np

from phone_remote.membuf import HEADER, MAGIC, read_frame


def _write(path, image, frame, seq=2):
    height, width = image.shape[:2]
    stride = width * 3
    blob = bytearray(HEADER + stride * height)
    blob[:8] = MAGIC
    struct.pack_into("<IIII", blob, 8, width, height, stride, 1)
    struct.pack_into("<Q", blob, 24, frame)
    struct.pack_into("<I", blob, 40, stride * height)
    struct.pack_into("<I", blob, 44, seq)
    blob[HEADER:] = image.tobytes()
    path.write_bytes(blob)


def test_reads_a_stable_bgr_frame(tmp_path):
    path = tmp_path / "frames.bin"
    image = np.zeros((4, 3, 3), np.uint8)
    image[1, 2] = (9, 8, 7)
    _write(path, image, 5)
    got = read_frame(path)
    assert got is not None
    frame, number = got
    assert number == 5
    assert frame.shape == (4, 3, 3)
    assert tuple(int(v) for v in frame[1, 2]) == (9, 8, 7)


def test_empty_buffer_is_not_an_error(tmp_path):
    path = tmp_path / "frames.bin"
    path.write_bytes(b"")
    assert read_frame(path) is None


def test_rejects_a_buffer_that_is_being_written(tmp_path):
    path = tmp_path / "frames.bin"
    image = np.zeros((2, 2, 3), np.uint8)
    _write(path, image, 1, seq=3)
    assert read_frame(path) is None
