"""Mute toggle against a fake playback session. No phone."""
import phone_remote.audio as audio


def test_toggle_mutes_then_unmutes(monkeypatch):
    state = {"muted": False}

    monkeypatch.setattr(audio, "_session_mutes", lambda: [state["muted"]])

    def setter(mute: bool) -> int:
        state["muted"] = mute
        return 1

    monkeypatch.setattr(audio, "_set_session_mutes", setter)
    assert audio.toggle() is True
    assert state["muted"] is True
    assert audio.toggle() is False
    assert state["muted"] is False


def test_mute_needs_a_playback_session(monkeypatch):
    monkeypatch.setattr(audio, "_session_mutes", lambda: [])
    try:
        audio.muted()
    except audio.AudioError as e:
        assert "session" in str(e)
    else:
        raise AssertionError("missing session was accepted")
