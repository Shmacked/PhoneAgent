"""Drive commands against a local control server. No phone."""
import json
import urllib.request

import numpy as np

from phone_remote.control import ControlServer
from phone_remote.drive import act, available, save_shot, status_text
from phone_remote.frames import FrameSource
from phone_remote.paths import REMOTE


class _Mouse:
    def __init__(self):
        self.seen = (0.5, 0.5)
        self.mark = (0.42, 0.61)
        self.calls = []

    def status(self):
        return "connected"

    def problem(self):
        return None

    def tap(self, x, y, hold=0.08, settle=0.2):
        self.calls.append(("tap", x, y))

    def key(self, name):
        self.calls.append(("key", name))

    def open_app(self, name):
        self.calls.append(("open", name))

    def type_text(self, text):
        self.calls.append(("type", text))


class _Agent:
    def __init__(self):
        self.mouse = _Mouse()


def test_drive_talks_to_the_running_control_page(tmp_path, monkeypatch):
    frames = FrameSource()
    frames._publish(np.full((40, 20, 3), 30, np.uint8), "test")
    agent = _Agent()
    server = ControlServer(agent, frames, port=8769)
    server.start()
    monkeypatch.setattr("phone_remote.drive.REMOTE", tmp_path)
    (tmp_path / "control.url").write_text(server.url + "\n", encoding="utf-8")
    try:
        assert available()
        assert "mouse: connected" in status_text()
        assert act("/key", {"name": "spotlight"}) == "pressed spotlight"
        assert act("/open", {"name": "Settings"}) == "opened Settings"
        assert act("/type", {"text": "hi"}) == "typed"
        shot = save_shot(tmp_path / "shot.png")
        assert shot.exists() and shot.stat().st_size > 0
        assert agent.mouse.calls == [("key", "spotlight"), ("open", "Settings"), ("type", "hi")]
        with urllib.request.urlopen(server.url.replace("/?", "/shot.png?"), timeout=2) as resp:
            body = resp.read()
        assert body[:8] == b"\x89PNG\r\n\x1a\n"
    finally:
        server.stop()
