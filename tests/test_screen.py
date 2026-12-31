"""Window matching. No display required."""
import phone_remote.screen as screen


WMCTRL = """
0x0460000b  0 100 40 390 844 desk UxPlay
0x0460000c  0 10 10 800 600 desk Some other window
0x0460000d  0 -12000 -12000 100 100 desk Hidden UxPlay
"""


def test_parse_wmctrl_keeps_titles_with_spaces():
    found = screen.parse_wmctrl(WMCTRL)
    titles = [item.title for item in found]
    assert titles == ["UxPlay", "Some other window", "Hidden UxPlay"]
    assert found[0].left == 100 and found[0].width == 390 and found[0].height == 844
    assert found[2].isMinimized


def test_crop_keeps_portrait_and_landscape_phone_frames():
    import numpy as np

    portrait = np.zeros((1562, 720, 3), np.uint8)
    landscape = np.zeros((720, 1562, 3), np.uint8)
    assert screen.crop_phone(portrait).shape[:2] == (1561, 720)
    assert screen.crop_phone(landscape).shape[:2] == (720, 1561)


def test_crop_cuts_letterbox_in_both_orientations():
    import numpy as np

    portrait_canvas = np.zeros((1600, 720, 3), np.uint8)
    landscape_canvas = np.zeros((720, 1600, 3), np.uint8)
    portrait = screen.crop_phone(portrait_canvas)
    landscape = screen.crop_phone(landscape_canvas)
    assert portrait.shape[0] > portrait.shape[1]
    assert landscape.shape[1] > landscape.shape[0]
    assert portrait.shape[0] == 1561
    assert landscape.shape[1] == 1561


def test_find_mirror_falls_through_to_uxplay(monkeypatch):
    monkeypatch.setattr(
        screen,
        "_all_windows",
        lambda: screen.parse_wmctrl(WMCTRL),
    )
    monkeypatch.setattr(
        screen,
        "load_config",
        lambda: {"mirror_title": "Direct3D12 Renderer", "airplay_name": "PhoneAgent"},
    )
    region = screen.find_mirror("Direct3D12 Renderer")
    assert (region.left, region.top, region.width, region.height) == (100, 40, 390, 844)
