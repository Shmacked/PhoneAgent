"""Start PhoneAgent as one process: receiver, pointer helper, in-memory frames."""
from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

from .paths import DATA, ROOT, load_config, mouse_dir


def frame_buffer() -> Path:
    cfg = load_config()
    raw = str(cfg.get("frame_buffer") or "").strip()
    return Path(raw) if raw else (DATA / "frames.bin")


def find_receiver() -> Path | None:
    cfg = load_config()
    configured = str(cfg.get("receiver_exe") or "").strip()
    names = []
    if configured:
        names.append(Path(configured))
    names.extend([
        ROOT / "receiver" / "uxplay.exe",
        ROOT / "third_party" / "uxplay" / "build" / "uxplay.exe",
        ROOT / "third_party" / "uxplay" / "build" / "uxplay",
    ])
    for path in names:
        if path.is_file():
            return path
    return None


def audio_sink() -> str:
    """GStreamer sink that plays mirrored iPhone audio on this computer."""
    cfg = load_config()
    raw = str(cfg.get("audio_sink") or "").strip()
    if raw:
        return raw
    if sys.platform == "win32":
        return "wasapi2sink"
    return "autoaudiosink"


def receiver_command(receiver: Path, name: str) -> list[str]:
    # Ask for a phone-sized display so Photos is less likely to treat
    # AirPlay as a landscape TV and replace the mirrored phone picture.
    return [str(receiver), "-n", name, "-nh", "-p", "-s", "498x1080", "-as", audio_sink()]


def receiver_env(receiver: Path, buffer: Path) -> dict:
    env = os.environ.copy()
    env["PHONEAGENT_FRAMES"] = str(buffer)
    ucrt = Path(r"C:\msys64\ucrt64\bin")
    if ucrt.is_dir():
        env["PATH"] = str(ucrt) + os.pathsep + env.get("PATH", "")
        plugins = Path(r"C:\msys64\ucrt64\lib\gstreamer-1.0")
        if plugins.is_dir():
            env["GST_PLUGIN_PATH"] = str(plugins)
    else:
        env["PATH"] = str(receiver.parent) + os.pathsep + env.get("PATH", "")
    return env


def start_receiver() -> subprocess.Popen:
    cfg = load_config()
    name = str(cfg.get("airplay_name") or "").strip()
    if not name:
        raise RuntimeError('Set "airplay_name" in config.json.')
    receiver = find_receiver()
    if receiver is None:
        raise RuntimeError(
            "The PhoneAgent receiver is not built. Build third_party/uxplay, then start the app again."
        )
    buffer = frame_buffer()
    buffer.parent.mkdir(parents=True, exist_ok=True)
    try:
        from .audio import receiver_pids

        for pid in receiver_pids():
            if sys.platform == "win32":
                subprocess.run(
                    ["taskkill", "/PID", str(pid), "/T", "/F"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    check=False,
                )
    except Exception:
        pass
    try:
        buffer.unlink()
    except OSError:
        pass
    log = DATA / "receiver.log"
    DATA.mkdir(parents=True, exist_ok=True)
    handle = open(log, "w", encoding="utf-8")
    flags = 0
    if sys.platform == "win32":
        flags = subprocess.CREATE_NO_WINDOW
    proc = subprocess.Popen(
        receiver_command(receiver, name),
        cwd=str(ROOT),
        env=receiver_env(receiver, buffer),
        stdout=handle,
        stderr=subprocess.STDOUT,
        creationflags=flags,
    )
    proc._phoneagent_log = handle  # keep the log handle open
    (DATA / "receiver.pid").write_text(str(proc.pid) + "\n", encoding="utf-8")
    return proc


def start_pointer() -> None:
    if sys.platform == "win32":
        script = mouse_dir() / "start.ps1"
        subprocess.Popen(
            [
                "powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
                "-File", str(script), "-NoWait", "-Hidden",
            ],
            cwd=str(mouse_dir()),
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        return
    if sys.platform.startswith("linux"):
        subprocess.Popen(
            ["sudo", "python3", str(mouse_dir() / "bt_mouse.py")],
            cwd=str(mouse_dir()),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )


def pointer_running() -> bool:
    from .mouse import PhoneMouse

    mouse = PhoneMouse()
    try:
        return mouse.status() != "not-running"
    finally:
        mouse.close()


def stop_pointer() -> bool:
    """Drop the Phone Mouse Bluetooth connection and stop the helper."""
    from .mouse import MouseError, PhoneMouse

    running = pointer_running()
    mouse = PhoneMouse()
    try:
        mouse.cmd("quit", timeout=3)
        running = True
    except MouseError:
        pass
    finally:
        mouse.close()
    if sys.platform == "win32":
        subprocess.run(
            ["wsl", "-d", "Ubuntu-24.04", "-u", "root", "-e", "pkill", "-f", "bt_mouse.py"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
    elif sys.platform.startswith("linux"):
        subprocess.run(
            ["sudo", "pkill", "-f", "bt_mouse.py"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        if not pointer_running():
            return running
        time.sleep(0.2)
    return running


def wait_for_frame(timeout: float = 90) -> bool:
    from .membuf import HEADER, read_frame

    deadline = time.monotonic() + timeout
    path = frame_buffer()
    while time.monotonic() < deadline:
        try:
            ready = path.is_file() and path.stat().st_size >= HEADER
        except OSError:
            ready = False
        if ready and read_frame(path) is not None:
            return True
        time.sleep(0.2)
    return False


def run_app(preview: bool = False) -> int:
    from .agent import Agent
    from .frames import start_frames

    cfg = load_config()
    print(f"PhoneAgent starting as {cfg.get('airplay_name')}", flush=True)
    receiver = start_receiver()
    start_pointer()
    print("On the iPhone: Control Center > Screen Mirroring > " + str(cfg.get("airplay_name")), flush=True)
    agent = Agent()
    try:
        agent.run_forever(preview=preview)
    finally:
        if receiver.poll() is None:
            receiver.terminate()
        stop_pointer()
    return 0
