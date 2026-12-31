# Integrate PhoneAgent

PhoneAgent is a local service. Start it once, then drive the iPhone from another app or another Cursor session.

The phone picture stays on this PC. Coordinates are fractions of the cropped phone picture: `(0, 0)` top-left, `(1, 1)` bottom-right.

## Start and stop

On Windows, double-click `Start PhoneAgent.bat` for the tray icon, or:

```bash
C:\path\to\PhoneAgent\.venv\Scripts\python.exe -m phone_remote start
C:\path\to\PhoneAgent\.venv\Scripts\python.exe -m phone_remote status
C:\path\to\PhoneAgent\.venv\Scripts\python.exe -m phone_remote stop
```

`start` is a no-op if PhoneAgent is already running. `stop` turns the service off and disconnects Phone Mouse. After start, on the iPhone open Control Center → Screen Mirroring → the `airplay_name` in `config.json`.

The running service writes `%LOCALAPPDATA%\PhoneAgent\session.json` with the preview URL, token, pid, and project root. Other folders read that file. They do not need to be inside the PhoneAgent repo.

## Python

Add the PhoneAgent folder to `PYTHONPATH`, or install it into that project's environment with `pip install -e C:\path\to\PhoneAgent`.

```python
from phone_remote import Phone

phone = Phone.start()          # starts the service if needed
print(phone.status())
phone.shot("shot.png")
phone.tap(0.50, 0.72)
phone.hold(0.50, 0.72)         # Home Screen app menu
phone.drag(0.30, 0.60, 0.70, 0.60)
phone.type("hello")
phone.key("enter")
phone.open("Settings")
phone.leave()
```

`Phone.connect()` attaches to a service that is already running.

## HTTP

Read `url` and `token` from `%LOCALAPPDATA%\PhoneAgent\session.json`.

```http
GET  /status
GET  /shot.png
POST /tap     {"x": 0.50, "y": 0.72, "hold": 0.08}
POST /drag    {"x0": 0.30, "y0": 0.60, "x1": 0.70, "y1": 0.60}
POST /type    {"text": "hello"}
POST /key     {"name": "enter"}
POST /open    {"name": "Settings"}
POST /leave   {}
```

Send the token as `?token=` or as the `X-PhoneAgent-Token` header. The API listens on `127.0.0.1` only.

## Cursor plugin

On Windows, double-click `Install Cursor plugin.bat`, then reload the Cursor window. That installs a local plugin with PhoneAgent MCP tools and a skill. The tools work from any Cursor project on this PC. `phone_shot` returns the current phone picture as an image.

The plugin talks to the running PhoneAgent service. It does not start a second pointer process.

## Cursor sessions in another repo

If the plugin is not installed, copy this block into that repo's `AGENTS.md`:

```markdown
## PhoneAgent

The live iPhone is PhoneAgent. Start it if needed, then send every command through the PhoneAgent virtualenv. Those commands work from this folder.

    C:\path\to\PhoneAgent\.venv\Scripts\python.exe -m phone_remote start
    C:\path\to\PhoneAgent\.venv\Scripts\python.exe -m phone_remote status
    C:\path\to\PhoneAgent\.venv\Scripts\python.exe -m phone_remote shot
    C:\path\to\PhoneAgent\.venv\Scripts\python.exe -m phone_remote tap 0.50 0.72
    C:\path\to\PhoneAgent\.venv\Scripts\python.exe -m phone_remote tap 0.50 0.72 --hold 0.9
    C:\path\to\PhoneAgent\.venv\Scripts\python.exe -m phone_remote type hello
    C:\path\to\PhoneAgent\.venv\Scripts\python.exe -m phone_remote key enter
    C:\path\to\PhoneAgent\.venv\Scripts\python.exe -m phone_remote open Settings
    C:\path\to\PhoneAgent\.venv\Scripts\python.exe -m phone_remote leave
    C:\path\to\PhoneAgent\.venv\Scripts\python.exe -m phone_remote stop

After `shot`, read `C:\path\to\PhoneAgent\data\remote\shot.png`. Coordinates are fractions of the phone picture. Do not start a second pointer process.
```

Replace `C:\path\to\PhoneAgent` with the real folder.
