"""Local MCP server so Cursor can see and drive the iPhone through PhoneAgent."""
from __future__ import annotations

import base64
import json
import sys
from typing import Any, Callable

from .client import Phone, PhoneError

PROTOCOL = "2024-11-05"
SERVER_NAME = "phoneagent"
SERVER_VERSION = "0.1.0"

TOOLS: list[dict[str, Any]] = [
    {
        "name": "phone_status",
        "description": "Report whether PhoneAgent is running and whether the iPhone picture and Phone Mouse are connected.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "phone_start",
        "description": "Start PhoneAgent if it is not already running. Does not start a second pointer process.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "phone_stop",
        "description": "Stop PhoneAgent, the AirPlay receiver, and Phone Mouse.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "phone_shot",
        "description": "Capture the current iPhone picture and return it as an image. Coordinates for later taps are fractions of this picture.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "phone_tap",
        "description": "Tap the iPhone at fractions of the cropped phone picture. (0, 0) is top-left, (1, 1) is bottom-right.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "x": {"type": "number", "description": "Horizontal fraction from 0 to 1"},
                "y": {"type": "number", "description": "Vertical fraction from 0 to 1"},
                "hold": {"type": "number", "description": "Seconds to keep the finger down. Default 0.08. Use 0.9 to open the Home Screen app menu."},
            },
            "required": ["x", "y"],
        },
    },
    {
        "name": "phone_hold",
        "description": "Press and hold the iPhone at fractions of the phone picture, long enough to open the Home Screen app menu.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "x": {"type": "number"},
                "y": {"type": "number"},
            },
            "required": ["x", "y"],
        },
    },
    {
        "name": "phone_drag",
        "description": "Drag on the iPhone from one fractional point to another.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "x0": {"type": "number"},
                "y0": {"type": "number"},
                "x1": {"type": "number"},
                "y1": {"type": "number"},
                "secs": {"type": "number", "description": "Drag duration in seconds. Default 0.5."},
            },
            "required": ["x0", "y0", "x1", "y1"],
        },
    },
    {
        "name": "phone_move",
        "description": "Move the Phone Mouse pointer to fractions of the phone picture without tapping.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "x": {"type": "number"},
                "y": {"type": "number"},
            },
            "required": ["x", "y"],
        },
    },
    {
        "name": "phone_type",
        "description": "Type text on the iPhone. The hardware keyboard layout must be US.",
        "inputSchema": {
            "type": "object",
            "properties": {"text": {"type": "string"}},
            "required": ["text"],
        },
    },
    {
        "name": "phone_key",
        "description": "Send a named key or shortcut, such as enter, spotlight, leave, copy, or command-shift-z.",
        "inputSchema": {
            "type": "object",
            "properties": {"name": {"type": "string"}},
            "required": ["name"],
        },
    },
    {
        "name": "phone_open",
        "description": "Open an iPhone app by name through Spotlight.",
        "inputSchema": {
            "type": "object",
            "properties": {"name": {"type": "string"}},
            "required": ["name"],
        },
    },
    {
        "name": "phone_leave",
        "description": "Leave the current iPhone app and go to the Home Screen.",
        "inputSchema": {"type": "object", "properties": {}},
    },
]


def _phone() -> Phone:
    try:
        return Phone.connect()
    except PhoneError:
        return Phone.start()


def _text(text: str, *, error: bool = False) -> dict[str, Any]:
    result: dict[str, Any] = {"content": [{"type": "text", "text": text}]}
    if error:
        result["isError"] = True
    return result


def _shot() -> dict[str, Any]:
    png = _phone().shot()
    return {
        "content": [
            {"type": "text", "text": "Current iPhone picture. Tap coordinates are fractions of this image."},
            {"type": "image", "data": base64.b64encode(png).decode("ascii"), "mimeType": "image/png"},
        ]
    }


def call_tool(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    args = arguments or {}
    try:
        if name == "phone_status":
            try:
                return _text(Phone.connect().status())
            except PhoneError:
                from .service import status

                return _text(status())
        if name == "phone_start":
            return _text(Phone.start().status())
        if name == "phone_stop":
            return _text(Phone.stop())
        if name == "phone_shot":
            return _shot()
        phone = _phone()
        if name == "phone_tap":
            hold = float(args["hold"]) if "hold" in args else 0.08
            return _text(phone.tap(float(args["x"]), float(args["y"]), hold=hold))
        if name == "phone_hold":
            return _text(phone.hold(float(args["x"]), float(args["y"])))
        if name == "phone_drag":
            secs = float(args["secs"]) if "secs" in args else 0.5
            return _text(phone.drag(float(args["x0"]), float(args["y0"]), float(args["x1"]), float(args["y1"]), secs=secs))
        if name == "phone_move":
            return _text(phone.move(float(args["x"]), float(args["y"])))
        if name == "phone_type":
            return _text(phone.type(str(args["text"])))
        if name == "phone_key":
            return _text(phone.key(str(args["name"])))
        if name == "phone_open":
            return _text(phone.open(str(args["name"])))
        if name == "phone_leave":
            return _text(phone.leave())
        return _text(f"unknown tool {name}", error=True)
    except (PhoneError, KeyError, TypeError, ValueError, RuntimeError) as e:
        return _text(str(e), error=True)


def handle(message: dict[str, Any]) -> dict[str, Any] | None:
    method = message.get("method")
    msg_id = message.get("id")
    if method is None or msg_id is None:
        return None
    if method == "initialize":
        version = str((message.get("params") or {}).get("protocolVersion") or PROTOCOL)
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": {
                "protocolVersion": version,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
            },
        }
    if method == "ping":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {"tools": TOOLS}}
    if method == "tools/call":
        params = message.get("params") or {}
        result = call_tool(str(params.get("name") or ""), params.get("arguments") or {})
        return {"jsonrpc": "2.0", "id": msg_id, "result": result}
    return {
        "jsonrpc": "2.0",
        "id": msg_id,
        "error": {"code": -32601, "message": f"Method not found: {method}"},
    }


def _read_message(stdin) -> dict[str, Any] | None:
    header = b""
    while True:
        line = stdin.readline()
        if not line:
            return None
        if line in (b"\r\n", b"\n"):
            break
        if line.lstrip().startswith(b"{"):
            return json.loads(line.decode("utf-8"))
        header += line
    length = 0
    for raw in header.decode("ascii", "replace").splitlines():
        if raw.lower().startswith("content-length:"):
            length = int(raw.split(":", 1)[1].strip())
    if length <= 0:
        return None
    body = stdin.read(length)
    if not body:
        return None
    return json.loads(body.decode("utf-8"))


def _write_message(stdout, message: dict[str, Any]) -> None:
    body = json.dumps(message, ensure_ascii=False).encode("utf-8")
    stdout.write(f"Content-Length: {len(body)}\r\n\r\n".encode("ascii") + body)
    stdout.flush()


def serve(stdin=None, stdout=None, reader: Callable | None = None) -> None:
    stdin = stdin or sys.stdin.buffer
    stdout = stdout or sys.stdout.buffer
    read = reader or _read_message
    while True:
        try:
            message = read(stdin)
        except (json.JSONDecodeError, ValueError) as e:
            _write_message(stdout, {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": str(e)}})
            continue
        if message is None:
            return
        reply = handle(message)
        if reply is not None:
            _write_message(stdout, reply)


def main() -> int:
    serve()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
