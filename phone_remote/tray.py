"""Windows tray icon for starting, stopping, and opening PhoneAgent."""
from __future__ import annotations

import sys
import threading
import webbrowser

from .service import connection_state, is_running, start, status, stop
from .session import read_session


def run_tray() -> int:
    if sys.platform != "win32":
        print("The tray app is available on Windows. Use phone-agent start and phone-agent stop.", flush=True)
        return 1
    try:
        import pystray
        from PIL import Image, ImageDraw
    except ImportError:
        print("Install the tray packages with: pip install pystray pillow", flush=True)
        return 1

    icon_holder: dict = {}

    def current_label() -> str:
        if not is_running():
            return "PhoneAgent: off"
        state = connection_state()
        if state == "live":
            return "PhoneAgent: picture live"
        if state == "waiting":
            return "PhoneAgent: waiting for Screen Mirroring"
        return "PhoneAgent: starting"

    def refresh(icon=None) -> None:
        target = icon or icon_holder.get("icon")
        if target is None:
            return
        target.title = current_label()
        target.icon = _icon_image(Image, ImageDraw, connection_state() if is_running() else "off")

    def on_start(icon, _item) -> None:
        try:
            start()
        except RuntimeError as e:
            icon.notify(str(e), "PhoneAgent")
        refresh(icon)

    def on_stop(icon, _item) -> None:
        stop()
        refresh(icon)

    def on_preview(_icon, _item) -> None:
        session = read_session()
        if session and session.get("url"):
            webbrowser.open(str(session["url"]))

    def on_quit(icon, _item) -> None:
        icon.stop()

    menu = pystray.Menu(
        pystray.MenuItem(lambda _item: current_label(), None, enabled=False),
        pystray.MenuItem("Start", on_start),
        pystray.MenuItem("Stop", on_stop),
        pystray.MenuItem("Open preview", on_preview),
        pystray.MenuItem("Quit", on_quit),
    )
    icon = pystray.Icon("PhoneAgent", _icon_image(Image, ImageDraw, "off"), "PhoneAgent: off", menu)
    icon_holder["icon"] = icon

    def poll() -> None:
        while icon.visible:
            refresh(icon)
            threading.Event().wait(2.0)

    def setup(icon) -> None:
        icon.visible = True
        threading.Thread(target=poll, daemon=True).start()

    icon.run(setup=setup)
    return 0


def _icon_image(image_mod, draw_mod, state: str):
    img = image_mod.new("RGBA", (64, 64), (0, 0, 0, 0))
    draw = draw_mod.Draw(img)
    color = {
        "live": (125, 206, 160, 255),
        "waiting": (224, 161, 90, 255),
        "starting": (224, 161, 90, 255),
        "off": (147, 160, 181, 255),
    }.get(state, (147, 160, 181, 255))
    draw.ellipse((6, 6, 58, 58), fill=color)
    draw.ellipse((22, 22, 42, 42), fill=(9, 11, 16, 255))
    return img
