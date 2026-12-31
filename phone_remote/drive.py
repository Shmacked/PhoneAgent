"""Send phone commands to the running PhoneAgent control server.

When the app is already running, a second process must not move the pointer
itself. This module talks to the local control page, waits for the action, and
writes data/remote/shot.png so a coding session can look at the result.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

from .paths import REMOTE
from .session import read_session


def control_url() -> str | None:
    session = read_session()
    if session and session.get("url"):
        return str(session["url"])
    path = REMOTE / "control.url"
    try:
        url = path.read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return url or None


def available() -> bool:
    url = control_url()
    if not url:
        return False
    try:
        _request("GET", "/status", timeout=1.5)
        return True
    except Exception:
        return False


def status_text() -> str:
    return _request("GET", "/status").decode("utf-8")


def save_shot(path: Path | None = None) -> Path:
    dest = path or (REMOTE / "shot.png")
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(_request("GET", "/shot.png", timeout=5))
    return dest


def act(path: str, payload: dict | None = None, timeout: float = 60) -> str:
    body = json.dumps(payload or {}).encode("utf-8")
    text = _request("POST", path, body, timeout=timeout).decode("utf-8")
    if path != "/do":
        try:
            save_shot()
        except Exception:
            pass
    return text


def _request(method: str, path: str, body: bytes | None = None, timeout: float = 30) -> bytes:
    url = control_url()
    if not url:
        raise RuntimeError("PhoneAgent is not running. Start it with Start PhoneAgent.bat.")
    parsed = urlparse(url)
    token = ""
    session = read_session()
    if session and session.get("token"):
        token = str(session["token"])
    elif parsed.query.startswith("token="):
        token = parsed.query.split("=", 1)[1]
    target = f"{parsed.scheme}://{parsed.netloc}{path}?token={token}"
    headers = {"X-PhoneAgent-Token": token}
    if body is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(target, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read()
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")
        raise RuntimeError(detail or f"HTTP {e.code}") from e
    except urllib.error.URLError as e:
        raise RuntimeError(f"PhoneAgent control page is not reachable: {e.reason}") from e
