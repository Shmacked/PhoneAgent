# PhoneAgent for coding sessions

PhoneAgent is the live iPhone. Use it when a coding task needs the phone screen, a tap, typing, or an app opened on the device.

Start it if it is not already running. On the iPhone, Screen Mirroring must be set to the `airplay_name` in `config.json`. The Bluetooth device is Phone Mouse. Finger taps and drags need Settings > Accessibility > Zoom turned on and left at 1x.

```bash
.\.venv\Scripts\python.exe -m phone_remote start
.\.venv\Scripts\python.exe -m phone_remote status
.\.venv\Scripts\python.exe -m phone_remote shot
.\.venv\Scripts\python.exe -m phone_remote tap 0.50 0.72
.\.venv\Scripts\python.exe -m phone_remote tap 0.50 0.72 --hold 0.9
.\.venv\Scripts\python.exe -m phone_remote move 0.50 0.50
.\.venv\Scripts\python.exe -m phone_remote type hello
.\.venv\Scripts\python.exe -m phone_remote key spotlight
.\.venv\Scripts\python.exe -m phone_remote open Settings
.\.venv\Scripts\python.exe -m phone_remote leave
.\.venv\Scripts\python.exe -m phone_remote stop
.\.venv\Scripts\python.exe -m phone_remote keys
```

Those commands find the running service from `%LOCALAPPDATA%\PhoneAgent\session.json`, wait for the action, and write `data/remote/shot.png`. They also work when the current directory is another project, as long as they are run with this repo's virtualenv.

Coordinates are fractions of the cropped phone picture: `(0, 0)` top-left, `(1, 1)` bottom-right. The crop and the control page follow portrait or landscape as the phone rotates. After `shot`, read `data/remote/shot.png`. The control page shows one phone. Click Phone or Model to switch between the live picture and the model view. The ring on the model view is the tracked pointer, not a button. Its color is the inverse of the pixels under it. The model view shows that ring only while the mouse is over the phone picture on the control page. On the control page, that ring follows the mouse over the picture. The orange outline on the phone appears while the mouse is over the picture and leaves when the mouse leaves. Click the phone picture and then type; those keystrokes go straight to the phone. Hold the click to keep a finger down, which opens the Home Screen app menu. Ctrl or Command is sent as Command.

Useful shortcuts: `spotlight`, `switcher`, `leave` / `home`, `escape`, `enter`, `copy`, `paste`, `cut`, `undo`, `redo`, `select-all`, `find`, `reload`, `screenshot`. Chords such as `command-shift-z` also work. Typing needs the iPhone hardware keyboard layout set to US.

Do not start a second pointer process while the app is running. `python -m phone_remote tap` already routes through the running app. `python -m phone_remote stop` turns the service off and disconnects Phone Mouse. Other projects can use the Cursor plugin from `Install Cursor plugin.bat`, or follow [INTEGRATE.md](INTEGRATE.md).
