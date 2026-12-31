"""Control page token check. No phone."""
import http.client
import urllib.error
import urllib.request

import numpy as np

from phone_remote.control import ControlServer
from phone_remote.frames import FrameSource


class _Mouse:
    def __init__(self):
        self.seen = (0.5, 0.5)
        self.mark = (0.42, 0.61)

    def status(self):
        return "waiting"

    def problem(self):
        return "iPhone not connected (waiting)"


class _Agent:
    def __init__(self):
        self.mouse = _Mouse()


def test_control_page_requires_the_token():
    frames = FrameSource()
    server = ControlServer(_Agent(), frames, port=8766)
    server.start()
    try:
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{server.port}/", timeout=2)
            raise AssertionError("page opened without a token")
        except urllib.error.HTTPError as e:
            assert e.code == 401
        with urllib.request.urlopen(server.url, timeout=2) as resp:
            body = resp.read().decode("utf-8")
        assert "PhoneAgent" in body
        assert "What the model sees" not in body
        assert "/llm.mjpg" in body
        assert "/frame.mjpg" in body
        assert 'id="view-phone"' in body
        assert 'id="view-model"' in body
        assert 'view-phone").onclick = () => showView(false)' in body
        assert 'view-model").onclick = () => showView(true)' in body
        assert "#frame:hover { outline: 2px solid var(--accent)" in body
        assert "#frame:focus { outline:" not in body
        assert 'id="model"' not in body
        assert "Spotlight" in body
        assert "/open" in body
        assert "/touch" in body
        assert "dragstart" in body
        assert 'draggable="false"' in body
        assert 'tabindex="0"' in body
        assert "phoneHasKeyboard" in body
        assert "keydown" in body
        assert "click, hold, then type" in body
        assert "/hover" in body
        assert "/touch" in body
        assert "/lift" in body
        assert "setInterval" in body
        assert "/wheel" not in body
        assert "aspect-ratio: 498 / 1080" in body
        assert "syncFeedShape" in body
        assert "img.landscape" in body
        assert "bezel.landscape" in body
        assert "Mute audio" in body
        assert "/mute" in body
        assert "/focus" in body
        assert "pointerenter" in body
        assert "pointerleave" in body
        assert ":hover" in body
        assert 'frame.addEventListener("focus"' not in body
        assert resp.status == 200
    finally:
        server.stop()


def test_model_feed_hides_the_ring_until_the_phone_is_focused():
    frames = FrameSource()
    frames._publish(np.full((40, 20, 3), 30, np.uint8), "test")
    server = ControlServer(_Agent(), frames, port=8767)
    server.start()
    try:
        token = server.token
        with urllib.request.urlopen(
            f"http://127.0.0.1:{server.port}/frame.jpg?token={token}", timeout=2
        ) as resp:
            phone = resp.read()
        with urllib.request.urlopen(
            f"http://127.0.0.1:{server.port}/llm.jpg?token={token}", timeout=2
        ) as resp:
            idle = resp.read()
        assert idle[:2] == b"\xff\xd8"
        assert idle == phone
        req = urllib.request.Request(
            f"http://127.0.0.1:{server.port}/focus?token={token}",
            data=b'{"on": true}',
            headers={"X-PhoneAgent-Token": token, "Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=2) as resp:
            assert resp.read() == b"focused"
        with urllib.request.urlopen(
            f"http://127.0.0.1:{server.port}/llm.jpg?token={token}", timeout=2
        ) as resp:
            focused = resp.read()
        assert focused != phone
        assert "ring marks the pointer" in server.status_text()
        assert "x=0.420" in server.status_text()
    finally:
        server.stop()


def test_preview_stream_pushes_the_latest_frame():
    frames = FrameSource()
    frames._publish(np.full((40, 20, 3), 30, np.uint8), "test")
    server = ControlServer(_Agent(), frames, port=8768)
    server.start()
    try:
        conn = http.client.HTTPConnection("127.0.0.1", server.port, timeout=2)
        conn.request("GET", f"/frame.mjpg?token={server.token}")
        resp = conn.getresponse()
        assert resp.status == 200
        assert "multipart/x-mixed-replace" in (resp.getheader("Content-Type") or "")
        chunk = resp.read(256)
        conn.close()
        assert b"phoneagent" in chunk
        assert b"\xff\xd8" in chunk
    finally:
        server.stop()
