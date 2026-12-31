"""Frame settling and change detection. No phone and no decoder."""
import numpy as np

from phone_remote.frames import FrameSource, _changed


def test_identical_frames_are_unchanged():
    img = np.zeros((12, 8, 3), np.uint8)
    assert not _changed(img, img.copy())


def test_different_frames_are_changed():
    a = np.zeros((12, 8, 3), np.uint8)
    b = a.copy()
    b[3, 3] = 255
    assert _changed(a, b)


def test_wait_settled_returns_the_stable_frame():
    source = FrameSource()
    img = np.full((10, 6, 3), 40, np.uint8)
    source._publish(img, "test")
    source.grab = lambda: source.latest().image
    got = source.wait_settled(timeout=1.0, still=0.1)
    assert got.shape == img.shape
    assert int(got[0, 0, 0]) == 40
