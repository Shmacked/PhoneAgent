"""CLI: python -m phone_remote <command>"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

# Allow running without install: python -m phone_remote from this folder
_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        prog="phone-agent",
        description="Drive an AirPlay-mirrored iPhone via the bundled Bluetooth pointer.",
    )
    p.add_argument("--title", help="part of the mirror window title (default: config)")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("agent", help="poll data/remote/cmd.txt forever")
    app = sub.add_parser("app", help="start the receiver, the pointer, and the in-memory frame loop")
    app.add_argument("--preview", action="store_true", help="also open the optional local preview page")
    sub.add_parser("start", help="start PhoneAgent in the background if it is not already running")
    sub.add_parser("stop", help="stop PhoneAgent, the AirPlay receiver, and Phone Mouse")
    sub.add_parser("tray", help="show the Windows tray icon for Start, Stop, and preview")
    sub.add_parser("status", help="mouse + mirror status")
    sub.add_parser("windows", help="list window titles")
    sub.add_parser("shot", help="save one mirror shot to data/remote/shot.png")
    sub.add_parser("calibrate", help="watch the mirror and write data/mouse.json")
    sub.add_parser("keys", help="list named phone shortcuts")
    sub.add_parser("leave", help="leave the current app and go to the Home Screen")
    sub.add_parser("reacquire", help="confirm the pointer, or home it if it cannot be seen")

    t = sub.add_parser("tap", help="tap at fraction x y")
    t.add_argument("x", type=float)
    t.add_argument("y", type=float)
    t.add_argument("--hold", type=float, default=0.08)

    m = sub.add_parser("move", help="move pointer to fraction x y")
    m.add_argument("x", type=float)
    m.add_argument("y", type=float)

    d = sub.add_parser("drag", help="drag from x0 y0 to x1 y1")
    d.add_argument("x0", type=float)
    d.add_argument("y0", type=float)
    d.add_argument("x1", type=float)
    d.add_argument("y1", type=float)
    d.add_argument("--secs", type=float, default=0.5)

    sub.add_parser("home", help="shove pointer to top-left")
    sc = sub.add_parser("scroll", help="scroll wheel")
    sc.add_argument("n", type=int)

    typed = sub.add_parser("type", help="type text with the US keyboard layout")
    typed.add_argument("text", nargs="+", help="text to type")

    key = sub.add_parser("key", help="press a key or shortcut, e.g. enter or spotlight")
    key.add_argument("name", nargs="+", help="key name")

    opened = sub.add_parser("open", help="open an app from Spotlight")
    opened.add_argument("name", nargs="+", help="app name")

    q = sub.add_parser("queue", help="append a line to cmd.txt for the running agent")
    q.add_argument("id", help="unique command id")
    q.add_argument("rest", nargs=argparse.REMAINDER, help="command words, e.g. tap 0.5 0.5")

    task = sub.add_parser("do", help="ask the configured LLM to carry out one task on the phone")
    task.add_argument("instruction", nargs="+", help="what to do, in plain language")

    a = p.parse_args(argv)

    from . import screen
    from .agent import Agent, write_cmd
    from .drive import act, available, save_shot, status_text
    from .mouse import MouseError, PhoneMouse
    from .paths import REMOTE, load_config

    title = a.title or load_config()["mirror_title"]
    live = available()

    if a.cmd == "agent":
        Agent(title=title).run_forever()
        return 0

    if a.cmd == "app":
        from .app import run_app

        try:
            return run_app(preview=a.preview)
        except RuntimeError as e:
            print(e, file=sys.stderr)
            return 1

    if a.cmd == "start":
        from .service import start

        try:
            print(start())
        except RuntimeError as e:
            print(e, file=sys.stderr)
            return 1
        return 0

    if a.cmd == "stop":
        from .service import stop

        print(stop())
        return 0

    if a.cmd == "tray":
        from .tray import run_tray

        return run_tray()

    if a.cmd == "windows":
        for t_ in screen.list_windows():
            print(t_)
        return 0

    if a.cmd == "keys":
        sys.path.insert(0, str(_ROOT / "mouse"))
        from hidkeys import ALIASES, NAMED

        print("named keys: " + ", ".join(sorted(NAMED)))
        print("shortcuts: " + ", ".join(f"{name}={ALIASES[name]}" for name in sorted(ALIASES)))
        print("chords: command-space, command-shift-z, option-left, control-a")
        return 0

    if a.cmd == "status":
        from .service import status as service_status

        text = service_status()
        if live or "state: off" not in text:
            print(text)
            return 0
        print(text)
        mouse = PhoneMouse()
        print(f"mouse: {mouse.status()}")
        print(f"problem: {mouse.problem() or 'none'}")
        print(f"airplay name: {load_config().get('airplay_name') or '(set airplay_name in config.json)'}")
        print(f"mirror title config: {title!r}")
        try:
            region = screen.find_mirror(title)
            print(f"mirror window: {region.width}x{region.height} at ({region.left},{region.top})")
        except LookupError as e:
            print(f"mirror window: {e}")
        return 0

    if a.cmd == "calibrate":
        mouse = PhoneMouse()
        mouse.log = print

        from .frames import start_frames

        source = start_frames(title)

        def grab():
            return source.grab()

        try:
            mouse.calibrate(grab)
        except (LookupError, MouseError) as e:
            print(e, file=sys.stderr)
            return 1
        return 0

    if a.cmd == "queue":
        rest = " ".join(a.rest).strip()
        if not rest:
            print("usage: phone-agent queue <id> <command...>", file=sys.stderr)
            return 2
        path = write_cmd(a.id, rest)
        print(f"queued -> {path}: {a.id} {rest}")
        return 0

    if a.cmd == "do":
        from .llm import LLMError, run_task

        text = " ".join(a.instruction).strip()
        if live:
            try:
                print(act("/do", {"instruction": text}, timeout=10))
            except RuntimeError as e:
                print(e, file=sys.stderr)
                return 1
            return 0
        from .frames import start_frames

        driver = Agent(title=title)
        source = start_frames(title)
        try:
            print(run_task(text, driver.mouse, source.grab, settle=source.wait_settled))
        except (LookupError, MouseError, LLMError) as e:
            print(e, file=sys.stderr)
            return 1
        return 0

    try:
        if live:
            return _live(a)
        return _local(a, title)
    except (LookupError, MouseError, RuntimeError) as e:
        print(e, file=sys.stderr)
        return 1


def _live(a) -> int:
    from .drive import act, save_shot
    from .paths import REMOTE

    if a.cmd == "shot":
        path = save_shot()
        print(f"wrote {path}")
        return 0
    if a.cmd == "home":
        print(act("/home"))
        return 0
    if a.cmd == "leave":
        print(act("/leave"))
        return 0
    if a.cmd == "reacquire":
        print(act("/reacquire"))
        return 0
    if a.cmd == "tap":
        print(act("/tap", {"x": a.x, "y": a.y, "hold": a.hold}))
        print(f"wrote {REMOTE / 'shot.png'}")
        return 0
    if a.cmd == "move":
        print(act("/move", {"x": a.x, "y": a.y}))
        print(f"wrote {REMOTE / 'shot.png'}")
        return 0
    if a.cmd == "drag":
        print(act("/drag", {"x0": a.x0, "y0": a.y0, "x1": a.x1, "y1": a.y1}))
        print(f"wrote {REMOTE / 'shot.png'}")
        return 0
    if a.cmd == "scroll":
        print("scroll is off")
        return 0
    if a.cmd == "type":
        print(act("/type", {"text": " ".join(a.text)}))
        print(f"wrote {REMOTE / 'shot.png'}")
        return 0
    if a.cmd == "key":
        print(act("/key", {"name": " ".join(a.name)}))
        print(f"wrote {REMOTE / 'shot.png'}")
        return 0
    if a.cmd == "open":
        print(act("/open", {"name": " ".join(a.name)}))
        print(f"wrote {REMOTE / 'shot.png'}")
        return 0
    return 1


def _local(a, title: str) -> int:
    from .agent import Agent
    from .paths import REMOTE

    agent = Agent(title=title)
    mouse = agent.mouse

    if a.cmd == "shot":
        print(agent._shot())
        print(f"wrote {REMOTE / 'shot.png'}")
        return 0

    if a.cmd == "home":
        mouse.home()
        print("home")
        return 0

    if a.cmd == "leave":
        mouse.leave()
        print("left the app")
        return 0

    if a.cmd == "reacquire":
        seen = mouse.reacquire(agent._grab)
        print("pointer", seen)
        return 0

    if a.cmd == "tap":
        mouse.tap(a.x, a.y, hold=a.hold)
        time.sleep(0.5)
        print(agent._shot())
        return 0

    if a.cmd == "move":
        mouse.goto(a.x, a.y)
        time.sleep(0.4)
        print(agent._shot())
        return 0

    if a.cmd == "drag":
        mouse.drag(a.x0, a.y0, a.x1, a.y1, secs=a.secs)
        time.sleep(0.5)
        print(agent._shot())
        return 0

    if a.cmd == "scroll":
        print("scroll is off")
        return 0

    if a.cmd == "type":
        mouse.type_text(" ".join(a.text))
        time.sleep(0.3)
        print(agent._shot())
        return 0

    if a.cmd == "key":
        mouse.key(" ".join(a.name))
        time.sleep(0.3)
        print(agent._shot())
        return 0

    if a.cmd == "open":
        mouse.open_app(" ".join(a.name))
        time.sleep(0.6)
        print(agent._shot())
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
