"""Receiver launch command. No phone."""
from pathlib import Path

from phone_remote.app import audio_sink, receiver_command, stop_pointer
from phone_remote.mouse import MouseError
from phone_remote.service import stop


def test_receiver_plays_mirrored_audio():
    cmd = receiver_command(Path("uxplay.exe"), "PhoneAgent")
    assert "-as" in cmd
    sink = cmd[cmd.index("-as") + 1]
    assert sink == audio_sink()
    assert sink != "0"
    assert "wasapisink" not in sink or sink.startswith("wasapi2sink")
    assert cmd[cmd.index("-s") + 1] == "498x1080"


class _Mouse:
    def __init__(self, status="connected"):
        self._status = status
        self.commands = []

    def status(self):
        return self._status

    def cmd(self, line, timeout=3):
        self.commands.append(line)
        if line == "quit":
            self._status = "not-running"
            return "ok"
        raise MouseError("unexpected")

    def close(self):
        pass


def test_stop_pointer_quits_phone_mouse(monkeypatch):
    mouse = _Mouse()
    monkeypatch.setattr("phone_remote.mouse.PhoneMouse", lambda: mouse)
    monkeypatch.setattr("phone_remote.app.subprocess.run", lambda *args, **kwargs: None)
    monkeypatch.setattr("phone_remote.app.time.sleep", lambda _secs: None)
    assert stop_pointer() is True
    assert mouse.commands == ["quit"]
    assert mouse.status() == "not-running"


def test_service_stop_disconnects_phone_mouse(monkeypatch):
    called = []
    monkeypatch.setattr("phone_remote.service.read_session", lambda: None)
    monkeypatch.setattr("phone_remote.service._app_pids", lambda: [])
    monkeypatch.setattr("phone_remote.service._receiver_pids", lambda: [])
    monkeypatch.setattr("phone_remote.service.clear_session", lambda: None)
    monkeypatch.setattr("phone_remote.app.stop_pointer", lambda: called.append(True) or True)
    assert stop() == "stopped"
    assert called == [True]
