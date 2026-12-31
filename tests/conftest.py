"""Keep tests off the live PhoneAgent session file."""
import pytest


@pytest.fixture(autouse=True)
def isolate_session(tmp_path, monkeypatch):
    monkeypatch.setenv("PHONEAGENT_SESSION", str(tmp_path / "session.json"))
