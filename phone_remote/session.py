"""Well-known PhoneAgent session file so other apps can find the running service."""
from __future__ import annotations

import json
import os
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .paths import REMOTE, ROOT

SESSION_ENV = "PHONEAGENT_SESSION"


def session_path() -> Path:
    raw = os.environ.get(SESSION_ENV, "").strip()
    if raw:
        return Path(raw)
    local = os.environ.get("LOCALAPPDATA", "").strip()
    if local:
        return Path(local) / "PhoneAgent" / "session.json"
    return Path.home() / ".phoneagent" / "session.json"


def write_session(url: str, pid: int | None = None, root: Path | None = None) -> Path:
    parsed = urlparse(url)
    token = (parse_qs(parsed.query).get("token") or [""])[0]
    payload = {
        "url": url,
        "token": token,
        "pid": int(pid if pid is not None else os.getpid()),
        "root": str(root or ROOT),
        "port": parsed.port or 8765,
    }
    path = session_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return path


def read_session() -> dict | None:
    path = session_path()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = None
    if isinstance(data, dict) and data.get("url"):
        return data
    if os.environ.get(SESSION_ENV, "").strip():
        return None
    try:
        url = (REMOTE / "control.url").read_text(encoding="utf-8").strip()
    except OSError:
        return None
    if not url:
        return None
    parsed = urlparse(url)
    return {
        "url": url,
        "token": (parse_qs(parsed.query).get("token") or [""])[0],
        "pid": None,
        "root": str(ROOT),
        "port": parsed.port or 8765,
    }


def clear_session() -> None:
    path = session_path()
    try:
        path.unlink()
    except OSError:
        pass
