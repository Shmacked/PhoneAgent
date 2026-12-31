"""Start, stop, and describe the local PhoneAgent service."""
from __future__ import annotations

import os
import subprocess
import sys
import time
import urllib.error
import urllib.request

from .paths import DATA, ROOT
from .session import clear_session, read_session

APP_LOG = DATA / "app.log"
CREATE_NO_WINDOW = 0x08000000
CREATE_NEW_PROCESS_GROUP = 0x00000200


def python_exe() -> str:
    venv = ROOT / ".venv" / "Scripts" / "python.exe"
    if venv.is_file():
        return str(venv)
    venv = ROOT / ".venv" / "bin" / "python"
    if venv.is_file():
        return str(venv)
    return sys.executable


def pid_alive(pid: int | None) -> bool:
    if not pid:
        return False
    if sys.platform == "win32":
        import ctypes

        handle = ctypes.windll.kernel32.OpenProcess(0x1000, False, int(pid))
        if handle:
            ctypes.windll.kernel32.CloseHandle(handle)
            return True
        return False
    try:
        os.kill(int(pid), 0)
    except OSError:
        return False
    return True


def _status_text(session: dict, timeout: float = 1.5) -> str | None:
    url = str(session.get("url") or "")
    token = str(session.get("token") or "")
    if not url:
        return None
    target = url.split("?", 1)[0].rstrip("/") + "/status"
    if token:
        target += "?token=" + token
    req = urllib.request.Request(target, headers={"X-PhoneAgent-Token": token})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read().decode("utf-8", "replace")
    except (urllib.error.URLError, TimeoutError, OSError):
        return None


def running_session() -> dict | None:
    session = read_session()
    if session is None:
        return None
    if _status_text(session) is None:
        return None
    return session


def is_running() -> bool:
    return running_session() is not None


def connection_state(text: str | None = None) -> str:
    if text is None:
        session = running_session()
        if session is None:
            return "off"
        text = _status_text(session) or ""
    frame_live = "frame: memory #" in text or "frame: window" in text
    if "frame: none" in text or not frame_live:
        return "waiting"
    return "live"


def status() -> str:
    session = read_session()
    if session is None:
        return "state: off"
    text = _status_text(session)
    if text is None:
        pid = session.get("pid")
        if pid_alive(pid):
            return "state: starting"
        clear_session()
        return "state: off"
    lines = [f"state: {connection_state(text)}", text.rstrip()]
    if session.get("url"):
        lines.append(f"preview: {session['url']}")
    return "\n".join(lines)


def start(timeout: float = 45.0) -> str:
    if is_running():
        return "already running"
    session = read_session()
    if session is not None and not pid_alive(session.get("pid")):
        clear_session()
    DATA.mkdir(parents=True, exist_ok=True)
    log = open(APP_LOG, "w", encoding="utf-8")
    flags = 0
    if sys.platform == "win32":
        flags = CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP
    proc = subprocess.Popen(
        [python_exe(), "-m", "phone_remote", "app", "--preview"],
        cwd=str(ROOT),
        stdout=log,
        stderr=subprocess.STDOUT,
        creationflags=flags,
    )
    proc._phoneagent_log = log  # keep the log handle open
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if is_running():
            return "started"
        if proc.poll() is not None:
            log.close()
            detail = APP_LOG.read_text(encoding="utf-8", errors="replace").strip()
            raise RuntimeError(detail or "PhoneAgent exited during start")
        time.sleep(0.2)
    raise RuntimeError("PhoneAgent did not become ready. See data/app.log.")


def stop() -> str:
    session = read_session()
    pids: list[int] = []
    if session and session.get("pid"):
        pids.append(int(session["pid"]))
    pids.extend(_app_pids())
    pids.extend(_receiver_pids())
    killed = False
    for pid in dict.fromkeys(pids):
        if _kill_tree(pid):
            killed = True
    from .app import stop_pointer

    pointer_stopped = stop_pointer()
    clear_session()
    try:
        (ROOT / "data" / "remote" / "control.url").unlink()
    except OSError:
        pass
    return "stopped" if killed or session is not None or pointer_stopped else "already off"


def _app_pids() -> list[int]:
    if sys.platform != "win32":
        return []
    try:
        raw = subprocess.check_output(
            [
                "powershell", "-NoProfile", "-Command",
                "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'phone_remote app' } | Select-Object -ExpandProperty ProcessId",
            ],
            text=True,
            stderr=subprocess.DEVNULL,
        )
    except (OSError, subprocess.CalledProcessError):
        return []
    pids = []
    for line in raw.splitlines():
        line = line.strip()
        if line.isdigit():
            pids.append(int(line))
    return pids


def _receiver_pids() -> list[int]:
    try:
        from .audio import receiver_pids

        return receiver_pids()
    except Exception:
        return []


def _kill_tree(pid: int) -> bool:
    if not pid_alive(pid):
        return False
    if sys.platform == "win32":
        subprocess.run(
            ["taskkill", "/PID", str(pid), "/T", "/F"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        return True
    try:
        os.kill(pid, 15)
    except OSError:
        return False
    return True
