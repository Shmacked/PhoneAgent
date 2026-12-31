"""LLM action parsing and the see-act loop. No network and no phone."""
import json

import numpy as np

import phone_remote.llm as llm


class _Mouse:
    def __init__(self):
        self.calls = []

    def tap(self, x, y, hold=0.08, settle=0.2):
        self.calls.append(("tap", x, y, hold))

    def drag(self, x0, y0, x1, y1, secs=0.5):
        self.calls.append(("drag", x0, y0, x1, y1))

    def scroll(self, n):
        self.calls.append(("scroll", n))

    def home(self):
        self.calls.append(("home",))

    def leave(self):
        self.calls.append(("leave",))

    def open_app(self, name):
        self.calls.append(("open", name))


def test_parse_strips_fences_and_clamps():
    action = llm.parse_action('```json\n{"action":"tap","x":2,"y":-0.2}\n```')
    assert action == {"action": "tap", "x": 1.0, "y": 0.0}


def test_parse_rejects_scroll():
    try:
        llm.parse_action('{"action":"scroll","n":-3}')
    except ValueError as e:
        assert "scroll" in str(e)
    else:
        raise AssertionError("scroll was accepted")


def test_parse_rejects_unknown_actions():
    try:
        llm.parse_action('{"action":"pinch"}')
    except ValueError as e:
        assert "pinch" in str(e)
    else:
        raise AssertionError("unknown action was accepted")


def test_env_key_overrides_config(monkeypatch):
    monkeypatch.setattr(
        llm,
        "load_config",
        lambda: {"llm": {"provider": "openai", "base_url": "http://127.0.0.1:11434/v1", "api_key": "file-key", "model": "qwen"}},
    )
    monkeypatch.setenv("PHONEAGENT_LLM_API_KEY", "env-key")
    settings = llm.llm_settings()
    assert settings["api_key"] == "env-key"
    assert settings["base_url"] == "http://127.0.0.1:11434/v1"
    assert settings["model"] == "qwen"


def test_anthropic_uses_its_own_endpoint_when_left_on_the_local_default(monkeypatch):
    monkeypatch.setattr(
        llm,
        "load_config",
        lambda: {"llm": {"provider": "anthropic", "base_url": "http://127.0.0.1:1234/v1", "model": "claude-sonnet-4-5"}},
    )
    assert llm.llm_settings()["base_url"] == "https://api.anthropic.com"


def test_task_taps_then_stops(tmp_path, monkeypatch):
    monkeypatch.setattr(llm, "REMOTE", tmp_path)
    replies = iter([
        '{"action":"tap","x":0.25,"y":0.75}',
        "Sure! ```json\n{\"action\":\"done\",\"message\":\"Clock is open\"}\n```",
    ])

    def complete(settings, instruction, image_b64, history, note):
        assert instruction == "open Clock"
        assert image_b64
        return next(replies)

    mouse = _Mouse()
    img = np.zeros((30, 20, 3), np.uint8)
    result = llm.run_task("open Clock", mouse, lambda: img, complete=complete)
    assert result == "Clock is open"
    assert mouse.calls == [("tap", 0.25, 0.75, 0.08)]
    assert (tmp_path / "shot.png").exists()


def test_parse_type_and_key():
    assert llm.parse_action('{"action":"type","text":"Hi"}') == {"action": "type", "text": "Hi"}
    assert llm.parse_action('{"action":"key","name":"enter"}') == {"action": "key", "name": "enter"}


def test_parse_leave_and_home_exit_the_app():
    assert llm.parse_action('{"action":"leave"}') == {"action": "leave"}
    assert llm.parse_action('{"action":"home"}') == {"action": "leave"}


def test_parse_open_app():
    assert llm.parse_action('{"action":"open","name":"Settings"}') == {"action": "open", "name": "Settings"}


def test_parse_hold_defaults_to_a_long_press():
    action = llm.parse_action('{"action":"hold","x":0.4,"y":0.3}')
    assert action == {"action": "hold", "x": 0.4, "y": 0.3, "seconds": 0.9}


def test_hold_asks_the_mouse_to_keep_contact():
    mouse = _Mouse()
    assert llm.execute(mouse, {"action": "hold", "x": 0.4, "y": 0.3, "seconds": 0.9}) == "held 0.400,0.300"
    assert mouse.calls == [("tap", 0.4, 0.3, 0.9)]


def test_leave_asks_the_mouse_to_exit_the_app():
    mouse = _Mouse()
    assert llm.execute(mouse, {"action": "leave"}) == "left the app"
    assert mouse.calls == [("leave",)]


def test_repeated_unchanged_action_stops(tmp_path, monkeypatch):
    monkeypatch.setattr(llm, "REMOTE", tmp_path)
    replies = iter([
        '{"action":"tap","x":0.2,"y":0.2}',
        '{"action":"tap","x":0.2,"y":0.2}',
        '{"action":"done","message":"should not get here"}',
    ])

    def complete(settings, instruction, image_b64, history, note):
        return next(replies)

    mouse = _Mouse()
    img = np.zeros((8, 8, 3), np.uint8)
    result = llm.run_task("tap", mouse, lambda: img, complete=complete)
    assert result.startswith("stopped:")
    assert mouse.calls == [("tap", 0.2, 0.2, 0.08), ("tap", 0.2, 0.2, 0.08)]


def test_invalid_reply_is_sent_back_once(tmp_path, monkeypatch):
    monkeypatch.setattr(llm, "REMOTE", tmp_path)
    notes = []

    def complete(settings, instruction, image_b64, history, note):
        notes.append(note)
        if "Rejected" not in note:
            return "I will tap the icon"
        return json.dumps({"action": "done", "message": "ok"})

    result = llm.run_task("look", _Mouse(), lambda: np.zeros((8, 8, 3), np.uint8), complete=complete)
    assert result == "ok"
    assert "not confirmed" in notes[0]
    assert "Rejected" in notes[1]


def test_model_frame_marks_a_confirmed_pointer():
    img = np.zeros((40, 20, 3), np.uint8)
    mouse = _Mouse()
    mouse.seen = (0.5, 0.5)
    seen_images = []

    def complete(settings, instruction, image_b64, history, note):
        seen_images.append(image_b64)
        assert "ring marks the pointer" in note
        assert "inverse of the pixels" in note
        assert "x=0.500" in note
        return json.dumps({"action": "done", "message": "seen"})

    result = llm.run_task("look", mouse, lambda: img, complete=complete)
    assert result == "seen"
    assert seen_images
    assert img.sum() == 0
