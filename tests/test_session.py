"""Session discovery, client calls, and start-already-running. No phone."""
import json

import numpy as np

from phone_remote.client import Phone
from phone_remote.control import ControlServer
from phone_remote.frames import FrameSource
from phone_remote.service import start
from phone_remote.session import clear_session, read_session, session_path, write_session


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
        self.calls.append(("tap", x, y, hold))


class _Agent:
    def __init__(self):
        self.mouse = _Mouse()


def test_session_file_round_trip():
    write_session("http://127.0.0.1:8765/?token=abc", pid=42)
    data = read_session()
    assert data is not None
    assert data["token"] == "abc"
    assert data["pid"] == 42
    assert session_path().exists()
    clear_session()
    assert read_session() is None
    assert not session_path().exists()


def test_client_talks_to_the_control_page():
    frames = FrameSource()
    frames._publish(np.full((40, 20, 3), 30, np.uint8), "test")
    agent = _Agent()
    server = ControlServer(agent, frames, port=8771)
    server.start()
    write_session(server.url, pid=1)
    try:
        phone = Phone.connect()
        assert "mouse: connected" in phone.status()
        assert phone.tap(0.2, 0.3) == "tapped"
        assert phone.hold(0.4, 0.5) == "held"
        shot = phone.shot()
        assert shot[:8] == b"\x89PNG\r\n\x1a\n"
        assert agent.mouse.calls == [("tap", 0.2, 0.3, 0.08), ("tap", 0.4, 0.5, 0.9)]
    finally:
        server.stop()
        clear_session()


def test_start_is_a_noop_when_already_running(monkeypatch):
    frames = FrameSource()
    frames._publish(np.full((40, 20, 3), 30, np.uint8), "test")
    server = ControlServer(_Agent(), frames, port=8772)
    server.start()
    write_session(server.url, pid=1)
    launched = []

    def boom(*_args, **_kwargs):
        launched.append(True)
        raise AssertionError("start launched a second PhoneAgent")

    monkeypatch.setattr("phone_remote.service.subprocess.Popen", boom)
    try:
        assert start() == "already running"
        assert launched == []
        saved = json.loads(session_path().read_text(encoding="utf-8"))
        assert saved["url"] == server.url
    finally:
        server.stop()
        clear_session()
