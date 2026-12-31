"""PhoneAgent MCP server. No phone."""
import base64
import json
from io import BytesIO

from phone_remote.mcp_server import TOOLS, _read_message, _write_message, call_tool, handle


def test_initialize_and_list_tools():
    init = handle({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}})
    assert init["result"]["serverInfo"]["name"] == "phoneagent"
    listed = handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    names = [tool["name"] for tool in listed["result"]["tools"]]
    assert names == [tool["name"] for tool in TOOLS]
    assert "phone_shot" in names
    assert "phone_tap" in names
    assert handle({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None


def test_shot_returns_an_image(monkeypatch):
    png = b"\x89PNG\r\n\x1a\nfake"

    class _Phone:
        def shot(self):
            return png

    monkeypatch.setattr("phone_remote.mcp_server._phone", lambda: _Phone())
    result = call_tool("phone_shot")
    image = next(item for item in result["content"] if item["type"] == "image")
    assert image["mimeType"] == "image/png"
    assert base64.b64decode(image["data"]) == png


def test_stdio_round_trip():
    outgoing = BytesIO()
    _write_message(outgoing, {"jsonrpc": "2.0", "id": 1, "method": "ping"})
    incoming = BytesIO(outgoing.getvalue())
    message = _read_message(incoming)
    assert message["method"] == "ping"
    reply = handle(message)
    assert reply["result"] == {}
    encoded = json.dumps(reply)
    assert "jsonrpc" in encoded
