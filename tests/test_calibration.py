"""Per-phone calibration paths. No phone."""
from phone_remote.mouse import CAL_FILE, calibration_path


def test_calibration_path_uses_host_and_frame_size():
    path = calibration_path("AA:BB:CC:DD:EE:FF", 390, 844)
    assert path.name == "AABBCCDDEEFF_390x844.json"
    assert path.parent.name == "cal"


def test_calibration_path_falls_back_without_a_host():
    assert calibration_path(None, 390, 844) == CAL_FILE
