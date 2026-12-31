"""Stdlib client for a running PhoneAgent. Other projects can import this alone."""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

from .session import read_session
from . import service


class PhoneError(RuntimeError):
    pass


class Phone:
    """Drive the iPhone through the local PhoneAgent HTTP API."""

    def __init__(self, url: str, token: str = ""):
        parsed = urlparse(url)
        self.url = url
        self.token = token or (parsed.query.split("token=", 1)[1] if "token=" in parsed.query else "")
        self.base = f"{parsed.scheme}://{parsed.netloc}"

    @classmethod
    def connect(cls) -> "Phone":
        session = read_session()
        if not session or not session.get("url"):
            raise PhoneError("PhoneAgent is not running. Start it with Start PhoneAgent.bat.")
        return cls(str(session["url"]), str(session.get("token") or ""))

    @classmethod
    def start(cls, timeout: float = 45.0) -> "Phone":
        service.start(timeout=timeout)
        return cls.connect()

    @classmethod
    def stop(cls) -> str:
        return service.stop()

    def status(self) -> str:
        return self._request("GET", "/status").decode("utf-8")

    def shot(self, path: str | Path | None = None) -> bytes:
        data = self._request("GET", "/shot.png", timeout=5)
        if path is not None:
            dest = Path(path)
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
        return data

    def tap(self, x: float, y: float, hold: float = 0.08) -> str:
        return self._act("/tap", {"x": x, "y": y, "hold": hold})

    def hold(self, x: float, y: float, hold: float = 0.9) -> str:
        return self.tap(x, y, hold=hold)

    def drag(self, x0: float, y0: float, x1: float, y1: float, secs: float = 0.5) -> str:
        return self._act("/drag", {"x0": x0, "y0": y0, "x1": x1, "y1": y1, "secs": secs})

    def move(self, x: float, y: float) -> str:
        return self._act("/move", {"x": x, "y": y})

    def type(self, text: str) -> str:
        return self._act("/type", {"text": text})

    def key(self, name: str) -> str:
        return self._act("/key", {"name": name})

    def open(self, name: str) -> str:
        return self._act("/open", {"name": name})

    def leave(self) -> str:
        return self._act("/leave")

    def scroll(self, n: int, x: float | None = None, y: float | None = None) -> str:
        payload: dict = {"n": n}
        if x is not None:
            payload["x"] = x
        if y is not None:
            payload["y"] = y
        return self._act("/scroll", payload)

    def wheel(self, n: int, x: float | None = None, y: float | None = None) -> str:
        payload: dict = {"n": n}
        if x is not None:
            payload["x"] = x
        if y is not None:
            payload["y"] = y
        return self._act("/wheel", payload)

    def _act(self, path: str, payload: dict | None = None) -> str:
        return self._request("POST", path, payload or {}).decode("utf-8")

    def _request(self, method: str, path: str, payload: dict | None = None, timeout: float = 30) -> bytes:
        target = f"{self.base}{path}?token={self.token}"
        headers = {"X-PhoneAgent-Token": self.token}
        body = None
        if payload is not None:
            body = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(target, data=body, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "replace")
            raise PhoneError(detail or f"HTTP {e.code}") from e
        except urllib.error.URLError as e:
            raise PhoneError(f"PhoneAgent is not reachable: {e.reason}") from e
